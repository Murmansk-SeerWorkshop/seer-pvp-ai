"""A personal backpack must not be modified by simply opening or testing the app."""
import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


@unittest.skipUnless(importlib.util.find_spec('PySide6'), 'Desktop dependencies')
class LocalBackpack(unittest.TestCase):
    def setUp(self):
        from liveboard import bag_store
        self.bag = bag_store
        empty = tempfile.TemporaryDirectory()
        self.addCleanup(empty.cleanup)
        self.root = Path(empty.name) / '测试用户'
        self.path = self.root / 'backpack.json'

    def sample(self, *, name='攻体'):
        row = dict(uid=4950, key='a', label=name, iv=31, effort={'atk': 255, 'hp': 255}, marks=[])
        return dict(version=1, pets=[row], team=['a'], gear=dict(suit=387, title=494, eye=0))

    def test_missing_file_is_empty_and_reads_do_not_create_it(self):
        with patch.dict(os.environ, LOCALAPPDATA=str(self.root)):
            db = self.bag.Backpack()
        self.assertEqual(db.path, self.root / 'AstraSeer' / 'backpack.json')
        self.assertEqual(db.read(), dict(version=1, pets=[], team=[], gear=dict(suit=0, title=0, eye=0)))
        self.assertFalse(self.root.exists())

    def test_saved_document_roundtrips_and_preserves_previous_version(self):
        db = self.bag.Backpack(self.path)
        db.read()
        original = self.sample()
        db.save(original)
        self.assertIn('攻体', self.path.read_text(encoding='utf8'))
        self.assertEqual(self.bag.Backpack(self.path).read(), original)
        db.save(self.sample(name='备用'))
        self.assertEqual(self.bag.Backpack(self.path).read(), self.sample(name='备用'))
        self.assertEqual(self.bag.Backpack(db.backup).read(), original)
        self.assertEqual(set(self.root.iterdir()), {self.path, db.backup})

    def test_two_instances_detect_writes_after_the_editor_opened(self):
        db, other = (self.bag.Backpack(self.path) for _ in range(2))
        db.read()
        other.read()
        db.save(self.sample())
        with self.assertRaisesRegex(ValueError, '重新打开'):
            other.save(self.sample(name='过期'))
        self.assertEqual(other.read(), self.sample())
        self.assertFalse(db.backup.exists())

    def test_invalid_document_does_not_destroy_prior_save(self):
        db = self.bag.Backpack(self.path)
        db.read()
        first = self.sample()
        db.save(first)
        dup = dict(first['pets'][0], key='b')
        for changes in [dict(version=True), dict(version=2), dict(stuff=1), dict(gear=dict(eye=True)),
                        dict(team=['a']*7), dict(team=['a', 'missing']), dict(team=['a', 'a']),
                        dict(pets=[{}, {}]), dict(pets=first['pets'] * 2),
                        dict(pets=first['pets']+[dup], team=['a', 'b']),
                        dict(pets=[dict(dup, effort={'hp': 256})], team=[]),
                        dict(pets=[dict(dup, marks=[-1])], team=[]),
                        dict(pets=[dict(dup, panel={'hp': 5000})], team=[]),
                        dict(gear=dict(eye=-7, suit=0, title=0), pets=[], team=[])]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                db.save(first | changes)
        self.assertFalse(db.backup.exists())
        self.assertEqual(db.read(), first)
        db.save(dict(first, pets=first['pets']+[dup]))
        self.assertEqual(len(db.read()['pets']), 2)

    def test_bad_json_can_be_recovered_without_losing_original_bytes(self):
        db = self.bag.Backpack(self.path)
        db.read()
        db.save(self.sample())
        db.save(self.sample(name='修改'))
        broken = b'{"version":1,\xff'
        self.path.write_bytes(broken)
        with self.assertRaises(ValueError):
            db.read()
        recovered = db.recovery()
        self.assertEqual(recovered, self.sample())
        self.assertEqual(self.path.read_bytes(), broken)
        db.save(recovered)
        self.assertEqual(db.read(), self.sample())
        self.assertEqual(self.bag.Backpack(db.backup).read(), self.sample())
        self.assertIn(broken, [p.read_bytes() for p in self.root.glob('backpack.damaged-*.json')])

    def test_future_format_or_duplicate_keys_do_not_silently_reset(self):
        self.root.mkdir()
        db = self.bag.Backpack(self.path)
        for raw in ['{"version":17}', 'null', '{"team":[],"team":[]}']:
            self.path.write_text(raw, encoding='utf8')
            with self.assertRaises(ValueError):
                db.read()
            self.assertIsNone(db.recovery())
            self.assertEqual(self.path.read_text(encoding='utf8'), raw)

    def test_writer_failure_leaves_valid_file(self):
        db = self.bag.Backpack(self.path)
        db.read()
        db.save(self.sample())
        with patch.object(self.bag, '_atomic_write', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                db.save(self.sample(name='未写入'))
        self.assertEqual(json.loads(self.path.read_bytes()), self.sample())
