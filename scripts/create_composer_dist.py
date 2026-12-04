#!/usr/bin/env python3
"""Create a Composer ZIP from the exact, clean source commit and attest its contents."""

from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tarfile
import zipfile

VERSION_RE = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z")
SHA_RE = re.compile(r"[0-9a-f]{40}\Z")


def run(args: list[str], *, cwd: Path) -> str:
    return subprocess.check_output(args, cwd=cwd, text=True).strip()


def clean_relative(name: str) -> str:
    if name.startswith("/") or "\\" in name or any(part in ("", ".", "..") for part in name.split("/")):
        raise ValueError(f"unsafe archive member path: {name!r}")
    path = PurePosixPath(name)
    if path.is_absolute() or not path.parts:
        raise ValueError(f"unsafe archive member path: {name!r}")
    return path.as_posix()


def git_archive_files(root: Path, revision: str) -> dict[str, tuple[bytes, int]]:
    raw = subprocess.check_output(["git", "archive", "--format=tar", revision], cwd=root)
    result: dict[str, tuple[bytes, int]] = {}
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        for member in archive:
            if member.isdir():
                continue
            if not member.isfile():
                raise ValueError(f"unsupported Git tree member type: {member.name}")
            name = clean_relative(member.name)
            source = archive.extractfile(member)
            if source is None:
                raise ValueError(f"unable to read Git tree member: {name}")
            result[name] = (source.read(), stat.S_IMODE(member.mode))
    if not result:
        raise ValueError("the intended source tree is empty")
    return result


def tree_manifest(files: dict[str, tuple[bytes, int]]) -> dict[str, dict[str, object]]:
    return {
        name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        for name, (data, _mode) in files.items()
    }


def zip_tree(path: Path) -> dict[str, dict[str, object]]:
    with zipfile.ZipFile(path) as archive:
        files: dict[str, bytes] = {}
        for item in archive.infolist():
            name = item.filename[:-1] if item.is_dir() else item.filename
            clean_relative(name)
            if item.is_dir():
                continue
            mode = item.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise ValueError(f"Composer ZIP contains a symlink: {item.filename}")
            name = clean_relative(item.filename)
            if name in files:
                raise ValueError(f"Composer ZIP contains a duplicate path: {name}")
            files[name] = archive.read(item)
    if not files:
        raise ValueError("Composer produced an empty ZIP")

    roots = {name.split("/", 1)[0] for name in files}
    if len(roots) == 1 and all("/" in name for name in files):
        prefix = next(iter(roots)) + "/"
        normalized = {name[len(prefix):]: data for name, data in files.items()}
    else:
        normalized = files
    if "composer.json" not in normalized:
        raise ValueError("Composer ZIP has no package-root composer.json")
    return {
        name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        for name, data in normalized.items()
    }


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: create_composer_dist.py NEW_OUTPUT_DIRECTORY")
    root = Path(__file__).resolve().parents[1]
    output = Path(sys.argv[1]).resolve()
    revision = os.environ.get("SOURCE_REF", "")
    if not SHA_RE.fullmatch(revision):
        raise SystemExit("SOURCE_REF must be the exact 40-hex source commit")
    if run(["git", "rev-parse", "HEAD"], cwd=root) != revision:
        raise SystemExit("Composer packaging checkout does not equal SOURCE_REF")
    if run(["git", "status", "--porcelain=v1", "--untracked-files=all"], cwd=root):
        raise SystemExit("Composer packaging requires a clean source checkout")

    native_source = (root / "src/NativeLib.php").read_text(encoding="utf-8")
    match = re.search(r"public const LIB_VERSION = '([^']+)';", native_source)
    if match is None or VERSION_RE.fullmatch(match.group(1)) is None:
        raise SystemExit("NativeLib::LIB_VERSION must be a three-part release version")
    version = match.group(1)
    if output.is_symlink() or output.exists():
        raise SystemExit("Composer output directory must be new")
    if output.resolve() == root or root in output.resolve().parents:
        raise SystemExit("Composer output directory must be outside the source checkout")
    output.mkdir(parents=True)
    archive_name = f"ktav-lang-ktav-{version}.zip"
    archive_path = output / archive_name
    if archive_path.exists():
        raise SystemExit("Composer ZIP path already exists")

    # Build a Composer-consumable dist ZIP directly from the exact Git
    # tree. No Composer source/path repository or checkout files enter it.
    git_files = git_archive_files(root, revision)
    git_tree = tree_manifest(git_files)
    with zipfile.ZipFile(archive_path, "x", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name, (data, mode) in sorted(git_files.items()):
            item = zipfile.ZipInfo(name)
            item.compress_type = zipfile.ZIP_DEFLATED
            item.external_attr = (stat.S_IFREG | mode) << 16
            bundle.writestr(item, data)
    if archive_path.is_symlink() or not archive_path.is_file():
        raise SystemExit("Composer dist ZIP was not created as a regular file")

    packaged_tree = zip_tree(archive_path)
    if packaged_tree != git_tree:
        missing = sorted(set(git_tree) - set(packaged_tree))
        added = sorted(set(packaged_tree) - set(git_tree))
        changed = sorted(name for name in set(git_tree) & set(packaged_tree) if git_tree[name] != packaged_tree[name])
        raise SystemExit(f"Composer ZIP differs from exact Git tree (missing={missing}, added={added}, changed={changed})")

    record = {
        "schema_version": 1,
        "package": "ktav-lang/ktav",
        "version": version,
        "source_ref": revision,
        "archive": archive_name,
        "archive_sha256": hashlib.sha256(archive_path.read_bytes()).hexdigest(),
        "tree_sha256": hashlib.sha256(json.dumps(packaged_tree, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        "entries": packaged_tree,
        "verification": "Composer-consumable ZIP built only from the exact clean git archive of SOURCE_REF; every packaged path and byte matches that tree.",
    }
    (output / f"ktav-lang-ktav-{version}.dist.json").write_text(
        json.dumps(record, sort_keys=True, indent=2) + "\n", encoding="utf-8"
    )
    if run(["git", "status", "--porcelain=v1", "--untracked-files=all"], cwd=root):
        raise SystemExit("Composer archive command modified the source checkout")
    print(json.dumps({"archive": archive_name, "source_ref": revision, "version": version, "archive_sha256": record["archive_sha256"], "entries": len(packaged_tree)}, sort_keys=True))


if __name__ == "__main__":
    main()
