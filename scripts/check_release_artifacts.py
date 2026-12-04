#!/usr/bin/env python3
"""Fail-closed validation of the complete, source-bound release artifacts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import stat
import sys
import zipfile

TARGETS = {
    "libktav_cabi-linux-amd64.so": "x86_64-unknown-linux-gnu",
    "libktav_cabi-linux-arm64.so": "aarch64-unknown-linux-gnu",
    "libktav_cabi-darwin-amd64.dylib": "x86_64-apple-darwin",
    "libktav_cabi-darwin-arm64.dylib": "aarch64-apple-darwin",
    "ktav_cabi-windows-amd64.dll": "x86_64-pc-windows-gnullvm",
    "ktav_cabi-windows-arm64.dll": "aarch64-pc-windows-gnullvm",
}
SHA = re.compile(r"[0-9a-f]{40}\Z")


def files_exact(directory: Path, wanted: set[str], label: str) -> None:
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError(f"{label} path must be a regular directory")
    actual = {path.name for path in directory.iterdir()}
    if actual != wanted:
        raise ValueError(f"{label} files differ (missing={sorted(wanted - actual)}, extra={sorted(actual - wanted)})")
    for path in directory.iterdir():
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"{label} contains a non-regular file: {path.name}")


def validate_release_inputs(native_dir: Path, composer_dir: Path, source_ref: str) -> dict:
    if SHA.fullmatch(source_ref) is None:
        raise SystemExit("expected an exact source commit SHA")
    if any(path.is_symlink() for path in native_dir.iterdir()):
        raise ValueError("native distribution directory must not contain symlinks")
    native_expected = {name for asset in TARGETS for name in (asset, asset + ".NOTICE.json", asset + ".NOTICE.manifest.json")}
    files_exact(native_dir, native_expected, "native distribution")
    for asset, target in TARGETS.items():
        binary = native_dir / asset
        sidecar = json.loads((native_dir / (asset + ".NOTICE.manifest.json")).read_text(encoding="utf-8"))
        notice = (native_dir / (asset + ".NOTICE.json")).read_bytes()
        if sidecar.get("source_ref") != source_ref or sidecar.get("target") != target:
            raise ValueError(f"native artifact provenance differs: {asset}")
        if sidecar.get("binary_sha256") != hashlib.sha256(binary.read_bytes()).hexdigest():
            raise ValueError(f"native artifact digest differs: {asset}")
        if sidecar.get("notice_sha256") != hashlib.sha256(notice).hexdigest():
            raise ValueError(f"native notice sidecar differs: {asset}")
        bundle = json.loads(notice)
        if bundle.get("schema_version") != 1 or hashlib.sha256(notice).hexdigest() != sidecar.get("notice_sha256"):
            raise ValueError(f"native notice resource is invalid: {asset}")

    if any(path.is_symlink() for path in composer_dir.rglob("*")):
        raise ValueError("Composer distribution directory must not contain symlinks")
    records = list(composer_dir.glob("ktav-lang-ktav-*.dist.json"))
    if len(records) != 1:
        raise ValueError("exactly one verified Composer ZIP attestation is required")
    composer_record_path = records[0]
    record = json.loads(composer_record_path.read_text(encoding="utf-8"))
    record_match = re.fullmatch(r"ktav-lang-ktav-((0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*))\.dist\.json", composer_record_path.name)
    if record_match is None:
        raise ValueError("Composer attestation filename must contain a stable version")
    zip_name = record.get("archive")
    json_name = composer_record_path.name
    expected_zip = f"ktav-lang-ktav-{record_match.group(1)}.zip"
    if not isinstance(zip_name, str) or zip_name != expected_zip:
        raise ValueError("attestation names no version-matched Composer ZIP")
    files_exact(composer_dir, {zip_name, json_name}, "Composer distribution")
    archive = composer_dir / zip_name
    if record.get("source_ref") != source_ref or record.get("version") != record_match.group(1):
        raise ValueError("Composer ZIP attestation does not match release source or version")
    if record.get("package") != "ktav-lang/ktav" or record.get("archive_sha256") != hashlib.sha256(archive.read_bytes()).hexdigest():
        raise ValueError("Composer ZIP package identity or digest differs")
    with zipfile.ZipFile(archive) as bundle:
        members = [item for item in bundle.infolist() if not item.is_dir()]
        if not members:
            raise ValueError("Composer ZIP is empty")
        raw_entries = {}
        for item in bundle.infolist():
            name = item.filename[:-1] if item.is_dir() else item.filename
            if name.startswith("/") or "\\" in name or any(part in ("", ".", "..") for part in name.split("/")):
                raise ValueError(f"unsafe Composer ZIP path: {name}")
            if item.is_dir():
                continue
            mode = item.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise ValueError(f"Composer ZIP contains a symlink: {item.filename}")
            if item.filename in raw_entries:
                raise ValueError(f"Composer ZIP contains a duplicate path: {item.filename}")
            raw_entries[item.filename] = bundle.read(item)
    roots = {name.split("/", 1)[0] for name in raw_entries}
    if len(roots) == 1 and all("/" in name for name in raw_entries):
        prefix = next(iter(roots)) + "/"
        raw_entries = {name[len(prefix):]: data for name, data in raw_entries.items()}
    entries = {name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)} for name, data in raw_entries.items()}
    if entries != record.get("entries"):
        raise ValueError("Composer ZIP contents differ from its source-tree attestation")
    return {"source_ref": source_ref, "native_assets": len(TARGETS), "composer_archive": zip_name, "archive_sha256": record["archive_sha256"], "complete": True}


def main() -> None:
    if len(sys.argv) != 4:
        raise SystemExit("usage: check_release_artifacts.py NATIVE_DIRECTORY COMPOSER_DIRECTORY SOURCE_REF")
    print(json.dumps(validate_release_inputs(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]), sort_keys=True))


if __name__ == "__main__":
    main()
