#!/usr/bin/env python3
"""Install the verified Composer ZIP into isolated consumer projects."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def run(command: list[str], *, cwd: Path, env: dict[str, str]) -> None:
    subprocess.run(command, cwd=cwd, env=env, check=True)


def installed_tree(package_root: Path) -> dict[str, dict[str, object]]:
    result: dict[str, dict[str, object]] = {}
    for path in package_root.rglob("*"):
        if path.is_symlink():
            raise ValueError(f"Composer installed a symlink: {path.name}")
        if not path.is_file():
            continue
        name = path.relative_to(package_root).as_posix()
        raw = path.read_bytes()
        result[name] = {"sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw)}
    return result


def package_metadata(archive: Path, name: str) -> dict[str, object]:
    with zipfile.ZipFile(archive) as bundle:
        candidates = [item for item in bundle.namelist() if item.endswith("composer.json") and not item.endswith("/")]
        roots = [item for item in candidates if item == "composer.json" or item.count("/") == 1]
        if len(roots) != 1:
            raise ValueError("Composer ZIP must contain one root composer.json")
        metadata = json.loads(bundle.read(roots[0]))
    if not isinstance(metadata, dict) or metadata.get("name") != name:
        raise ValueError("Composer ZIP package metadata has the wrong name")
    if not isinstance(metadata.get("autoload"), dict) or not isinstance(metadata.get("require"), dict):
        raise ValueError("Composer ZIP package autoload/runtime metadata is incomplete")
    return metadata


def install_project(project: Path, archive_url: str, package: dict[str, object], name: str, version: str, composer: str, env: dict[str, str]) -> Path:
    project.mkdir(parents=True)
    package = dict(package)
    package["version"] = version
    package["dist"] = {"url": archive_url, "type": "zip"}
    manifest = {
        "name": "ktav-lang/dist-consumer-check",
        "repositories": [
            {"type": "package", "package": package},
            {"packagist.org": False},
        ],
        "require": {name: version},
        "minimum-stability": "stable",
        "config": {"allow-plugins": False, "platform-check": True},
    }
    (project / "composer.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    # --prefer-dist is explicit: the package type is a dist ZIP and any
    # silent source install would defeat the purpose of this check.
    run([composer, "install", "--prefer-dist", "--no-interaction", "--no-progress", "--no-plugins", "--no-scripts"], cwd=project, env=env)
    package_root = project / "vendor" / "ktav-lang" / "ktav"
    package_components = [project / "vendor", project / "vendor" / "ktav-lang", package_root]
    if any(path.is_symlink() for path in package_components) or not package_root.is_dir():
        raise ValueError("Composer dist package path must be copied, not symlinked")
    resolved_project = project.resolve()
    resolved_package = package_root.resolve()
    if resolved_project not in resolved_package.parents:
        raise ValueError("Composer dist package escaped the isolated consumer project")
    installed = project / "vendor" / "composer" / "installed.json"
    if not installed.is_file():
        raise ValueError("Composer did not record the installed dist package")
    metadata = json.loads(installed.read_text(encoding="utf-8"))
    packages = metadata.get("packages", metadata)
    matching = [item for item in packages if item.get("name") == name]
    if len(matching) != 1 or matching[0].get("version") not in (version, "v" + version):
        raise ValueError("Composer installed metadata does not identify the expected dist version")
    installed_package = matching[0]
    # Composer's own installed metadata must attest that the package came
    # from the dist ZIP: installation-source dist, dist type zip, the
    # exact dist URL used, and no source reference of any kind (a
    # source/path fallback would appear here).
    if installed_package.get("installation-source") != "dist":
        raise ValueError("Composer installed metadata does not record installation-source dist")
    dist_info = installed_package.get("dist")
    if not isinstance(dist_info, dict) or dist_info.get("type") != "zip" or dist_info.get("url") != archive_url:
        raise ValueError("Composer installed metadata does not record the exact dist ZIP URL")
    if dist_info.get("reference") or installed_package.get("source"):
        raise ValueError("Composer fell back to a source install for the dist package")
    return package_root


def main() -> None:
    if len(sys.argv) != 4:
        raise SystemExit("usage: check_composer_dist_consumer.py DIST_DIRECTORY NATIVE_LIBRARY NATIVE_MANIFEST")
    dist_input = Path(sys.argv[1])
    native_input = Path(sys.argv[2])
    native_manifest_input = Path(sys.argv[3])
    if dist_input.is_symlink() or native_input.is_symlink() or native_manifest_input.is_symlink():
        raise ValueError("Composer/native artifact inputs must not be symlinks")
    dist = dist_input.resolve()
    native_library = native_input.resolve()
    native_manifest_path = native_manifest_input.resolve()
    records = list(dist.glob("ktav-lang-ktav-*.dist.json"))
    if len(records) != 1:
        raise ValueError("Composer distribution must contain exactly one attestation")
    record_path = records[0]
    record = json.loads(record_path.read_text(encoding="utf-8"))
    version = record.get("version")
    expected_source = os.environ.get("SOURCE_REF", "")
    if not re.fullmatch(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", version or ""):
        raise ValueError("Composer dist attestation must identify a stable version")
    if not re.fullmatch(r"[0-9a-f]{40}", expected_source) or record.get("source_ref") != expected_source:
        raise ValueError("Composer ZIP is not bound to the selected exact source commit")
    name = record.get("package")
    archive_name = record.get("archive")
    if name != "ktav-lang/ktav" or archive_name != f"ktav-lang-ktav-{version}.zip":
        raise ValueError("Composer dist attestation has an unexpected package or archive name")
    archive = dist / archive_name
    if archive.is_symlink() or not archive.is_file():
        raise ValueError("Composer ZIP must be a regular file inside its artifact directory")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != record["archive_sha256"]:
        raise ValueError("Composer ZIP digest differs from its attestation")
    if any(path.is_symlink() for path in dist.rglob("*")):
        raise ValueError("Composer distribution directory must not contain symlinks")
    if not native_library.is_file() or native_library.is_symlink():
        raise ValueError("prepared native library must be a regular file")
    native_manifest = json.loads(native_manifest_path.read_text(encoding="utf-8"))
    native_digest = hashlib.sha256(native_library.read_bytes()).hexdigest()
    if native_manifest.get("binary_sha256") != native_digest or native_manifest.get("source_ref") != record["source_ref"] or native_manifest.get("target") != "x86_64-unknown-linux-gnu":
        raise ValueError("prepared native library is not bound to the Composer source commit")

    composer = shutil.which("composer")
    php = shutil.which("php")
    if composer is None or php is None:
        raise SystemExit("Composer and PHP are required in CI")
    if dist_input.is_symlink() or dist == ROOT or ROOT in dist.parents:
        raise ValueError("dist artifact must be a non-symlink directory outside the source checkout")
    if not dist.is_dir():
        raise ValueError("dist artifact directory is missing")
    temp_base = Path(os.environ.get("RUNNER_TEMP", tempfile.gettempdir()))
    temp_root = Path(tempfile.mkdtemp(prefix="ktav-composer-dist-consumers-", dir=temp_base))
    env = {**os.environ, "COMPOSER_DISABLE_XDEBUG_WARN": "1"}
    package_expected = record["entries"]
    package = package_metadata(archive, name)
    if package.get("require") != {"php": "^7.4 || ^8.0", "ext-json": "*"}:
        raise ValueError("Composer ZIP runtime requirements differ from package manifest")
    if "ext-ffi" in package["require"] or not isinstance(package.get("suggest"), dict) or "ext-ffi" not in package["suggest"]:
        raise ValueError("Composer ZIP must keep FFI optional")

    # No HTTP server: Composer reads file:// dist URLs directly, so the
    # isolated consumers install straight from the verified ZIP on disk
    # (same bytes, same digest already checked against the attestation).
    archive_url = archive.as_uri()
    try:
        pure_project = temp_root / "pure"
        pure_root = install_project(pure_project, archive_url, package, name, version, composer, env)
        if package.get("name") != "ktav-lang/ktav" or installed_tree(pure_root) != package_expected:
            raise ValueError("pure dist consumer package identity or tree differs")
        absent_library = temp_root / "must-not-exist-native-library"
        if absent_library.exists():
            raise ValueError("pure-mode native-library guard unexpectedly exists")
        pure_env = {**env, "CONSUMER": str(pure_project), "KTAV_LIB_PATH": str(absent_library)}
        pure_check = pure_project / "composer_dist_pure_check.php"
        shutil.copyfile(ROOT / "scripts/composer_dist_pure_check.php", pure_check)
        run([php, "-n", str(pure_check)], cwd=pure_project, env=pure_env)

        native_project = temp_root / "native"
        native_root = install_project(native_project, archive_url, package, name, version, composer, env)
        if native_root.name != "ktav" or installed_tree(native_root) != package_expected:
            raise ValueError("native dist consumer package identity or tree differs")
        native_php = native_project / "consumer-smoke.php"
        native_php.write_text(
            "<?php\n"
            "declare(strict_types=1);\n"
            "$project = realpath(__DIR__);\n"
            "$package = realpath(__DIR__ . '/vendor/ktav-lang/ktav');\n"
            "if ($project === false || $package === false || is_link(__DIR__ . '/vendor') || is_link(__DIR__ . '/vendor/ktav-lang') || is_link(__DIR__ . '/vendor/ktav-lang/ktav') || strpos($package, $project . DIRECTORY_SEPARATOR) !== 0) { throw new RuntimeException('dist package path escaped or linked outside the isolated project'); }\n"
            "require __DIR__ . '/vendor/autoload.php';\n"
            "$pureFile = realpath((new ReflectionClass(\\Ktav\\PureBackend::class))->getFileName());\n"
            "$nativeFile = realpath((new ReflectionClass(\\Ktav\\Ktav::class))->getFileName());\n"
            "if ($pureFile === false || $nativeFile === false || strpos($pureFile, $package . DIRECTORY_SEPARATOR) !== 0 || strpos($nativeFile, $package . DIRECTORY_SEPARATOR) !== 0) { throw new RuntimeException('autoload resolved outside installed Composer dist'); }\n"
            "if (!extension_loaded('ffi') || !extension_loaded('json')) { throw new RuntimeException('native dist consumer requires FFI and JSON'); }\n"
            "$actual = \\Ktav\\Ktav::loads(\"dist: native\\n\");\n"
            "if ($actual !== ['dist' => 'native'] || \\Ktav\\Ktav::nativeVersion() === '') { throw new RuntimeException('prepared native library smoke test failed'); }\n"
            "echo \"Composer dist native consumer passed\\n\";\n",
            encoding="utf-8",
        )
        native_env = {**env, "KTAV_LIB_PATH": str(native_library)}
        run([php, "-d", "ffi.enable=1", str(native_php)], cwd=native_project, env=native_env)
        print(json.dumps({"source_ref": record["source_ref"], "version": version, "archive_sha256": record["archive_sha256"], "installed_tree_equal": True, "pure_without_ffi": True, "native_prepared_library": native_digest, "isolated_projects": 2}, sort_keys=True))
    finally:
        shutil.rmtree(temp_root, ignore_errors=True)


if __name__ == "__main__":
    main()
