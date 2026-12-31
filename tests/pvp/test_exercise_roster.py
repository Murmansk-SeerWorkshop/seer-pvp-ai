"""Check trial enumeration and replay diagnostics with a few offline battles."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from pvp.catalog import data
from pvp.engine import Battle
from pvp.session import Match, TRIAL_FORMAT
from tools import exercise_roster as ex


class RosterExercise(TestCase):
    def test_carry_only_weapons_are_not_counted_as_casts(self):
        for sid in (28764, 37429):
            row = ex.probe(4657, 1859, sid, 10008, seed=991)
            self.assertIsNone(row['failure'])
            self.assertTrue(row['replay_ok'] and row['carry_only'])
            self.assertFalse(row['legal'] or row['executed'])

    def test_exercise_never_credits_automatic_fifth_as_ordinary(self):
        row = ex.probe(4911, 2097, 38417, 10008)
        self.assertIsNone(row['failure'])
        self.assertTrue(row['executed'] and row['replay_ok'])
        self.assertEqual(row['steps'], 2)

    def test_resonator_needs_fifth_before_verifying_ordinary_moves(self):
        for foe in ex.COMMANDS:
            old = ex.probe(4816, 2008, 29148, foe, rules_version=10)
            self.assertTrue(old['invalid'])
            row = ex.probe(4816, 2008, 29148, foe, rules_version=11)
            self.assertIsNone(row['failure'])
            self.assertEqual((row['steps'], row['successful'], row['replay_ok']), (2, True, True))

    def test_all_souls_and_defaults_cover_the_same_pet_move_pairs(self):
        trial = data(experimental=True)
        all_cases = ex.combinations()
        defaults = ex.combinations(default_only=True)
        self.assertEqual((len(all_cases), len(defaults)), (6078, 4758))
        self.assertEqual(set(all_cases), {(uid, s, m['id']) for uid, p in trial.items()
                                         for s in ([m['id'] for m in p['souls']] or [None]) for m in p['skills']})
        self.assertEqual(set(defaults), {(uid, p['souls'][-1]['id'] if p['souls'] else None, m['id'])
                                        for uid, p in trial.items() for m in p['skills']})
        self.assertIn((4861, 2046, 38237), all_cases)
        self.assertNotIn((4861, 2046, 38236), all_cases)  # Conflicting source titles.
        self.assertEqual(ex.probe(4861, 2046, 38236, 10390)['failure']['stage'], 'setup')
        self.assertEqual((len(data()), len(trial)), (24, 242))
        self.assertNotIn(2724, data())

    def test_unlock_uses_two_real_setup_steps_in_a_trial_replay(self):
        self.assertEqual(ex.COMMANDS, (10390, 10008))
        for foe in ex.COMMANDS:
            with self.subTest(foe=foe), patch.object(Match, 'replay', wraps=Match.replay) as replay:
                row = ex.probe(4500, 1724, 28328, foe)
                self.assertIsNone(row['failure'])
                for key in ('entered', 'legal', 'executed', 'replay_ok'):
                    self.assertIs(row[key], True, key)
                self.assertEqual(row['steps'], 3)
                saved = replay.call_args.args[0]
                self.assertEqual(saved['format'], TRIAL_FORMAT)
                self.assertIs(saved['experimental'], True)
                self.assertIs(saved['setup']['experimental'], True)
                self.assertEqual([s['commands'] for s in saved['steps']],
                                 [[28325, foe], [28326, foe], [28328, foe]])

    def test_chaofeng_locks_before_the_last_replacement_and_executes_once(self):
        for version in (12, 13):
            for foe in ex.COMMANDS:
                with self.subTest(version=version, foe=foe), patch.object(Match, 'replay', wraps=Match.replay) as replay:
                    result = ex.probe(4871, 2058, 38272, foe, rules_version=version)
                    self.assertIsNone(result['failure'])
                    self.assertTrue(result['executed'] and result['replay_ok'])
                    saved = replay.call_args.args[0]
                    expected = [[38272, 'switch:1'], ['wait', foe]] if version == 13 else [[38272, foe]]
                    self.assertEqual([step['commands'] for step in saved['steps'][3:]], expected)

    def test_zero_pp_fifth_depends_on_selected_soul(self):
        old = ex.probe(3711, 987, 38319, 10390)
        self.assertIsNone(old['failure'])
        self.assertIs(old['replay_ok'], True)
        self.assertIs(old['legal'], False)
        self.assertIs(old['executed'], False)
        self.assertEqual(old['steps'], 0)
        self.assertIs(ex.probe(3711, 2072, 38319, 10390)['executed'], True)

    def test_opening_drain_is_not_a_failed_cast_or_silently_substituted_command(self):
        row = ex.probe(4275, 1499, 10004, 10008, seed=810, rules_version=5)
        self.assertIsNone(row['failure'])
        self.assertTrue(row['legal'] and row['replay_ok'])
        self.assertIn('对手指定招式', row['unavailable'])
        self.assertTrue(row['opponent_drained'])
        self.assertEqual((row['steps'], row['executed']), (0, False))
        other = ex.probe(4275, 1499, 10004, 10390, seed=810, rules_version=5)
        self.assertTrue(other['executed'] and other['replay_ok'])
        summary = ex._totals([row, other])
        self.assertEqual((summary['unavailable'], summary['opponent_drained'], summary['executed']), (1, 1, 1))

    def test_wheel_can_only_drain_after_selection_under_355(self):
        from pvp.session import Match
        setup, _ = ex._setup(4275, 1499, 10004, 10008, 6, 810)
        match = Match(**setup)
        self.assertIn(10008, match.battle.actions(1))
        match.play(10004, 10008)
        spent = match.battle.ledger.report(match.battle)['pp']
        self.assertEqual([(e['move'], e['phase'], e['after']) for e in spent if e['target']['side'] == 1],
                         [(10008, '回合开始', 0)])
        self.assertTrue(any('技能次数已被清空' in event for event in match.steps[0]['events']))
        row = ex.probe(4275, 1499, 10004, 10008, seed=810)
        self.assertTrue(row['executed'] and row['legal'] and row['replay_ok'])

    def test_blind_switch_cancelled_by_entrant(self):
        # Case 17. A queued 禁换 takes effect by the time 教皇 enters.
        teams = [[dict(uid=uid, soul=soul) for uid, soul in side] for side in (
            [(4503, 1717), (4186, 2028), (4553, 1763), (3291, 622), (4898, 2084), (3740, 1932)],
            [(4147, 1376), (3491, 1736), (4553, 1763), (4468, 1678), (4866, 2052), (3584, 885)],
        )]
        moves = [
            'switch:3', 34699, 'switch:0', 'switch:4', 'item:300750', 'item:300751', 28300, 38251,
            28300, 29255, 'switch:5', 38252, 'item:300701', 'wait', 'item:300749', 'switch:3',
            'wait', 36386, 26428, 28211, 'item:300751', 'item:300701', 37807, 36391,
            28972, 28212, 'switch:2', 28211, 28435, 'wait', 36847, 36392,
            'switch:4', 'switch:5', 38374, 'wait',
        ]
        with patch.object(ex, '_teams', return_value=teams), patch.object(ex, '_team_command', side_effect=moves):
            row = ex.team_game(17, seed=17, steps=18, with_items=True)
        self.assertIsNone(row['failure'])
        self.assertEqual((row['replacements'], row['switches']), (4, 3))
        self.assertTrue(row['replay_ok'])

    def test_reversal_rule_and_inventory_debit_count_as_one_item(self):
        # Pin the moves, not an accidental sample from a particular roster size.
        teams = ([dict(uid=3724, soul=1756)], [dict(uid=4532, soul=1745)])
        with patch.object(ex, '_teams', return_value=teams), \
                patch.object(ex, '_team_command', side_effect=[28381, 28383, 'item:300751', 28383]), \
                patch.object(Match, 'replay', wraps=Match.replay) as replay:
            row = ex.team_game(5, seed=17, with_items=True, steps=2)
        events = replay.call_args.args[0]['steps'][1]['events']
        self.assertTrue(any('体力药剂反转' in line for line in events))
        self.assertIsNone(row['failure'])
        self.assertTrue(row['replay_ok'])
        self.assertEqual(row['items']['300751'], 1)

    def test_skips_follow_the_requested_version(self):
        for version in (1, 2, 3, 4, 5):
            with self.subTest(version=version):
                row = ex.probe(3437, 752, 31117, 10390, rules_version=version)
                self.assertIs(row['replay_ok'], True)
                self.assertEqual(row['skipped'], ['964'] if version < 5 else [])

    def test_miss_is_an_execution_even_with_an_unimplemented_clause(self):
        row = ex.probe(4942, 2141, 10210, 10008, rules_version=4, seed=17)
        self.assertIsNone(row['failure'])
        self.assertEqual(row['skipped'], ['36'])
        self.assertIs(row['executed'], True)
        self.assertIs(row['missed'], True)
        self.assertIs(row['successful'], False)
        self.assertIs(row['invalid'], False)
        self.assertIs(row['blocked'], False)

    def test_skipped_attribute_move_differs_from_move_without_clauses(self):
        skipped = ex.probe(4861, 2046, 29242, 10390, rules_version=4)
        plain = ex.probe(2724, 128, 10390, 10390, rules_version=4)
        self.assertTrue(skipped['executed'] and plain['executed'])
        self.assertEqual(skipped['skipped'], ['2392', '2175'])
        self.assertTrue(skipped['all_skipped'])
        self.assertFalse(plain['all_skipped'])
        self.assertFalse(skipped['triggered'] or plain['triggered'])

    def test_action_prevention_and_invalid_cast_are_distinct(self):
        start = Battle.action_start

        def inject(battle, actor, move):
            start(battle, actor, move)
            if actor.side == 0:
                target = battle.enemy(actor) if effect == '免攻' else actor
                target.give(effect, 2)

        for effect in ('停动', '技能无效', '免攻'):
            with self.subTest(effect=effect), patch.object(Battle, 'action_start', inject):
                # Four-slot 幻影蝶 on both sides. Only the left cast is affected.
                mid = 17226 if effect == '停动' else 10390
                row = ex.probe(2724, 128, mid, 10390, rules_version=4)
                self.assertIs(row['replay_ok'], True)
                self.assertIs(row['legal'], True)
                self.assertEqual(row['missing'], ['127'] if effect == '停动' else [])
                self.assertEqual(row['skipped'], [])
                self.assertIs(row['executed'], effect != '停动')
                self.assertIs(row['prevented'], effect == '停动')
                self.assertIs(row['invalid'], effect != '停动')
                self.assertIs(row['blocked'], effect == '免攻')

    def test_final_snapshot_and_rng_checked_after_strict_replay(self):
        replay = Match.replay

        def corrupt(*args, **kwargs):
            game = replay(*args, **kwargs)
            if field == 'hp':
                game.battle.front(0).hp -= 1
            else:
                game.battle.rng.random()
            return game

        for field in ('hp', 'rng'):
            with self.subTest(field=field), patch.object(Match, 'replay', corrupt):
                row = ex.probe(3425, 740, 31056, 10390)
                self.assertIs(row['replay_ok'], False)
                self.assertEqual(row['failure']['stage'], 'replay')
                self.assertEqual(row['failure']['commands'], [[31056, 10390]])
                self.assertIn('快照' if field == 'hp' else '随机', row['failure']['message'])

    def test_scoped_exercise_covers_union_and_filters_teams(self):
        old = ex.roster_ids('legacy165')
        new = ex.roster_ids('added')
        december = ex.roster_ids('december')
        ranked = ex.roster_ids('ranked120')
        self.assertEqual([len(ids) for ids in (old, new, december, ranked)], [164, 77, 222, 120])
        self.assertEqual(december - old, new)
        self.assertEqual(ex.roster_ids('supplement'), {4982})
        self.assertEqual(ex.roster_ids('all'), old | new | {4982})
        self.assertEqual(sum(u in ranked for u, _, _ in ex.combinations(default_only=True)), 2386)
        with redirect_stdout(StringIO()) as out, patch.object(Match, 'replay', wraps=Match.replay) as replay:
            code = ex.main(['--roster', 'added', '--uid', '4646', '--foe', '10390',
                            '--teams', '2', '--steps', '4', '--json'])
        result = json.loads(out.getvalue())
        self.assertEqual((code, result['selected']['pets'], result['teams']['replay_ok']), (0, 1, 2))
        for call in replay.call_args_list[-2:]:
            for side in ('left', 'right'):
                self.assertTrue(all(row['uid'] in new for row in call.args[0]['setup'][side]))

    def test_supplement_teams_start_with_new_member_plus_five_distinct_allies(self):
        import random
        for team in ex._teams(False, random.Random(42), 'supplement'):
            self.assertEqual(team[0], dict(uid=4982, soul=2183))
            self.assertEqual(len({row['uid'] for row in team}), 6)

    def test_smoke_limits_battles_without_shrinking_catalog(self):
        with redirect_stdout(StringIO()) as out:
            code = ex.main(['--smoke', '--json'])
        self.assertEqual(code, 0)
        result = json.loads(out.getvalue())
        counts, probes = result['catalog'], result['probes']
        self.assertEqual([counts[k] for k in ('pets', 'skills', 'souls', 'pairs', 'combinations')],
                         [242, 3685, 302, 4758, 6078])
        self.assertGreater(probes['executed'], 0)
        self.assertEqual(probes['cases'], 2 * result['selected']['combinations'])
        self.assertLess(probes['cases'], 2 * counts['combinations'])
        self.assertEqual(probes['replay_ok'], probes['cases'])
        self.assertEqual(probes['failed'], 0)

    def test_team_repeat_replays_both_runs_but_counts_one_battle(self):
        with redirect_stdout(StringIO()) as out, patch.object(Match, 'replay', wraps=Match.replay) as replay:
            code = ex.main(['--teams-only', '--seed', '18', '--steps', '10', '--items', '--repeat', '2', '--json'])
        self.assertEqual(code, 0)
        result = json.loads(out.getvalue())
        self.assertEqual(result['probes']['cases'], 0)
        first, again = [call.args[0] for call in replay.call_args_list]
        self.assertEqual(first, again)
        self.assertEqual([len(first['setup'][side]) for side in ('left', 'right')], [6, 6])
        teams = result['teams']
        self.assertEqual((teams['cases'], teams['steps'], teams['replay_ok']), (1, 10, 1))
        self.assertEqual(teams['items'], dict.fromkeys(('300701', '300749', '300750', '300751'), 2))
        self.assertGreater(teams['switches'], 0)
        self.assertGreater(teams['replacements'], 0)

    def test_failure_jsonl_keeps_only_the_failed_opponent_and_its_commands(self):
        replay = Match.replay

        def reject_one(saved, **kwargs):
            if saved['steps'][-1]['commands'][1] == 10390:
                raise ValueError('test replay mismatch')
            return replay(saved, **kwargs)

        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()) as out:
            path = Path(tmp) / 'failures.jsonl'
            with patch.object(Match, 'replay', reject_one):
                code = ex.main(['--uid', '4500', '--skill', '28328', '--failures', str(path), '--json'])
            self.assertEqual(code, 1)
            line, = path.read_text(encoding='utf8').splitlines()
        report = json.loads(out.getvalue())
        self.assertEqual((report['probes']['replay_ok'], report['failed']), (1, 1))
        failed = json.loads(line)
        self.assertEqual(failed, report['first_failure'])
        self.assertEqual(failed['failure']['stage'], 'replay')
        self.assertEqual(failed['failure']['commands'], [[28325, 10390], [28326, 10390], [28328, 10390]])

    def test_legacy_rules_reject_items_before_simulation(self):
        with redirect_stderr(StringIO()), patch.object(ex, 'probe') as probe:
            with self.assertRaises(SystemExit) as error:
                ex.main(['--smoke', '--rules-version', '4', '--items'])
            self.assertEqual(error.exception.code, 2)
            probe.assert_not_called()
