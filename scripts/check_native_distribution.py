#!/usr/bin/env python3
"""CI guard for the exact-source release workflow and distribution roles."""

import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
GNU_TARGETS = [
    {"target": "x86_64-pc-windows-gnullvm", "asset": "ktav_cabi-windows-amd64.dll"},
    {"target": "aarch64-pc-windows-gnullvm", "asset": "ktav_cabi-windows-arm64.dll"},
]
ASSETS = {
    "libktav_cabi-linux-amd64.so",
    "libktav_cabi-linux-arm64.so",
    "libktav_cabi-darwin-amd64.dylib",
    "libktav_cabi-darwin-arm64.dylib",
    "ktav_cabi-windows-amd64.dll",
    "ktav_cabi-windows-arm64.dll",
}


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(message)


def load(relative: str) -> dict:
    serialized = subprocess.check_output(
        [
            "ruby",
            "-ryaml",
            "-rjson",
            "-e",
            "data = YAML.load_file(ARGV.fetch(0)); data['on'] = data.delete(true) if data.key?(true); puts JSON.generate(data)",
            str(ROOT / relative),
        ],
        text=True,
    )
    return json.loads(serialized)


def main() -> None:
    release_workflow = load(".github/workflows/release.yml")
    release_on = release_workflow.get("on", release_workflow.get(True, {}))
    jobs = release_workflow["jobs"]
    # Publication is trigger-gated to the explicit trusted dispatch path
    # ONLY: tag pushes never start this workflow (an old workflow pinned
    # to an older commit that still publishes on tag push is an external,
    # admin-level protection decision and cannot be fixed from here).
    require(
        not ({"push", "pull_request", "schedule"} & set(release_on)),
        "release workflow must not trigger on pushes, tags or schedules",
    )
    dispatch_inputs = release_on.get("workflow_dispatch", {}).get("inputs", {})
    require(dispatch_inputs.get("source-ref", {}).get("required") is True, "manual run requires an exact source SHA")
    release_tag_input = dispatch_inputs.get("release-tag", {})
    require(bool(release_tag_input) and not release_tag_input.get("required"), "dispatch must carry an optional exact release tag input (empty = non-publishing rehearsal)")
    # Explicit publication authorization is a SEPARATE input, dry-run by
    # default: a plain dispatch without publish=true must never publish.
    publish_input = dispatch_inputs.get("publish", {})
    require(
        publish_input.get("type") == "boolean" and publish_input.get("default") is False and not publish_input.get("required"),
        "dispatch must carry an explicit publish boolean input defaulting to false (dry-run by default)",
    )

    # The trusted validator helper must be loaded from the IMMUTABLE
    # event commit of the dispatch (github.sha), never from a movable
    # ref such as the branch head the dispatch could race against.
    source_checkout = next((step for step in jobs["validate-source"]["steps"] if step.get("uses", "").startswith("actions/checkout@")), None)
    require(source_checkout is not None and (source_checkout.get("with", {}) or {}).get("ref") == "${{ github.sha }}", "validator helper must be checked out from the immutable dispatch event SHA github.sha")

    validator = next((step for step in jobs["validate-source"]["steps"] if step.get("uses", "").startswith("actions/github-script@")), None)
    script = (validator or {}).get("with", {}).get("script", "")
    for expected, message in (
        ("release_source_validation.cjs", "release validation must use the shared pure validator module"),
        ("getCommit", "exact source commit is not verified"),
        ("compareCommits", "source ancestry is not verified"),
        ("ci.yml", "PHP CI run is not required"),
        ("requireVerifiedRun", "successful CI is not required"),
        ("validateReleaseTag", "tag syntax and NativeLib version binding are not validated"),
        ("releaseTagRef(tag)", "release tag must be queried through its explicit refs/tags/<tag> ref"),
        ("requireTagResolvesTo", "the tag must be rechecked against the exact source commit"),
        ("tagged.data.sha !== source", "release tag must resolve to the exact selected commit"),
        ("requireTrustedDispatchRef(context.ref)", "dispatch context ref is not checked against the trusted release ref by the release validator"),
        # Dispatch inputs can arrive as strings via github.event.inputs;
        # the publication decision must be normalized once and reused.
        # The publication decision must be normalized exactly once by
        # the pure validator module's resolveDispatchDecision helper.
        ("resolveDispatchDecision(", "validate-source must normalize the dispatch decision through the pure validator's resolveDispatchDecision"),
    ):
        require(expected in script, message)
    # The pure validator module the workflow requires is guarded too, so
    # weakening the module alone cannot relax publication validation.
    validator_core = read("scripts/release_source_validation.cjs")
    require("requirePublishTagPair(" in validator_core, "explicit publish authorization is not validated against the release tag")
    for expected, message in (
        ("v(0|[1-9][0-9]*)", "tag syntax is not restricted to stable vMAJOR.MINOR.PATCH"),
        ("`v${version}`", "tag and NativeLib version are not matched"),
        ("run.conclusion === 'success'", "successful CI is not required"),
        ("run.head_branch === 'main'", "CI success is not bound to main"),
        ("run.head_sha === source", "CI success is not bound to the exact source commit"),
        ("TRUSTED_DISPATCH_REF = 'refs/heads/main'", "trusted release dispatch ref must be exactly refs/heads/main"),
        ("function requirePublishTagPair", "publish=true without a nonempty release-tag must be refused in the validator module"),
        ("publish && (typeof tag !== 'string' || tag.trim() === '')", "the validator must reject publish=true with an empty release-tag"),
        ("function releaseTagRef", "tag resolution must go through an exact refs/tags/<tag> ref"),
        ("function requireTagResolvesTo", "the pre-publication recheck helper must exist in the validator module"),
    ):
        require(expected in validator_core, message)

    release_job = jobs["release"]
    require(set(release_job.get("needs", [])) == {"validate-source", "build-native", "composer-dist", "composer-consumer"}, "release is missing source, ZIP, native producer or dist consumer gate")
    release_if = release_job.get("if", "")
    require("needs.validate-source.outputs.publish == 'true'" in release_if, "publication must require the validated publish=true decision from validate-source")
    require("inputs.publish" not in release_if, "publication must consume the validated publish output of validate-source, never the raw inputs.publish")
    require("needs.validate-source.outputs.release-tag != ''" in release_if, "publication must require the validated nonempty release-tag output")
    require("inputs['release-tag'] != ''" not in release_if, "publication must consume the validated release-tag output of validate-source, never the raw input")
    require("inputs['release-tag'] == needs.validate-source.outputs.release-tag" in release_if, "publication must match the dispatch release-tag input to the validated output")
    require("github.ref == 'refs/heads/main'" in release_if, "publication job must be pinned to the trusted dispatch ref refs/heads/main by its workflow condition")
    require(any(step.get("uses", "").startswith("softprops/action-gh-release@") for step in release_job["steps"]), "GitHub Release publisher is missing")
    publisher = next((step for step in release_job["steps"] if step.get("uses", "").startswith("softprops/action-gh-release@")), None)
    require(publisher is not None and (publisher.get("with", {}) or {}).get("tag_name") == "${{ needs.validate-source.outputs.release-tag }}", "GitHub Release must be pinned to the exact validated dispatch tag")
    require(publisher is not None and (publisher.get("with", {}) or {}).get("target_commitish") == "${{ needs.validate-source.outputs.source-ref }}", "GitHub Release target_commitish must be pinned to the exact validated source SHA")
    # The mutable-tag TOCTOU recheck must run immediately before the
    # publisher: if the tag moved after validation, publication fails.
    publisher_index = release_job["steps"].index(publisher) if publisher is not None else -1
    recheck_index = next(
        (
            index
            for index, step in enumerate(release_job["steps"])
            if "requireTagResolvesTo" in (step.get("with", {}) or {}).get("script", "")
            and "releaseTagRef" in (step.get("with", {}) or {}).get("script", "")
        ),
        None,
    )
    require(recheck_index is not None and recheck_index == publisher_index - 1, "a github-script tag recheck must run immediately before the GitHub Release publisher")
    # The late recheck must load the validator helper from the SAME
    # immutable github.sha event checkout as validate-source — never
    # from the movable release source checkout. The recheck narrows the
    # TOCTOU window only; it does not atomically lock the tag, and no
    # tracked file here configures or asserts external tag protection.
    release_event_checkout = next(
        (step for step in release_job["steps"] if (step.get("with", {}) or {}).get("path") == "event-sha"),
        None,
    )
    require(
        release_event_checkout is not None
        and release_event_checkout.get("uses", "").startswith("actions/checkout@")
        and (release_event_checkout.get("with", {}) or {}).get("ref") == "${{ github.sha }}"
        and (release_event_checkout.get("with", {}) or {}).get("persist-credentials") is False,
        "the release recheck must check out the immutable github.sha event commit under event-sha",
    )
    recheck_script = (release_job["steps"][recheck_index].get("with", {}) or {}).get("script", "") if recheck_index is not None else ""
    require("event-sha/scripts/release_source_validation.cjs" in recheck_script, "the pre-publication recheck must load the validator from the immutable github.sha event checkout")
    # Untrusted values (dispatch tag, validated source SHA, version)
    # must cross into the github-script recheck ONLY through step env —
    # never interpolated into the JS source — and must be revalidated
    # by the pure helper before any API call.
    recheck_env = (release_job["steps"][recheck_index].get("env", {}) or {}) if recheck_index is not None else {}
    require({"RELEASE_TAG", "SOURCE_REF", "LIB_VERSION"}.issubset(recheck_env), "the pre-publication recheck must pass the tag, source SHA and version through step env")
    for expected in ("process.env.RELEASE_TAG", "process.env.SOURCE_REF", "process.env.LIB_VERSION"):
        require(expected in recheck_script, f"the pre-publication recheck script must read the untrusted tag, source SHA and version from env (missing {expected})")
    require("${{" not in recheck_script, "no workflow template expression may be interpolated into the pre-publication recheck script source")
    require(not any("composer publish" in step.get("run", "").lower() for step in release_job["steps"]), "release must not publish through Composer")
    require(any("check_release_artifacts.py" in step.get("run", "") for step in release_job["steps"]), "release must validate all publication inputs")

    rehearsal = jobs["rehearsal"]
    require(set(rehearsal.get("needs", [])) == {"validate-source", "build-native", "composer-dist", "composer-consumer"}, "rehearsal must mirror the exact release dependency gate")
    require(rehearsal.get("if") == "needs.validate-source.outputs.publish != 'true'", "a dispatch without the validated publish=true decision must run a non-publishing rehearsal")
    require("inputs.publish" not in (rehearsal.get("if") or ""), "the rehearsal must consume the validated publish output of validate-source, never the raw inputs.publish")
    require(any("check_release_artifacts.py" in step.get("run", "") for step in rehearsal["steps"]), "rehearsal must check all release artifacts")
    require(not any(step.get("uses", "").startswith("softprops/action-gh-release@") for step in rehearsal["steps"]), "rehearsal must not publish a GitHub Release")
    require(not any("composer publish" in step.get("run", "").lower() for step in rehearsal["steps"]), "rehearsal must not publish a Composer package")
    # NO-WRITE late tag check: a supplied release-tag (tagged dry-run)
    # must also be rechecked during rehearsal, with the validator loaded
    # from the same immutable github.sha event checkout and without any
    # write permission (the job inherits the read-only top-level
    # permissions). This recheck does not atomically lock the tag either.
    rehearsal_event_checkout = next(
        (step for step in rehearsal["steps"] if (step.get("with", {}) or {}).get("path") == "event-sha"),
        None,
    )
    require(
        rehearsal_event_checkout is not None
        and rehearsal_event_checkout.get("uses", "").startswith("actions/checkout@")
        and (rehearsal_event_checkout.get("with", {}) or {}).get("ref") == "${{ github.sha }}"
        and (rehearsal_event_checkout.get("with", {}) or {}).get("persist-credentials") is False,
        "the rehearsal late tag check must check out the immutable github.sha event commit under event-sha",
    )
    rehearsal_recheck = next(
        (step for step in rehearsal["steps"] if "requireTagResolvesTo" in (step.get("with", {}) or {}).get("script", "")),
        None,
    )
    require(rehearsal_recheck is not None, "the rehearsal must run a no-write late tag check for a supplied release-tag")
    require(
        (rehearsal_recheck.get("with", {}) or {}).get("script", "").startswith("const validator = require(process.cwd() + '/event-sha/scripts/release_source_validation.cjs');"),
        "the rehearsal late tag check must load the validator from the immutable github.sha event checkout",
    )
    require("needs.validate-source.outputs.release-tag != ''" in (rehearsal_recheck.get("if", "") or ""), "the rehearsal late tag check must run only when the validated release-tag output was supplied")
    rehearsal_recheck_env = rehearsal_recheck.get("env", {}) or {}
    require({"RELEASE_TAG", "SOURCE_REF", "LIB_VERSION"}.issubset(rehearsal_recheck_env), "the rehearsal late tag check must pass the tag, source SHA and version through step env")
    rehearsal_recheck_script = (rehearsal_recheck.get("with", {}) or {}).get("script", "")
    for expected in ("process.env.RELEASE_TAG", "process.env.SOURCE_REF", "process.env.LIB_VERSION"):
        require(expected in rehearsal_recheck_script, f"the rehearsal late tag check script must read the untrusted tag, source SHA and version from env (missing {expected})")
    require("${{" not in rehearsal_recheck_script, "no workflow template expression may be interpolated into the rehearsal late tag check script source")

    # The six canonical assets are produced ACROSS two combined
    # workflows: four main native matrix entries here plus the two
    # genuine Windows GNU targets from windows-gnu-cabi-candidate.yml.
    native = load(".github/workflows/native-distribution.yml")
    matrix = native["jobs"]["build-native"]["strategy"]["matrix"]["settings"]
    require(len(matrix) == 4, "main native matrix must contain exactly four canonical platform entries")
    require({item["target"] for item in matrix}.isdisjoint({item["target"] for item in GNU_TARGETS}), "main native matrix must not duplicate the GNU targets")
    gnu_workflow = load(".github/workflows/windows-gnu-cabi-candidate.yml")
    gnu_matrix = gnu_workflow["jobs"]["cabi-gnullvm"]["strategy"]["matrix"]["include"]
    require(len(gnu_matrix) == 2, "GNU workflow must contain exactly two canonical gnullvm targets")
    require({item["target"] for item in gnu_matrix} == {item["target"] for item in GNU_TARGETS}, "GNU workflow targets must be exactly x86_64/aarch64-pc-windows-gnullvm")
    staged = gnu_workflow["jobs"]["stage-release"]["strategy"]["matrix"]["settings"]
    require(staged == GNU_TARGETS, "GNU staging matrix must pair every gnullvm target with its exact canonical asset")
    # The combined six canonical assets are computed from the ACTUAL
    # source matrices: the four native-distribution.yml build-native
    # entries plus the two stage-release settings (target+asset) from
    # windows-gnu-cabi-candidate.yml — never from the GNU_TARGETS
    # constant, so a mutated staged asset cannot slip through.
    combined = {item["asset"] for item in matrix} | {item["asset"] for item in staged}
    require(combined == ASSETS, "combined workflows must produce exactly six canonical platform assets")
    require(jobs["build-native"].get("with", {}).get("source-ref") == "${{ needs.validate-source.outputs.source-ref }}", "native builds must use the verified exact source")
    require(jobs["composer-dist"].get("env", {}).get("SOURCE_REF") == "${{ needs.validate-source.outputs.source-ref }}", "Composer ZIP must use the verified exact source")
    require(set(jobs["composer-consumer"].get("needs", [])) == {"validate-source", "composer-dist", "build-native"}, "dist consumers must require source-bound native producer")
    require(any("check_composer_dist_consumer.py" in step.get("run", "") for step in jobs["composer-consumer"]["steps"]), "isolated Composer consumers are missing")

    # Ordinary PR CI must reuse the shared ZIP producer and the isolated
    # pure/native consumer checker against the exact PR head SHA,
    # reusing the source-SHA-bound Linux native payload produced by the
    # native-distribution job in the SAME pull_request workflow run —
    # never rebuilt locally and never a merge-ref binary. Without
    # secrets, without publication and without requiring successful
    # main CI.
    check_workflow = load(".github/workflows/native-distribution-check.yml")
    caller = check_workflow["jobs"]["native-distribution"]
    # The reusable workflow reference is the EXACT './'-prefixed local
    # path GitHub requires for same-repository reuse; a './'-less or
    # remote path must not be accepted.
    require(caller.get("uses") == "./.github/workflows/native-distribution.yml", "PR native payload producer must be the shared verified distribution workflow")
    require(caller.get("with", {}).get("source-ref") == "${{ github.event.pull_request.head.sha }}", "PR native payload must be built from the exact PR head SHA")
    pr_dist = check_workflow["jobs"].get("composer-dist-pr")
    require(pr_dist is not None, "ordinary PR CI must validate the shared Composer ZIP producer and isolated consumers")
    require(set(pr_dist.get("needs", [])) == {"native-distribution"}, "PR Composer validation must reuse the source-bound native payload from the same run")
    pr_steps_text = json.dumps(pr_dist["steps"])
    checkout = next((step for step in pr_dist["steps"] if step.get("uses", "").startswith("actions/checkout@")), None)
    require(checkout is not None and (checkout.get("with", {}) or {}).get("ref") == "${{ github.event.pull_request.head.sha }}", "PR Composer validation must check out the exact PR head SHA")
    require((checkout.get("with", {}) or {}).get("persist-credentials") is False, "PR Composer validation must not persist credentials")
    require("create_composer_dist.py" in pr_steps_text, "PR Composer validation must reuse the shared ZIP producer")
    require("check_composer_dist_consumer.py" in pr_steps_text, "PR Composer validation must run the isolated pure/native consumer check")
    require("cargo build" not in pr_steps_text, "PR Composer validation must not rebuild the native payload")
    download = next((step for step in pr_dist["steps"] if step.get("uses", "").startswith("actions/download-artifact@")), None)
    require(download is not None and (download.get("with", {}) or {}).get("name") == "native-distribution-x86_64-unknown-linux-gnu", "PR Composer validation must reuse the Linux native payload artifact built in this run")
    require("SOURCE_REF" in pr_steps_text and "source_ref" in pr_steps_text, "PR Composer validation must bind the reused payload to the exact PR head SHA")
    require(not any("secrets." in json.dumps(step) for step in pr_dist["steps"]), "PR Composer validation must not use secrets")
    require(not any(step.get("uses", "").startswith("softprops/action-gh-release@") for step in pr_dist["steps"]), "PR Composer validation must not publish a GitHub Release")
    require(not any("composer publish" in step.get("run", "").lower() for step in pr_dist["steps"]), "PR Composer validation must not publish a Composer package")
    require("listWorkflowRuns" not in pr_steps_text, "PR Composer validation must not require successful main CI")

    for relative in (
        "scripts/create_composer_dist.py",
        "scripts/check_composer_dist_consumer.py",
        "scripts/composer_dist_pure_check.php",
        "scripts/check_release_artifacts.py",
    ):
        require((ROOT / relative).is_file(), f"missing required distribution verifier: {relative}")
    composer_creator = read("scripts/create_composer_dist.py")
    require('subprocess.check_output(["git", "archive", "--format=tar", revision], cwd=root)' in composer_creator, "Composer ZIP must be built only from the exact read-only `git archive --format=tar <pinned SOURCE_REF revision>` command")
    for expected in ("SOURCE_REF", "git_tree", "packaged_tree != git_tree"):
        require(expected in composer_creator, f"Composer ZIP source proof lacks {expected}")
    consumer = read("scripts/check_composer_dist_consumer.py")
    for expected in ('type": "package"', 'php, "-n"', 'must-not-exist-native-library', 'autoload resolved outside installed Composer dist', 'KTAV_LIB_PATH', 'file', '--prefer-dist', 'installation-source'):
        require(expected in consumer, f"isolated Composer consumer proof lacks {expected}")
    pure_helper = read("scripts/composer_dist_pure_check.php")
    require("class_exists(NativeLib::class, false)" in pure_helper, "pure mode must prove native classes were not initialized")
    require("vendor/autoload.php" in pure_helper and "ReflectionClass" in pure_helper, "pure helper must load the installed autoloader and reflect PureBackend from the dist copy")

    artifact_check = read("scripts/check_release_artifacts.py")
    for asset in ASSETS:
        require(asset in artifact_check, f"release completeness validator omits {asset}")
    require(".NOTICE.json" in artifact_check and ".NOTICE.manifest.json" in artifact_check, "release completeness validator must include notice sidecars")
    require("source_ref" in artifact_check and "binary_sha256" in artifact_check, "native artifacts must be source- and digest-bound")
    subprocess.run(["ruby", "ci/check_native_distribution.rb"], cwd=ROOT, check=True)
    print("PHP release workflow, six canonical platforms, Composer ZIP and isolated consumers are guarded")


if __name__ == "__main__":
    main()
