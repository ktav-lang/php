"""Pure unit tests for check_release_artifacts.py with synthetic inputs.

No network and no real release artifacts: each test builds a complete or
deliberately incomplete synthetic artifact set in a temporary directory
and exercises the REAL validation logic (validate_release_inputs) that
both the publication job and the non-publishing rehearsal job run.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_release_artifacts import TARGETS, validate_release_inputs  # noqa: E402

SOURCE_REF = "a" * 40
VERSION = "0.9.0"


def _binary_bytes(name: str) -> bytes:
    return b"\x7fKTAV synthetic binary " + name.encode() + b"\x00\x01"


def _write_native_assets(directory: Path, skip: str | None = None) -> None:
    """Write the exact six canonical assets, each with both notice
    sidecars. If `skip` names an asset, that asset (and only its binary)
    is omitted — the missing-sixth-asset negative scenario."""
    for asset, target in TARGETS.items():
        if asset == skip:
            continue
        binary = _binary_bytes(asset)
        notice = json.dumps(
            {"schema_version": 1, "target": target, "asset": asset, "notices": [{"spdx": "MIT"}]},
            sort_keys=True,
        ).encode()
        sidecar = {
            "source_ref": SOURCE_REF,
            "target": target,
            "binary_sha256": hashlib.sha256(binary).hexdigest(),
            "notice_sha256": hashlib.sha256(notice).hexdigest(),
        }
        (directory / asset).write_bytes(binary)
        (directory / (asset + ".NOTICE.json")).write_bytes(notice)
        (directory / (asset + ".NOTICE.manifest.json")).write_text(
            json.dumps(sidecar, sort_keys=True), encoding="utf-8"
        )


def _write_composer_dist(directory: Path) -> None:
    """Write a synthetic Composer ZIP plus its exact attestation."""
    members = {
        "composer.json": b'{"name": "ktav-lang/ktav", "version": "' + VERSION.encode() + b'"}',
        "src/NativeLib.php": b"<?php declare(strict_types=1);",
        "src/PureBackend.php": b"<?php declare(strict_types=1);",
    }
    archive_name = f"ktav-lang-ktav-{VERSION}.zip"
    archive_path = directory / archive_name
    with zipfile.ZipFile(archive_path, "x", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name, data in sorted(members.items()):
            bundle.writestr(name, data)
    entries = {
        name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        for name, data in sorted(members.items())
    }
    record = {
        "schema_version": 1,
        "package": "ktav-lang/ktav",
        "version": VERSION,
        "source_ref": SOURCE_REF,
        "archive": archive_name,
        "archive_sha256": hashlib.sha256(archive_path.read_bytes()).hexdigest(),
        "entries": entries,
    }
    (directory / f"ktav-lang-ktav-{VERSION}.dist.json").write_text(
        json.dumps(record, sort_keys=True), encoding="utf-8"
    )


class CheckReleaseArtifactsTest(unittest.TestCase):
    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self._temporary.cleanup)
        root = Path(self._temporary.name)
        self.native = root / "native"
        self.composer = root / "composer"
        self.native.mkdir()
        self.composer.mkdir()

    def test_complete_six_asset_set_is_accepted(self):
        _write_native_assets(self.native)
        _write_composer_dist(self.composer)
        report = validate_release_inputs(self.native, self.composer, SOURCE_REF)
        self.assertEqual(report["native_assets"], 6)
        self.assertTrue(report["complete"])
        self.assertEqual(report["source_ref"], SOURCE_REF)
        self.assertEqual(report["composer_archive"], f"ktav-lang-ktav-{VERSION}.zip")

    # Negative CI scenario: the SIXTH canonical asset missing from the
    # downloaded native distribution must fail the REAL completeness
    # validator, on both the publishing and rehearsal paths.
    def test_missing_sixth_asset_is_rejected(self):
        sixth = "ktav_cabi-windows-arm64.dll"
        _write_native_assets(self.native, skip=sixth)
        _write_composer_dist(self.composer)
        with self.assertRaises(ValueError) as caught:
            validate_release_inputs(self.native, self.composer, SOURCE_REF)
        self.assertIn("native distribution files differ", str(caught.exception))
        self.assertIn(sixth, str(caught.exception))

    def test_tampered_binary_digest_is_rejected(self):
        _write_native_assets(self.native)
        asset = "libktav_cabi-linux-amd64.so"
        (self.native / asset).write_bytes(_binary_bytes(asset) + b"tampered")
        _write_composer_dist(self.composer)
        with self.assertRaises(ValueError) as caught:
            validate_release_inputs(self.native, self.composer, SOURCE_REF)
        self.assertIn(f"native artifact digest differs: {asset}", str(caught.exception))

    def test_provenance_bound_to_a_different_sha_is_rejected(self):
        _write_native_assets(self.native)
        _write_composer_dist(self.composer)
        sidecar_path = self.native / "libktav_cabi-linux-arm64.so.NOTICE.manifest.json"
        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
        sidecar["source_ref"] = "b" * 40
        sidecar_path.write_text(json.dumps(sidecar, sort_keys=True), encoding="utf-8")
        with self.assertRaises(ValueError) as caught:
            validate_release_inputs(self.native, self.composer, SOURCE_REF)
        self.assertIn("native artifact provenance differs", str(caught.exception))

    def test_wrong_target_in_sidecar_is_rejected(self):
        _write_native_assets(self.native)
        _write_composer_dist(self.composer)
        sidecar_path = self.native / "libktav_cabi-darwin-arm64.dylib.NOTICE.manifest.json"
        sidecar = json.loads(sidecar_path.read_text(encoding="utf-8"))
        sidecar["target"] = "x86_64-unknown-linux-gnu"
        sidecar_path.write_text(json.dumps(sidecar, sort_keys=True), encoding="utf-8")
        with self.assertRaises(ValueError) as caught:
            validate_release_inputs(self.native, self.composer, SOURCE_REF)
        self.assertIn("native artifact provenance differs", str(caught.exception))

    def test_unexpected_extra_native_file_is_rejected(self):
        _write_native_assets(self.native)
        (self.native / "libktav_cabi-freebsd-amd64.so").write_bytes(b"extra")
        _write_composer_dist(self.composer)
        with self.assertRaises(ValueError) as caught:
            validate_release_inputs(self.native, self.composer, SOURCE_REF)
        self.assertIn("native distribution files differ", str(caught.exception))
        self.assertIn("extra", str(caught.exception))

    # Negative CI scenario: a SHA-shaped but wrong source reference must
    # fail closed even with a complete artifact set.
    def test_mismatched_source_ref_is_rejected(self):
        _write_native_assets(self.native)
        _write_composer_dist(self.composer)
        with self.assertRaises(ValueError) as caught:
            validate_release_inputs(self.native, self.composer, "b" * 40)
        self.assertIn("native artifact provenance differs", str(caught.exception))

    def test_non_sha_source_ref_is_rejected(self):
        _write_native_assets(self.native)
        _write_composer_dist(self.composer)
        for bad in ("", "main", "v0.9.0", "a" * 39, "a" * 41, "g" * 40):
            # validate_release_inputs raises SystemExit (not ValueError)
            # for a non-SHA source reference.
            with self.assertRaises(SystemExit):
                validate_release_inputs(self.native, self.composer, bad)

    def test_missing_composer_attestation_is_rejected(self):
        _write_native_assets(self.native)
        _write_composer_dist(self.composer)
        (self.composer / f"ktav-lang-ktav-{VERSION}.dist.json").unlink()
        with self.assertRaises(ValueError) as caught:
            validate_release_inputs(self.native, self.composer, SOURCE_REF)
        self.assertIn("exactly one verified Composer ZIP attestation", str(caught.exception))

    def test_composer_zip_content_drift_is_rejected(self):
        _write_native_assets(self.native)
        _write_composer_dist(self.composer)
        archive = self.composer / f"ktav-lang-ktav-{VERSION}.zip"
        data = bytearray(archive.read_bytes())
        data[-20:] = b"\x00" * 20  # flip trailing bytes: digest no longer attested
        archive.write_bytes(bytes(data))
        with self.assertRaises(ValueError) as caught:
            validate_release_inputs(self.native, self.composer, SOURCE_REF)
        message = str(caught.exception)
        self.assertTrue(
            "Composer ZIP package identity or digest differs" in message
            or "Composer ZIP contents differ" in message,
            message,
        )


if __name__ == "__main__":
    unittest.main()
