import fcntl
import io
import os
from pathlib import Path
import signal
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import release as r


def fixture(legacy=False, version="new"):
    files = {n: (n + version).encode() for n in r.ROOT_FILES}
    files["assets/test.js"] = version.encode()
    for lang in ("ru", "en"):
        url = f"https://maxzolotoy.com/{lang}/index.md"
        files[f"{lang}/index.html"] = (
            f'<html lang="{lang}"><main id="main-{lang}">'
            f'<script src="/assets/test.js"></script>'
            f'<link rel="alternate" type="text/markdown" href="{url}"></main>'
        ).encode()
        files[f"{lang}/index.md"] = ("# " + version).encode()
    files["llms.txt"] = b"https://maxzolotoy.com/ru/index.md\nhttps://maxzolotoy.com/en/index.md\n"
    if legacy:
        for name in ("llms.txt", "ru/index.md", "en/index.md"):
            del files[name]
    return files


def write_tree(root, files):
    root.mkdir()
    for name, data in files.items():
        p = root / name
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(data)


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.base = self.root / "host"
        self.base.mkdir()
        self.releases = self.base / "releases"
        self.releases.mkdir()
        self.lock = self.releases / r.LOCK
        self.lock.touch(mode=0o600)
        self.previous = self.releases / ("a" * 40)
        write_tree(self.previous, fixture(legacy=True, version="old"))
        (self.base / "current").symlink_to(self.previous)
        self.meta = r.provenance("b" * 40, "123", "1")
        self.dist = self.root / "dist"
        self.files = fixture()
        write_tree(self.dist, self.files)
        self.archive = self.root / "release.tar.gz"
        r.package(self.dist, self.archive, self.meta)
        self.raw = self.archive.read_bytes()
        self.sha = r.digest(self.raw)
        self.target = self.releases / self.meta["commit"]
        self.calls = []

    def fake_smoke(self, target, files, legacy):
        self.assertEqual(r.active(self.base, self.releases), target)
        self.assertEqual(r.tree_files(target, os.getuid()), files)
        self.calls.append((target.name, legacy))
        with self.lock.open("rb") as fd:
            with self.assertRaises(BlockingIOError):
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def apply(self, smoke=None, raw=None, sha=None):
        r.apply_release(self.base, self.raw if raw is None else raw,
                        self.sha if sha is None else sha, self.meta,
                        smoke_fn=smoke or self.fake_smoke, lock_timeout=0.15)

    def assert_old(self):
        self.assertEqual((self.base / "current").resolve(), self.previous)
        self.assertFalse(os.path.lexists(self.base / r.PENDING))

    def test_success_and_repeat(self):
        inode = self.lock.stat().st_ino
        self.apply()
        self.assertEqual((self.base / "current").resolve(), self.target)
        self.assertEqual(r.tree_files(self.target, os.getuid()), self.files)
        self.assertFalse(os.path.lexists(self.base / r.PENDING))
        self.assertEqual(self.calls, [(self.previous.name, True), (self.target.name, False)])
        before = self.target.stat().st_ino
        self.apply()
        self.assertEqual(self.target.stat().st_ino, before)
        self.assertEqual(self.lock.stat().st_ino, inode)

    def test_corrupt_digest_and_provenance(self):
        with self.assertRaisesRegex(RuntimeError, "SHA-256 mismatch"):
            self.apply(sha="0" * 64)
        with self.assertRaisesRegex(RuntimeError, "provenance"):
            r.decode_archive(self.raw, self.sha, r.provenance("c" * 40, "123", "1"))
        self.assert_old()

    def bad_tar(self, names, member_type=tarfile.REGTYPE):
        b = io.BytesIO()
        with tarfile.open(fileobj=b, mode="w:gz") as t:
            for name in names:
                m = tarfile.TarInfo(name)
                m.mode = 0o644
                m.type = member_type
                m.size = 0
                t.addfile(m, io.BytesIO())
        return b.getvalue()

    def test_invalid_archive(self):
        for raw in (b"not gzip", self.bad_tar(["site/../escape"]),
                    self.bad_tar(["site/test", "site/test"]),
                    self.bad_tar(["site/link"], tarfile.SYMTYPE),
                    self.bad_tar(["site/link"], tarfile.LNKTYPE)):
            with self.subTest(raw=raw[:12]):
                with self.assertRaises(Exception):
                    self.apply(raw=raw, sha=r.digest(raw))
                self.assert_old()
                self.assertFalse(self.target.exists())

    def test_size_limits(self):
        with patch.object(r, "MAX_ARCHIVE", 4):
            with self.assertRaisesRegex(RuntimeError, "size"):
                self.apply()
        with patch.object(r, "MAX_TOTAL", 4):
            with self.assertRaisesRegex(RuntimeError, "exceed"):
                self.apply()
        self.assert_old()

    def test_existing_different_release(self):
        write_tree(self.target, fixture(version="different"))
        with self.assertRaisesRegex(RuntimeError, "refusing overwrite"):
            self.apply()
        self.assert_old()
        self.assertEqual((self.target / "assets/test.js").read_bytes(), b"different")

    def test_symlink_and_unsafe_permissions(self):
        self.target.symlink_to(self.previous)
        with self.assertRaises(RuntimeError):
            self.apply()
        self.target.unlink()
        self.lock.chmod(0o666)
        with self.assertRaisesRegex(RuntimeError, "permissions"):
            self.apply()
        self.assert_old()

    def test_missing_asset(self):
        (self.dist / "assets/test.js").unlink()
        with self.assertRaisesRegex(RuntimeError, "Missing referenced"):
            r.package(self.dist, self.archive, self.meta)
        self.assert_old()

    def test_smoke_failure_restores_legacy(self):
        def smoke(target, files, legacy):
            self.fake_smoke(target, files, legacy)
            if target == self.target:
                raise RuntimeError("candidate failed")
        with self.assertRaisesRegex(RuntimeError, "candidate failed"):
            self.apply(smoke)
        self.assert_old()
        self.assertEqual(self.calls[-1], (self.previous.name, True))
        self.assertTrue(self.target.is_dir())

    def test_rollback_failure_keeps_marker(self):
        def smoke(target, files, legacy):
            self.calls.append(target.name)
            if len(self.calls) > 1:
                raise RuntimeError("smoke failed")
        with self.assertRaisesRegex(RuntimeError, "ROLLBACK FAILED"):
            self.apply(smoke)
        self.assertEqual((self.base / r.PENDING).resolve(), self.previous)
        with self.assertRaisesRegex(RuntimeError, "Unresolved"):
            self.apply()

    def test_no_previous(self):
        (self.base / "current").unlink()
        with self.assertRaisesRegex(RuntimeError, "No safe previous"):
            self.apply()
        self.assertFalse(self.target.exists())

    def test_signal_rolls_back(self):
        def smoke(target, files, legacy):
            self.fake_smoke(target, files, legacy)
            if target == self.target:
                os.kill(os.getpid(), signal.SIGTERM)
        with self.assertRaises(InterruptedError):
            self.apply(smoke)
        self.assert_old()

    def test_competing_prune_or_deploy(self):
        with self.lock.open("rb") as fd:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with self.assertRaisesRegex(RuntimeError, "lock timeout"):
                self.apply()
        self.assert_old()
        self.assertFalse(self.target.exists())

    def test_stale_tip(self):
        r.assert_tip(self.meta["commit"], self.meta["commit"] + "\trefs/heads/main\n")
        with self.assertRaisesRegex(RuntimeError, "Stale deployment"):
            r.assert_tip(self.meta["commit"], "c" * 40 + "\trefs/heads/main\n")


if __name__ == "__main__":
    unittest.main()
