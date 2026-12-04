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
        self.reject(GNU, "          - target: aarch64-pc-windows-gnullvm\n            compiler:", "          - target: aarch64-pc-windows-msvc\n            compiler:", "wrong GNU target matrix")

    def test_missing_source_forwarding_is_rejected(self):
        self.reject(NATIVE, "      source-ref: ${{ inputs.source-ref }}\n", "      source-ref: fixed-unreviewed-source\n", "GNU source is not forwarded")

    def test_missing_consumer_success_gate_is_rejected(self):
        self.reject(GNU, "    needs: [cabi-gnullvm, php-consumers]\n", "    needs: [cabi-gnullvm]\n", "missing complete GNU consumer gate")

    def test_wrong_arm_runner_is_rejected(self):
        self.reject(GNU, "          - os: windows-11-arm\n", "          - os: windows-latest\n", "incomplete genuine PHP consumer matrix")

    def test_missing_notice_sidecar_is_rejected(self):
        self.reject("scripts/stage_php_gnu_release.py", "asset.name + '.NOTICE.manifest.json'", "asset.name + '.unexpected.json'", "missing .NOTICE.manifest.json")

    def test_missing_release_validation_dependency_is_rejected(self):
        # Anchor on the release JOB's needs (job name line included) —
        # the bare needs line is repeated verbatim by the rehearsal job
        # and must never be mutated ambiguously.
        self.reject(
            ".github/workflows/release.yml",
            "  release:\n    name: Publish verified six-platform release\n    needs: [validate-source, build-native, composer-dist, composer-consumer]\n",
            "  release:\n    name: Publish verified six-platform release\n    needs: [build-native]\n",
            "release is missing mandatory source, producer, ZIP or consumer gate",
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
        self.reject(".github/workflows/release.yml", "v(0|[1-9][0-9]*)", "v.*", "release source validation lacks v(0|[1-9]")

    def test_missing_successful_ci_verification_is_rejected(self):
        self.reject(".github/workflows/release.yml", "run.conclusion === 'success'", "run.conclusion === 'cancelled'", "release source validation lacks conclusion === 'success'")

    def test_consumer_must_require_native_producer(self):
        self.reject(".github/workflows/release.yml", "needs: [validate-source, composer-dist, build-native]", "needs: [validate-source, composer-dist]", "dist consumers must require source-bound native producer")

    def test_rehearsal_must_remain_manual(self):
        self.reject(".github/workflows/release.yml", "if: github.event_name == 'workflow_dispatch'", "if: github.event_name == 'push'", "manual dispatch must execute a non-publishing rehearsal")

    def test_sixth_artifact_is_required(self):
        # Mutate the Windows GNU workflow's stage-release matrix asset
        # (the anchor exists only there — native-distribution.yml has no
        # Windows ARM entry at all). The combined six-platform guard
        # must reject the resulting asset set.
        # stage-release guard fires before the combined guard, so the
        # fail-closed message is the staging-matrix pairing error.
        self.reject(GNU, "            asset: ktav_cabi-windows-arm64.dll", "            asset: ktav_cabi-windows-msvc.dll", "GNU staging matrix must pair every gnullvm target with its exact canonical asset")

    def test_composer_tree_must_be_bound_to_git_archive(self):
        self.reject("scripts/create_composer_dist.py", '["git", "archive", "--format=tar", revision]', '["git", "status"]', "Composer ZIP provenance guard lacks archive")


if __name__ == "__main__":
    unittest.main()
