"""Verify source ownership, pinned inputs and safe staging without a real game database."""
from pathlib import Path
import io
import sys
import tarfile
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import prepare as p


def archive(*members):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as stream:
        for name, kind in members:
            entry = tarfile.TarInfo(p.PREFIX + name)
            if kind == "link":
                entry.type = tarfile.SYMTYPE
                entry.linkname = "../bad"
                stream.addfile(entry)
            else:
                entry.size = len(kind)
                stream.addfile(entry, io.BytesIO(kind))
    out.seek(0)
    return out


class Preparation(unittest.TestCase):
    def test_repository_alone_has_every_offline_source(self):
        original = p.upstream()
        files = p.sources(p.BASE / "engine", original)
        self.assertEqual(len(original), 1285)
        self.assertEqual(len(files), 1291)
        self.assertEqual(set(files), set(original) | p.ADDITIONS)
        self.assertEqual(sum(name.endswith(".cpp") for name in files), 1106)
        self.assertTrue(all(name not in files for name in (
            p.DATABASE, "src/server/main.cpp", "include/server/output_json.h",
            "include/entities/selfplay_medicines.h", "src/selfplay/main.cpp")))
        self.assertEqual(p.sha(files["third_party/nlohmann/json.hpp"]),
                         "9bea4c8066ef4a1c206b2be5a36302f8926f7fdc6087af5d20b417d0cf103ea6")

    def test_database_is_the_only_archive_input(self):
        with archive((p.DATABASE, b"database"), ("src/fsm/battleContext.cpp", b"foreign"),
                     ("../outside.cpp", b"x"), ("tools/file.py", b"x"),
                     ("src/server/main.cpp", b"x"), ("resources/moves_lib/../../extra.cpp", b"x")) as data:
            self.assertEqual(p.unpack(data), b"database")

    def test_database_link_missing_and_duplicate(self):
        for entries in ([(p.DATABASE, "link")], [], [(p.DATABASE, b"1"), (p.DATABASE, b"2")]):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                p.unpack(archive(*entries))

    def test_reject_modified_dependency(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            file = path / "one.cpp"
            file.write_bytes(b"not the upstream file")
            original = {"one.cpp": p.sha(b"approved\n")}
            with self.assertRaisesRegex(ValueError, "database"):
                p.database(path=file)
            with self.assertRaisesRegex(ValueError, "archive"):
                p.database(archive=file)
            with self.assertRaisesRegex(ValueError, "upstream"):
                p.verify_checkout(path, original)
            file.write_bytes(b"approved\r\n")
            p.verify_checkout(path, original)
            with mock.patch.object(p, "DB_HASH", p.sha(file.read_bytes())):
                self.assertEqual(p.database(path=file), b"approved\r\n")
                packed = archive((p.DATABASE, file.read_bytes()), ("src/fsm/f.cpp", b"untrusted")).read()
                with mock.patch.object(p, "PACKAGE_HASH", p.sha(packed)):
                    bundle = path / "game.tar.gz"
                    bundle.write_bytes(packed)
                    self.assertEqual(p.database(archive=bundle), file.read_bytes())

    def test_changed_source_requires_notice_and_extra_files_fail_closed(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(p, "ADDITIONS", set()):
            path = Path(folder)
            src = path / "one.cpp"
            expected = {src.name: p.sha(b"approved")}
            with self.assertRaisesRegex(ValueError, "missing"):
                p.sources(path, expected)
            src.write_bytes(b"old source")
            with self.assertRaisesRegex(ValueError, "notice"):
                p.sources(path, expected)
            src.write_bytes(b"// Modified by AstraSeer for testing.\n")
            self.assertEqual(p.sources(path, expected), {"one.cpp": src.read_bytes()})
            (path / "extra.cpp").write_bytes(b"accidental")
            with self.assertRaisesRegex(ValueError, "unexpected"):
                p.sources(path, expected)

    def test_extraneous_code_stops_rebuild(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "src"
            files = {"src/fsm/one.cpp": b"first"}
            p.stage(dest, files)
            p.stage(dest, files)
            extra = dest / "src/fsm/two.cpp"
            extra.write_bytes(b"stale")
            with self.assertRaisesRegex(ValueError, "unexpected"):
                p.stage(dest, files)
            self.assertEqual(extra.read_bytes(), b"stale")


if __name__ == "__main__":
    unittest.main()
