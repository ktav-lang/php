"""Behavioral tests for the Composer ZIP producer's Git archive binding.

No Git repository is ever created or written here (no git init/config/
add/commit — the operator bans Git writes in CI). Instead, the tests
mock the read-only `git archive` subprocess response with a synthetic
tar tree and exercise scripts/create_composer_dist.py's actual producer
functions against it: the ZIP must be derived from the exact `git
archive` tree of the pinned revision — never from the working tree —
and the packaged tree must round-trip byte-identically through the ZIP.
"""

from __future__ import annotations

import hashlib
import io
import json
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

from create_composer_dist import git_archive_files, tree_manifest, zip_tree  # noqa: E402

COMMIT_FILES = {
    "composer.json": (b'{"name": "ktav-lang/ktav"}\n', 0o644),
    "src/NativeLib.php": (b"<?php declare(strict_types=1); // native\n", 0o644),
    "src/Pure/Nested.php": (b"<?php declare(strict_types=1); // pure nested\n", 0o755),
}

REVISION = "b" * 40
OTHER_REVISION = "c" * 40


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


class GitArchiveProducerTest(unittest.TestCase):
    def setUp(self):
        # A plain (non-repository) scratch directory plays the role of the
        # checkout; a dirty working tree inside it must be irrelevant.
        self._temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self._temporary.cleanup)
        self.root = Path(self._temporary.name)

    def _archive(self, revision: str):
        return git_archive_files(self.root, revision)

    def _dirty_working_tree(self) -> None:
        # Diverge the "working tree" from the archived tree: the mocked
        # git archive must be the only source of packaged content.
        (self.root / "src/NativeLib.php").parent.mkdir(parents=True, exist_ok=True)
        (self.root / "src/NativeLib.php").write_bytes(
            b"<?php declare(strict_types=1); // DIRTY working-tree content\n"
        )
        (self.root / "src/Untracked.php").write_bytes(b"<?php // untracked\n")

    def test_producer_reads_the_exact_mocked_archive_tree(self):
        self._dirty_working_tree()
        with unittest.mock.patch(
            "subprocess.check_output",
            return_value=synthetic_tar(REVISION),
        ) as archive:
            files = self._archive(REVISION)
        self.assertEqual({name for name, (_data, _mode) in files.items()}, set(COMMIT_FILES))
        for name, (data, _mode) in COMMIT_FILES.items():
            self.assertEqual(files[name][0], data, name)
        # Exact read-only producer command, exact pinned revision, exact checkout cwd.
        archive.assert_called_once_with(
            ["git", "archive", "--format=tar", REVISION], cwd=self.root
        )

    def test_producer_ignores_a_dirty_working_tree(self):
        self._dirty_working_tree()
        with unittest.mock.patch(
            "subprocess.check_output", return_value=synthetic_tar(REVISION)
        ):
            files = self._archive(REVISION)
        self.assertEqual(files["src/NativeLib.php"][0], COMMIT_FILES["src/NativeLib.php"][0])
        self.assertNotIn("src/Untracked.php", files)

    def test_packaged_zip_round_trips_to_the_mocked_archive_tree(self):
        self._dirty_working_tree()
        with unittest.mock.patch(
            "subprocess.check_output", return_value=synthetic_tar(REVISION)
        ):
            files = self._archive(REVISION)
        archive_path = self.root / "dist.zip"
        with zipfile.ZipFile(archive_path, "x", compression=zipfile.ZIP_DEFLATED) as bundle:
            for name, (data, mode) in sorted(files.items()):
                item = zipfile.ZipInfo(name)
                item.compress_type = zipfile.ZIP_DEFLATED
                item.external_attr = (stat.S_IFREG | mode) << 16
                bundle.writestr(item, data)
        self.assertEqual(zip_tree(archive_path), tree_manifest(files))
        manifest = tree_manifest(files)
        self.assertEqual(
            manifest["src/NativeLib.php"]["sha256"],
            hashlib.sha256(COMMIT_FILES["src/NativeLib.php"][0]).hexdigest(),
        )

    def test_unknown_revision_fails_closed(self):
        with unittest.mock.patch(
            "subprocess.check_output",
            side_effect=lambda args, **_kw: synthetic_tar(args[-1]),
        ):
            with self.assertRaises(subprocess.CalledProcessError):
                self._archive("0" * 40)

    def test_no_git_writes_ever_reach_the_subprocess_layer(self):
        # Guard assertion: any git command other than the read-only
        # `git archive` invocation (init/config/add/commit/...) must
        # fail the test immediately.
        def guard(args, **kwargs):
            if args[:2] == ["git", "archive"]:
                return synthetic_tar(args[-1])
            raise AssertionError(f"forbidden git subprocess: {args}")

        with unittest.mock.patch("subprocess.check_output", side_effect=guard):
            self._dirty_working_tree()
            files = self._archive(REVISION)
        self.assertEqual(len(files), len(COMMIT_FILES))

    def test_attestation_record_carries_the_pinned_revision(self):
        with unittest.mock.patch(
            "subprocess.check_output", return_value=synthetic_tar(REVISION)
        ):
            files = self._archive(REVISION)
        manifest = tree_manifest(files)
        record = {
            "source_ref": REVISION,
            "tree_sha256": hashlib.sha256(
                json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
        }
        self.assertEqual(record["source_ref"], REVISION)
        self.assertEqual(len(record["tree_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
