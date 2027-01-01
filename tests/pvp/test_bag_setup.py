"""Inputs to the two offline referees, including the EXE replay contract."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from pvp import catalog, equipment, native, text_session
from pvp.state import Unit


def saved_game(game):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / 'replay.json'
        game.save(path)
        return json.loads(path.read_text(encoding='utf-8'))


class TeamLens(unittest.TestCase):
    def test_eye_none_preserves_old_setup_shape(self):
        current = [{'suit': 387, 'title': 494}, {'suit': 0, 'title': 0}]
        self.assertEqual(equipment.normalize([dict(current[0], eye=0), {}]), current)
        setup, payload = native.prepare(dict(equipment=current))
        self.assertEqual(setup['equipment'], current)
        self.assertEqual(payload['equipment'], current)

    def test_eye_uses_team_not_inventory_and_no_duplicate_stats(self):
        raw = dict(left=[3788, 3711], right=[3788], equipment=[dict(eye=1301041, title=494), {}])
        source = deepcopy(raw)
        setup, payload = native.prepare(raw)
        self.assertEqual(setup['equipment'][0], dict(eye=1301041, suit=0, title=494))
        self.assertEqual(payload['equipment'][0], dict(suit=0, title=494))
        self.assertEqual(native.prepare(setup), (setup, payload))
        self.assertEqual(raw, source)
        for side, uids in enumerate((raw['left'], raw['right'])):
            for i, uid in enumerate(uids):
                stats = catalog.stats(uid)
                stats['spe'] += 0 if side else 20
                self.assertEqual(payload['teams'][side][i]['stats'], [stats[k] for k in equipment.STATS])
                unit = Unit(uid, side, i, equipment=setup['equipment'][side])
                self.assertEqual(unit.base, equipment.panel(stats, 0, 0 if side else 494))

    def test_no_unsupported_or_occupied_lenses(self):
        for bad in [dict(eye=True), dict(eye='1301041'), dict(eye=-1), dict(eye=1300871),
                    dict(eye=1301041, suit=387), dict(unknown=0)]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                native.prepare(dict(equipment=[bad, {}]))

    def test_eye_is_included_before_special_base_conversion(self):
        g = equipment.normalize([dict(eye=1301041), {}])[0]
        body = Unit(4661, 0, 0, equipment=g, experimental=True)
        expected = (sum(catalog.stats(4661, experimental=True).values()) + 20) // 2
        self.assertEqual(set(body.base.values()), {expected})

    def test_fixed_gear_and_derived_panel_survive_each_replay(self):
        cfg = dict(left=[3788], right=[3711], seed=19,
                   equipment=[dict(eye=1301040, suit=447, title=236), {}])
        for engine in (['python', 'cpp'] if native.resolve_binary() else ['python']):
            with self.subTest(engine=engine):
                game = text_session.new_match(cfg, engine=engine)
                if hasattr(game, 'close'):
                    self.addCleanup(game.close)
                first = game.battle.front(0)
                self.assertEqual(first.maxhp, catalog.stats(3788)['hp'] + 40 + 60 + 100)
                game.play(*(game.battle.actions(s)[0] for s in (0, 1)))
                saved = saved_game(game)
                self.assertEqual(saved['setup']['equipment'][0]['eye'], 1301040)
                restored = text_session.replay(saved)
                if hasattr(restored, 'close'):
                    self.addCleanup(restored.close)
                self.assertEqual(saved_game(restored), saved)
