"""Behavioral tests for the Composer ZIP producer's end-to-end main() path.

No Git repository is ever created or written here (no git init/config/
add/commit — the operator bans Git writes in CI). Instead, the tests
mock ONLY the read-only `git rev-parse HEAD`, `git status` and
`git archive` subprocess.check_output responses, patch the SOURCE_REF
environment and sys.argv, and invoke the ACTUAL
scripts/create_composer_dist.py main() to a fresh temporary output
directory. Assertions then run against the real emitted ZIP and the
real emitted sidecar manifest (digest and source_ref) — the test never
self-constructs the ZIP or the attestation it asserts on.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest
import unittest.mock
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import create_composer_dist  # noqa: E402

COMMIT_FILES = {
    "composer.json": (b'{"name": "ktav-lang/ktav"}\n', 0o644),
    "src/NativeLib.php": (b"<?php declare(strict_types=1); // native\n", 0o644),
    "src/Pure/Nested.php": (b"<?php declare(strict_types=1); // pure nested\n", 0o755),
}

REVISION = "b" * 40
OTHER_REVISION = "c" * 40
VERSION = "0.9.0"


def synthetic_tar(revision: str) -> bytes:
    """A synthetic tar tree standing in for a real `git archive` response."""
    if revision != REVISION:
        # Mimic git failing on an unknown revision (read-only refusal).
        raise subprocess.CalledProcessError(128, ["git", "archive", "--format=tar", revision])
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:") as archive:
        for name in ("src", "src/Pure"):
            info = tarfile.TarInfo(name + "/")
            info.type = tarfile.DIRTYPE
            info.mode = 0o755
            archive.addfile(info)
        for name, (data, mode) in COMMIT_FILES.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = mode
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def fake_check_output(args, **_kwargs):
    """Read-only git subprocess stand-in: rev-parse HEAD, status, archive.

    Any other command (in particular any git WRITE command) fails the
    test immediately.
    """
    if args[:3] == ["git", "rev-parse", "HEAD"]:
        return REVISION + "\n"
    if args[:2] == ["git", "status"]:
        return ""
    if args[:2] == ["git", "archive"]:
        return synthetic_tar(args[-1])
    raise AssertionError(f"forbidden subprocess call: {args}")


class ComposerDistMainTest(unittest.TestCase):
    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self._temporary.cleanup)
        self.output = Path(self._temporary.name) / "composer-dist"

    def _run_main(self, source_ref: str = REVISION, status_output: str = "") -> str:
        """Invoke the ACTUAL main() with mocked read-only git subprocesses.

        Returns the script's stdout (its emitted JSON summary line).
        """
        def check_output(args, **kwargs):
            if args[:2] == ["git", "status"]:
                return status_output
            return fake_check_output(args, **kwargs)

        stdout = io.StringIO()
        with unittest.mock.patch("subprocess.check_output", side_effect=check_output), \
             unittest.mock.patch.dict(os.environ, {"SOURCE_REF": source_ref}), \
             unittest.mock.patch.object(sys, "argv", ["create_composer_dist.py", str(self.output)]), \
             unittest.mock.patch("sys.stdout", stdout):
            create_composer_dist.main()
        return stdout.getvalue()

    def _archive_path(self) -> Path:
        return self.output / f"ktav-lang-ktav-{VERSION}.zip"

    def test_main_emits_zip_and_sidecar_manifest_from_the_exact_archive_tree(self):
        summary = json.loads(self._run_main())
        archive_path = self._archive_path()
        sidecar_path = self.output / f"ktav-lang-ktav-{VERSION}.dist.json"
        self.assertTrue(archive_path.is_file())
        self.assertTrue(sidecar_path.is_file())
        self.assertEqual(sorted(p.name for p in self.output.iterdir()), sorted([archive_path.name, sidecar_path.name]))

        # The REAL emitted ZIP carries exactly the mocked `git archive`
        # tree, byte-for-byte, with the archived file modes.
        with zipfile.ZipFile(archive_path) as bundle:
            names = sorted(item.filename for item in bundle.infolist() if not item.is_dir())
            self.assertEqual(names, sorted(COMMIT_FILES))
            for name, (data, mode) in COMMIT_FILES.items():
                self.assertEqual(bundle.read(name), data, name)
                entry_mode = stat.S_IMODE(next(i for i in bundle.infolist() if i.filename == name).external_attr >> 16)
                self.assertEqual(entry_mode, mode, name)

        # The REAL emitted sidecar manifest attests the pinned source_ref,
        # the real ZIP digest and the real packaged tree digest.
        record = json.loads(sidecar_path.read_text(encoding="utf-8"))
        self.assertEqual(record["source_ref"], REVISION)
        self.assertEqual(record["version"], VERSION)
        self.assertEqual(record["archive"], archive_path.name)
        self.assertEqual(record["archive_sha256"], hashlib.sha256(archive_path.read_bytes()).hexdigest())
        self.assertEqual(
            record["tree_sha256"],
            hashlib.sha256(
                json.dumps(record["entries"], sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
        )
        for name, (data, _mode) in COMMIT_FILES.items():
            self.assertEqual(record["entries"][name]["sha256"], hashlib.sha256(data).hexdigest())
            self.assertEqual(record["entries"][name]["bytes"], len(data))
        # The printed summary agrees with the emitted artifacts.
        self.assertEqual(summary["source_ref"], REVISION)
        self.assertEqual(summary["archive"], archive_path.name)
        self.assertEqual(summary["archive_sha256"], record["archive_sha256"])
        self.assertEqual(summary["entries"], len(COMMIT_FILES))

    def test_main_refuses_a_dirty_or_untracked_checkout(self):
        dirty = " M src/NativeLib.php\n?? src/Untracked.php\n"
        with self.assertRaises(SystemExit):
            self._run_main(status_output=dirty)
        self.assertFalse(self.output.exists())

    def test_main_refuses_when_head_differs_from_source_ref(self):
        def wrong_head(args, **_kwargs):
            if args[:3] == ["git", "rev-parse", "HEAD"]:
                return OTHER_REVISION + "\n"
            return fake_check_output(args, **_kwargs)

        with unittest.mock.patch("subprocess.check_output", side_effect=wrong_head), \
             unittest.mock.patch.dict(os.environ, {"SOURCE_REF": REVISION}), \
             unittest.mock.patch.object(sys, "argv", ["create_composer_dist.py", str(self.output)]):
            with self.assertRaises(SystemExit):
                create_composer_dist.main()
        self.assertFalse(self.output.exists())

    def test_main_fails_closed_on_an_unknown_revision(self):
        # An unknown revision cannot be archived: HEAD is mocked to equal
        # the requested (unknown) revision so the HEAD/SOURCE_REF match
        # passes, and only the read-only `git archive` rejects the ref —
        # main() must propagate that failure instead of packaging
        # anything.
        def unknown_head(args, **_kwargs):
            if args[:3] == ["git", "rev-parse", "HEAD"]:
                return "0" * 40 + "\n"
            return fake_check_output(args, **_kwargs)

        with unittest.mock.patch("subprocess.check_output", side_effect=unknown_head), \
             unittest.mock.patch.dict(os.environ, {"SOURCE_REF": "0" * 40}), \
             unittest.mock.patch.object(sys, "argv", ["create_composer_dist.py", str(self.output)]):
            with self.assertRaises(subprocess.CalledProcessError):
                create_composer_dist.main()
        self.assertFalse(self._archive_path().exists())
        self.assertEqual(list(self.output.iterdir()), [])

    def test_main_refuses_a_non_40_hex_source_ref(self):
        with self.assertRaises(SystemExit):
            self._run_main(source_ref="main")
        self.assertFalse(self.output.exists())

    def test_main_refuses_a_leading_zero_lib_version(self):
        # Version policy parity: a leading-zero component is refused,
        # exactly like the release tag validator refuses v01.2.3.
        original_read_text = Path.read_text

        def fake_read_text(path_self, *args, **kwargs):
            if path_self.name == "NativeLib.php":
                return "public const LIB_VERSION = '01.2.3';"
            return original_read_text(path_self, *args, **kwargs)

        with unittest.mock.patch.object(Path, "read_text", fake_read_text), \
             unittest.mock.patch("subprocess.check_output", side_effect=fake_check_output), \
             unittest.mock.patch.dict(os.environ, {"SOURCE_REF": REVISION}), \
             unittest.mock.patch.object(sys, "argv", ["create_composer_dist.py", str(self.output)]):
            with self.assertRaises(SystemExit):
                create_composer_dist.main()
        self.assertFalse(self.output.exists())

    def test_no_git_writes_ever_reach_the_subprocess_layer(self):
        # Guard assertion: main() may only issue the three read-only git
        # commands (rev-parse HEAD, status, archive); any write command
        # fails the test immediately.
        def guard(args, **kwargs):
            if args[:2] in (["git", "init"], ["git", "config"], ["git", "add"], ["git", "commit"], ["git", "push"]):
                raise AssertionError(f"forbidden git write: {args}")
            return fake_check_output(args, **kwargs)

        with unittest.mock.patch("subprocess.check_output", side_effect=guard), \
             unittest.mock.patch.dict(os.environ, {"SOURCE_REF": REVISION}), \
             unittest.mock.patch.object(sys, "argv", ["create_composer_dist.py", str(self.output)]):
            create_composer_dist.main()
        self.assertTrue(self._archive_path().is_file())


if __name__ == "__main__":
    unittest.main()
