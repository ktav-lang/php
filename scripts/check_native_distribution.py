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
    require(release_on.get("push", {}).get("tags") == ["v*"], "release must validate all candidate v* tags")
    require(bool(release_on.get("workflow_dispatch", {}).get("inputs", {}).get("source-ref", {}).get("required")), "manual rehearsal requires an exact source SHA")

    validator = next((step for step in jobs["validate-source"]["steps"] if step.get("uses", "").startswith("actions/github-script@")), None)
    script = (validator or {}).get("with", {}).get("script", "")
    for expected, message in (
        ("getCommit", "exact source commit is not verified"),
        ("compareCommits", "source ancestry is not verified"),
        ("ci.yml", "PHP CI run is not required"),
        ("run.conclusion === 'success'", "successful CI is not required"),
        ("run.head_branch === 'main'", "CI success is not bound to main"),
        ("v(0|[1-9][0-9]*)", "tag syntax is not restricted to stable vMAJOR.MINOR.PATCH"),
        ("tag !== `v${version}`", "tag and NativeLib version are not matched"),
    ):
        require(expected in script, message)

    release_job = jobs["release"]
    require(set(release_job.get("needs", [])) == {"validate-source", "build-native", "composer-dist", "composer-consumer"}, "release is missing source, ZIP, native producer or dist consumer gate")
    require("github.event_name == 'push'" in release_job.get("if", ""), "publication must be push-tag-only")
    require(any(step.get("uses", "").startswith("softprops/action-gh-release@") for step in release_job["steps"]), "GitHub Release publisher is missing")
    require(not any("composer publish" in step.get("run", "").lower() for step in release_job["steps"]), "release must not publish through Composer")
    require(any("check_release_artifacts.py" in step.get("run", "") for step in release_job["steps"]), "release must validate all publication inputs")

    rehearsal = jobs["rehearsal"]
    require(set(rehearsal.get("needs", [])) == {"validate-source", "build-native", "composer-dist", "composer-consumer"}, "rehearsal must mirror the exact release dependency gate")
    require(rehearsal.get("if") == "github.event_name == 'workflow_dispatch'", "manual dispatch must run a rehearsal")
    require(any("check_release_artifacts.py" in step.get("run", "") for step in rehearsal["steps"]), "rehearsal must check all release artifacts")
    require(not any(step.get("uses", "").startswith("softprops/action-gh-release@") for step in rehearsal["steps"]), "rehearsal must not publish a GitHub Release")
    require(not any("composer publish" in step.get("run", "").lower() for step in rehearsal["steps"]), "rehearsal must not publish a Composer package")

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
    require(caller.get("uses") == ".github/workflows/native-distribution.yml", "PR native payload producer must be the shared verified distribution workflow")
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
    for expected in ("git", "archive", "SOURCE_REF", "git_tree", "packaged_tree != git_tree"):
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
