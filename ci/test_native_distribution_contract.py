"""Check the release workflow's canonical platform matrix and gates."""

from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    "ci/check_native_distribution.rb",
    ".github/workflows/native-distribution.yml",
    ".github/workflows/windows-gnu-cabi-candidate.yml",
    ".github/workflows/native-distribution-check.yml",
    ".github/workflows/release.yml",
    ".github/workflows/ci.yml",
    "scripts/stage_php_gnu_release.py",
    "scripts/create_composer_dist.py",
    "scripts/check_composer_dist_consumer.py",
    "scripts/composer_dist_pure_check.php",
    "scripts/check_release_artifacts.py",
    "scripts/check_native_distribution.py",
    "scripts/release_source_validation.cjs",
]
GNU = ".github/workflows/windows-gnu-cabi-candidate.yml"
NATIVE = ".github/workflows/native-distribution.yml"


class NativeDistributionContractTests(unittest.TestCase):
    def check(self, path=None, before=None, after=None):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name in FILES:
                destination = root / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / name, destination)
            if path is not None:
                destination = root / path
                text = destination.read_text(encoding="utf-8")
                self.assertEqual(text.count(before), 1, "unique mutation anchor")
                destination.write_text(text.replace(before, after), encoding="utf-8")
            return subprocess.run(
                [sys.executable, "-I", "scripts/check_native_distribution.py"],
                cwd=root,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=30,
            )

    def reject(self, path, before, after, reason):
        result = self.check(path, before, after)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(reason, result.stderr)

    def test_actual_release_contract_is_accepted(self):
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("six canonical platforms", result.stdout)

    def test_missing_genuine_gnu_target_is_rejected(self):
        # The ordered Python checker's exact early failure for the GNU
        # matrix fires before the Ruby guard runs; expect that exact
        # message, not the Ruby one.
        self.reject(GNU, "          - target: aarch64-pc-windows-gnullvm\n            compiler:", "          - target: aarch64-pc-windows-msvc\n            compiler:", "GNU workflow targets must be exactly x86_64/aarch64-pc-windows-gnullvm")

    def test_missing_source_forwarding_is_rejected(self):
        self.reject(NATIVE, "      source-ref: ${{ inputs.source-ref }}\n", "      source-ref: fixed-unreviewed-source\n", "GNU source is not forwarded")

    def test_missing_consumer_success_gate_is_rejected(self):
        self.reject(GNU, "    needs: [cabi-gnullvm, php-consumers]\n", "    needs: [cabi-gnullvm]\n", "missing complete GNU consumer gate")

    def test_wrong_arm_runner_is_rejected(self):
        self.reject(GNU, "          - os: windows-11-arm\n", "          - os: windows-latest\n", "incomplete genuine PHP consumer matrix")

    def test_missing_notice_sidecar_is_rejected(self):
        self.reject("scripts/stage_php_gnu_release.py", "asset.name + '.NOTICE.manifest.json'", "asset.name + '.unexpected.json'", "missing GNU delivery role .NOTICE.manifest.json")

    def test_missing_release_validation_dependency_is_rejected(self):
        # Anchor on the release JOB's needs (job name line included) —
        # the bare needs line is repeated verbatim by the rehearsal job
        # and must never be mutated ambiguously.
        self.reject(
            ".github/workflows/release.yml",
            "  release:\n    name: Publish verified six-platform release\n    needs: [validate-source, build-native, composer-dist, composer-consumer]\n",
            "  release:\n    name: Publish verified six-platform release\n    needs: [build-native]\n",
            "release is missing source, ZIP, native producer or dist consumer gate",
        )

    def test_rehearsal_gate_mutation_is_not_ambiguous(self):
        # Mutating the rehearsal needs must trip the dedicated rehearsal
        # needs guard (not the release gate) — the static check requires
        # rehearsal's exact needs list, so this mutation fails.
        result = self.check(
            ".github/workflows/release.yml",
            "  rehearsal:\n    name: Non-publishing release rehearsal\n    needs: [validate-source, build-native, composer-dist, composer-consumer]\n",
            "  rehearsal:\n    name: Non-publishing release rehearsal\n    needs: [build-native]\n",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("rehearsal must mirror the exact release dependency gate", result.stderr)

    def test_gnu_targets_are_required_in_combined_matrix_proof(self):
        self.reject("scripts/check_native_distribution.py", 'require({item["target"] for item in gnu_matrix} == {item["target"] for item in GNU_TARGETS}', 'require({item["target"] for item in gnu_matrix} == set()', "GNU workflow targets must be exactly x86_64/aarch64-pc-windows-gnullvm")

    def test_arbitrary_release_tag_is_rejected_by_contract(self):
        # The tag syntax lives in the pure validator module the workflow
        # requires; weakening it there must fail the contract guard.
        self.reject("scripts/release_source_validation.cjs", "v(0|[1-9][0-9]*)", "v.*", "tag syntax is not restricted to stable vMAJOR.MINOR.PATCH")

    def test_missing_successful_ci_verification_is_rejected(self):
        self.reject("scripts/release_source_validation.cjs", "run.conclusion === 'success'", "run.conclusion === 'cancelled'", "successful CI is not required")

    def test_tag_push_trigger_must_never_return(self):
        # Re-introducing a tag push trigger must fail the trigger guard:
        # publication is dispatch-only (an old workflow pinned to an older
        # commit remains an external admin-level protection decision).
        self.reject(
            ".github/workflows/release.yml",
            "on:\n  workflow_dispatch:",
            "on:\n  push:\n    tags:\n      - \"v*\"\n  workflow_dispatch:",
            "release workflow must not trigger on pushes, tags or schedules",
        )

    def test_publication_requires_the_validated_dispatch_tag(self):
        self.reject(
            ".github/workflows/release.yml",
            "inputs['release-tag'] != '' && inputs['release-tag'] == needs.validate-source.outputs.release-tag",
            "false",
            "publication must require the exact validated dispatch release tag",
        )

    def test_publication_requires_explicit_publish_authorization(self):
        # Dropping publish=true from the release condition must fail the
        # explicit-authorization guard: dry-run is the default.
        self.reject(
            ".github/workflows/release.yml",
            "if: inputs.publish == true && inputs['release-tag'] != ''",
            "if: inputs['release-tag'] != ''",
            "publication must require explicit publish=true authorization",
        )

    def test_publish_input_must_default_to_dry_run(self):
        # Flipping the publish input default to true would publish on a
        # plain dispatch; the ordered static guard must reject it.
        self.reject(
            ".github/workflows/release.yml",
            "        type: boolean\n        default: false",
            "        type: boolean\n        default: true",
            "dispatch must carry an explicit publish boolean input defaulting to false (dry-run by default)",
        )

    def test_validator_must_refuse_publish_true_without_a_tag(self):
        self.reject(
            "scripts/release_source_validation.cjs",
            "publish && (typeof tag !== 'string' || tag.trim() === '')",
            "false && (typeof tag !== 'string' || tag.trim() === '')",
            "the validator must reject publish=true with an empty release-tag",
        )

    def test_helper_must_be_checked_out_from_the_immutable_event_sha(self):
        # Loading the validator helper from a movable ref (github.ref)
        # instead of the pinned event commit (github.sha) must fail.
        self.reject(
            ".github/workflows/release.yml",
            "          ref: ${{ github.sha }}\n          persist-credentials: false",
            "          ref: ${{ github.ref }}\n          persist-credentials: false",
            "validator helper must be checked out from the immutable dispatch event SHA github.sha",
        )

    def test_publisher_must_pin_target_commitish_to_the_source_sha(self):
        self.reject(
            ".github/workflows/release.yml",
            "target_commitish: ${{ needs.validate-source.outputs.source-ref }}",
            "target_commitish: ${{ github.ref }}",
            "GitHub Release target_commitish must be pinned to the exact validated source SHA",
        )

    def test_prepublish_tag_recheck_is_required_before_the_publisher(self):
        # Removing the immediate pre-publication recheck (mutable-tag
        # TOCTOU guard) must fail the dedicated recheck guard. The bare
        # `validator.requireTagResolvesTo(tag, source, tagged.data.sha);`
        # line now appears in three scripts (validate-source, the
        # release recheck and the rehearsal no-write late check), so the
        # mutation is anchored to the UNIQUE release recheck step name
        # plus its env/script header instead of the bare line. The
        # step name plus the env header never appears in the rehearsal
        # recheck (a different step name), so the anchor count is 1.
        self.reject(
            ".github/workflows/release.yml",
            (
                "      - name: Recheck the release tag immediately before publication (mutable-tag TOCTOU guard)\n"
                "        uses: actions/github-script@v7\n"
                "        env:\n"
                "          RELEASE_TAG: ${{ inputs['release-tag'] }}\n"
                "          SOURCE_REF: ${{ needs.validate-source.outputs.source-ref }}\n"
                "          LIB_VERSION: ${{ needs.validate-source.outputs.version }}\n"
                "        with:\n"
                "          script: |\n"
                "            const validator = require(process.cwd() + '/event-sha/scripts/release_source_validation.cjs');\n"
                "            validator.requireTrustedDispatchRef(context.ref);\n"
                "            // Untrusted values are passed ONLY through env (never\n"
                "            // interpolated into the script source), then revalidated by\n"
                "            // the pure helper before any API call.\n"
                "            const tag = validator.validateReleaseTag(process.env.RELEASE_TAG, process.env.LIB_VERSION);\n"
                "            const source = process.env.SOURCE_REF;\n"
                "            const tagged = await github.rest.repos.getCommit({ owner: context.repo.owner, repo: context.repo.repo, ref: validator.releaseTagRef(tag) });\n"
                "            // Fail closed if the tag moved after validation.\n"
                "            validator.requireTagResolvesTo(tag, source, tagged.data.sha);"
            ),
            (
                "      - name: Recheck the release tag immediately before publication (mutable-tag TOCTOU guard)\n"
                "        uses: actions/github-script@v7\n"
                "        with:\n"
                "          script: |\n"
                "            // recheck removed"
            ),
            "a github-script tag recheck must run immediately before the GitHub Release publisher",
        )

    def test_recheck_untrusted_values_must_cross_through_step_env(self):
        # Removing the env block from the pre-publication recheck (the
        # historical pattern interpolated the tag into the JS single-
        # quoted literals) must fail the env-based input guard.
        self.reject(
            ".github/workflows/release.yml",
            (
                "(mutable-tag TOCTOU guard)\n"
                "        uses: actions/github-script@v7\n"
                "        env:\n"
                "          RELEASE_TAG: ${{ inputs['release-tag'] }}\n"
                "          SOURCE_REF: ${{ needs.validate-source.outputs.source-ref }}\n"
                "          LIB_VERSION: ${{ needs.validate-source.outputs.version }}\n"
            ),
            "(mutable-tag TOCTOU guard)\n        uses: actions/github-script@v7\n",
            "the pre-publication recheck must pass the tag, source SHA and version through step env",
        )

    def test_rehearsal_late_check_untrusted_values_must_cross_through_step_env(self):
        # The rehearsal no-write late check must pass the untrusted tag
        # through step env too; dropping its env block must fail.
        self.reject(
            ".github/workflows/release.yml",
            (
                "(no-write late tag check)\n"
                "        if: inputs['release-tag'] != ''\n"
                "        uses: actions/github-script@v7\n"
                "        env:\n"
                "          RELEASE_TAG: ${{ inputs['release-tag'] }}\n"
                "          SOURCE_REF: ${{ needs.validate-source.outputs.source-ref }}\n"
                "          LIB_VERSION: ${{ needs.validate-source.outputs.version }}\n"
            ),
            "(no-write late tag check)\n        if: inputs['release-tag'] != ''\n        uses: actions/github-script@v7\n",
            "the rehearsal late tag check must pass the tag, source SHA and version through step env",
        )

    def test_tag_must_be_queried_through_an_explicit_refs_tags_ref(self):
        self.reject(
            ".github/workflows/release.yml",
            "repos.getCommit({ owner, repo, ref: validator.releaseTagRef(tag) })",
            "repos.getCommit({ owner, repo, ref: tag })",
            "release tag must be queried through its explicit refs/tags/<tag> ref",
        )

    def test_release_must_be_pinned_to_the_dispatch_tag(self):
        self.reject(
            ".github/workflows/release.yml",
            "tag_name: ${{ inputs['release-tag'] }}",
            "tag_name: ${{ github.ref_name }}",
            "GitHub Release must be pinned to the exact validated dispatch tag",
        )

    def test_release_tag_must_resolve_to_the_selected_commit(self):
        self.reject(
            ".github/workflows/release.yml",
            "if (tagged.data.sha !== source)",
            "if (false)",
            "release tag must resolve to the exact selected commit",
        )

    def test_rehearsal_must_run_without_explicit_publish_authorization(self):
        self.reject(
            ".github/workflows/release.yml",
            "if: inputs.publish != true",
            "if: inputs.publish == true",
            "a dispatch without explicit publish=true must run a non-publishing rehearsal",
        )

    def test_consumer_must_require_native_producer(self):
        self.reject(".github/workflows/release.yml", "needs: [validate-source, composer-dist, build-native]", "needs: [validate-source, composer-dist]", "dist consumers must require source-bound native producer")

    def test_rehearsal_must_remain_manual(self):
        # Anchor on the rehearsal job's own validation step (unique in the
        # file — the release job's completeness check has a different
        # step name); replacing it must trip the rehearsal artifact guard.
        self.reject(
            ".github/workflows/release.yml",
            "Validate all six assets and Composer dist without publication\n        shell: bash\n        env:\n          SOURCE_REF: ${{ needs.validate-source.outputs.source-ref }}\n        run: |\n          set -euo pipefail\n          python -I scripts/check_release_artifacts.py",
            "Validate all six assets and Composer dist without publication\n        shell: bash\n        env:\n          SOURCE_REF: ${{ needs.validate-source.outputs.source-ref }}\n        run: |\n          set -euo pipefail\n          true",
            "rehearsal must check all release artifacts",
        )

    def test_sixth_artifact_is_required(self):
        # Mutate the Windows GNU workflow's stage-release matrix asset
        # (the anchor exists only there — native-distribution.yml has no
        # Windows ARM entry at all). The combined six-platform guard
        # must reject the resulting asset set.
        # stage-release guard fires before the combined guard, so the
        # fail-closed message is the staging-matrix pairing error.
        self.reject(GNU, "            asset: ktav_cabi-windows-arm64.dll", "            asset: ktav_cabi-windows-msvc.dll", "GNU staging matrix must pair every gnullvm target with its exact canonical asset")

    def test_composer_tree_must_be_built_by_exact_git_archive_command(self):
        # The generic "archive" token mutation gave false assurance: the
        # word still appeared in the file after mutation. Mutate the
        # EXACT read-only archive command instead (unique anchor) and
        # pin the mutation to `git status` so only the exact, pinned-
        # revision, read-only archive command can satisfy the guard.
        self.reject(
            "scripts/create_composer_dist.py",
            'subprocess.check_output(["git", "archive", "--format=tar", revision], cwd=root)',
            'subprocess.check_output(["git", "status", "--porcelain"], cwd=root)',
            "Composer ZIP must be built only from the exact read-only `git archive --format=tar <pinned SOURCE_REF revision>` command",
        )

    def test_trusted_dispatch_ref_must_be_enforced_by_validator_module(self):
        # Weakening the pinned trusted dispatch ref in the pure
        # validator module must trip the exact-constant guard.
        self.reject(
            "scripts/release_source_validation.cjs",
            "const TRUSTED_DISPATCH_REF = 'refs/heads/main';",
            "const TRUSTED_DISPATCH_REF = 'refs/heads/release';",
            "trusted release dispatch ref must be exactly refs/heads/main",
        )

    def test_release_job_condition_must_pin_trusted_main_ref(self):
        # Removing the workflow-level ref condition from the release
        # job `if` must trip the publication-condition guard.
        self.reject(
            ".github/workflows/release.yml",
            " && github.ref == 'refs/heads/main'",
            "",
            "publication job must be pinned to the trusted dispatch ref refs/heads/main by its workflow condition",
        )


if __name__ == "__main__":
    unittest.main()
