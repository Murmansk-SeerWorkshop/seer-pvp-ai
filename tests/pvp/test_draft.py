"""Visible-information BP, independent of battle state, replays and training."""
import csv
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pvp.draft import SEASON, DraftState, parse_ids, recommend
from pvp.draft import rules


def ids(rows):
    return tuple(row.uid for row in rows)


class DraftLegality(unittest.TestCase):
    def test_exact_names_ids_and_pool_boundaries(self):
        self.assertEqual(parse_ids(' 帝皇之戎，4766, 混元天尊 '), (4950, 4766, 3788))
        self.assertEqual(parse_ids('帝皇之戎、4766'), (4950, 4766))
        self.assertEqual(parse_ids('  '), ())
        self.assertEqual(parse_ids('幻影蝶', experimental=True), (2724,))
        for text in (None, '2724', '幻影蝶', '帝皇', '0', '4950,帝皇之戎'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_ids(text)

    def test_opt_in_pool_and_full_rankings_do_not_leak(self):
        std = recommend(DraftState(), limit=242)
        trial = recommend(DraftState(experimental=True), limit=242)
        self.assertEqual(len(std.picks), 24)
        self.assertEqual(len(trial.picks), 242)
        self.assertEqual(len(trial.bans), 242)
        self.assertIn(2724, ids(trial.leads))
        self.assertIn('试验', ''.join(trial.warnings))
        self.assertEqual(std, recommend(DraftState(), limit=242))
        self.assertFalse(std.experimental)
        self.assertTrue(trial.experimental)
        # 3994 is outside the top 100 of both season rankings.
        rows = {r.uid: r for r in trial.picks}
        self.assertIn(4982, rows)
        self.assertEqual((rows[3994].appearance_rank, rows[3994].ban_rank), (158, 186))
        self.assertEqual((rows[4422].appearance_rank, rows[4422].ban_rank), (96, 136))

    def test_both_rank_columns_and_snapshot_date_match_the_complete_local_csv(self):
        r = recommend(DraftState(experimental=True, team_size=1), limit=242)
        path = Path(__file__).resolve().parents[2] / 'data/roster/名单.csv'
        with path.open(encoding='utf-8-sig') as fh:
            expected = {int(row['精灵ID']): (row['快照日期'], int(row['赛季总榜出场排名']),
                                             int(row['赛季总榜禁场排名'])) for row in csv.DictReader(fh)}
        self.assertEqual({s.uid: (r.rank_date, s.appearance_rank, s.ban_rank)
                          for s in r.picks if s.uid in expected}, expected)
        missing = [s for s in r.picks if s.uid not in expected]
        self.assertEqual(len(missing), 122)
        for row in missing:
            self.assertEqual((row.appearance_rank, row.ban_rank), (None, None))
            self.assertEqual((row.points['appearance'], row.points['ban']), (0, 0))
            self.assertIn('无总榜名次', row.reasons[0])

    def test_all_inputs_reject_duplicate_out_of_pool_and_non_int_ids(self):
        for field in ('ours', 'theirs', 'banned', 'available', 'revealed'):
            for bad in ((4950, 4950), (2724,), (True,), (4950.0,), '4950', 4950):
                with self.subTest(field=field, bad=bad), self.assertRaises(ValueError):
                    recommend(DraftState(**{field: bad}))

    def test_guard_switches_team_size_and_locked_conflicts(self):
        for kw in (dict(experimental=1), dict(allow_mirror='yes'), dict(team_size=True),
                   dict(team_size=7), dict(team_size=0), dict(team_size=2.0),
                   dict(ours=(4950,), banned=(4950,)), dict(theirs=(4950,), banned=(4950,)),
                   dict(ours=(4950,), theirs=(4950,)), dict(theirs=(4950, 4766), team_size=1),
                   dict(ours=(4950, 4766), team_size=1)):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                recommend(DraftState(**kw))
        for bad in (0, -1, True, 1.5):
            with self.assertRaises(ValueError):
                recommend(DraftState(), limit=bad)

    def test_candidates_are_intersected_with_legal_moves(self):
        both = (4950, 4766, 3788, 3432, 4797)
        state = DraftState(ours=(4950,), theirs=(4766,), banned=(3788,),
                           available=both, revealed=both, team_size=2)
        r = recommend(state)
        self.assertEqual(set(ids(r.bans)), {3432, 4797})
        self.assertEqual(set(ids(r.picks)), {3432, 4797})
        self.assertEqual(ids(r.leads), (4950,))
        self.assertEqual(r.team, (4950, r.picks[0].uid))
        self.assertTrue(r.complete)
        self.assertEqual(recommend(replace(state, revealed=())).bans, ())
        self.assertFalse(recommend(replace(state, available=())).complete)

    def test_empty_or_insufficient_pool_returns_only_possible_steps(self):
        r = recommend(DraftState(ours=[4950], available=[3788, 4950], team_size=3))
        self.assertEqual(r.team, (4950, 3788))
        self.assertFalse(r.complete)
        self.assertIn('不足', ''.join(r.warnings))
        empty = recommend(DraftState(available=(), revealed=()))
        self.assertEqual((empty.bans, empty.picks, empty.leads, empty.team), ((), (), (), ()))
        self.assertFalse(empty.complete)

    def test_full_sides_and_explicit_mirror(self):
        state = DraftState(ours=(4950,), theirs=(4950,), team_size=1, allow_mirror=True)
        r = recommend(state)
        self.assertEqual(ids(r.leads), (4950,))
        self.assertEqual((r.picks, r.completion, r.bans), ((), (), ()))
        r = recommend(replace(state, ours=(), available=(4950,)))
        self.assertEqual(r.team, (4950,))

    def test_global_ban_does_not_remove_a_required_ally(self):
        r = recommend(DraftState(ours=(4950,), available=(4766, 3788), team_size=3,
                                 revealed=(3788, 3432)))
        self.assertEqual(ids(r.bans), (3432,))

    def test_unknown_season_warns_and_does_not_infer_bans(self):
        state = DraftState(available=(4000,), team_size=1, experimental=True)
        r = recommend(replace(state, season='2031-01-01'))
        self.assertEqual(r.team, (4000,))
        self.assertIsNone(r.season)
        self.assertIn('未知', ''.join(r.warnings))
        self.assertEqual(recommend(state).team, r.team)

    def test_snapshot_group_zero_and_independent_caps(self):
        state = DraftState(season=SEASON, experimental=True, ours=(3311, 4930),
                           available=(4000, 3516, 4950), revealed=(4000, 3516))
        r = recommend(state)
        self.assertEqual(r.season, SEASON)
        self.assertEqual(ids(r.picks), (4950,))
        self.assertEqual(ids(r.bans), (3516,))
        self.assertIn('2027-01-08', ''.join(r.warnings))
        self.assertIn('4000', ''.join(r.warnings))
        self.assertIn('3516', ''.join(r.warnings))
        opposite = recommend(replace(state, ours=(), theirs=state.ours))
        self.assertEqual(opposite.bans, ())
        self.assertIn(3516, ids(opposite.picks))
        for invalid in ((4800,), (4186,), (4000,), (3311, 4930, 3516), (4903, 3432, 4766, 3056)):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                recommend(replace(state, theirs=invalid, ours=()))

    def test_snapshot_cap_is_rechecked_after_each_pick(self):
        eligible = (4903, 4354, 3432, 4766, 3056, 4797)
        r = recommend(DraftState(season=SEASON, available=eligible), limit=1)
        self.assertEqual(len(r.picks), 1)
        self.assertEqual(len(r.team), 3)
        self.assertFalse(r.complete)
        self.assertEqual(len(set(r.team)), 3)

    def test_broken_snapshot_never_silently_disables_limits(self):
        original = rules._TABLE.read_text(encoding='utf8')
        malformed = (original.replace('+08:00', '+00:00'),
                     original.replace('"groups":', '"groups": {}, "groups":'),
                     original.replace('4186', '4800'))
        with TemporaryDirectory() as folder, patch.object(rules, '_TABLE', Path(folder) / 'table.json'):
            for content in (None, *malformed):
                if content is not None:
                    rules._TABLE.write_text(content, encoding='utf8')
                with self.assertRaises(ValueError):
                    recommend(DraftState(season=SEASON))
            self.assertTrue(recommend(DraftState()).complete)


class DraftEvidence(unittest.TestCase):
    def test_no_targets_has_no_matchup_points_and_still_explains_priority(self):
        r = recommend(DraftState(available=(4766,), revealed=(), team_size=1))
        self.assertIsNone(r.leads[0].example)
        self.assertEqual(r.leads[0].points['attack'], 0)
        self.assertEqual(r.leads[0].points['guard'], 0)
        self.assertIn('+3', ''.join(r.leads[0].reasons))
        self.assertIn('没有可比较', ''.join(r.warnings))

    def test_global_ban_ignores_the_ally_who_would_also_be_banned(self):
        r = recommend(DraftState(available=(4766, 4930), revealed=(4766,),
                                 allow_mirror=True, team_size=1))
        self.assertEqual(r.bans[0].example.target, 4930)
        self.assertIn(4766, ids(r.picks))

    def test_recommendations_leave_old_replays_reproducible(self):
        from pvp.session import Match
        with TemporaryDirectory() as folder:
            for version in range(1, 5):
                match = Match([4950], [3432], rules_version=version)
                match.play(38566, 38551)
                path = Path(folder) / f'{version}.json'
                match.save(path)
                saved = json.loads(path.read_text(encoding='utf8'))
                if version == 1:
                    del saved['setup']['rules_version']
                recommend(DraftState(experimental=True, ours=(2724,), theirs=(4950,)))
                replay = Match.replay(saved)
                self.assertEqual(match.steps, replay.steps)
                self.assertEqual(version, replay.battle.rules_version)

    def test_matching_uses_best_actual_attack_and_reverse_factor(self):
        r = recommend(DraftState(ours=(4950, 4797), theirs=(4766,)))
        self.assertEqual(ids(r.leads), (4797, 4950))
        best = r.leads[0]
        self.assertEqual(best.example.target, 4766)
        self.assertEqual(best.example.move, 38019)
        self.assertEqual((best.example.outgoing, best.example.incoming), (2, 1.25))
        self.assertIn('机械', ''.join(best.reasons))
        self.assertIn('×2', ''.join(best.reasons))

    def test_no_automatic_best_subtype_or_synthetic_minimum(self):
        cases = [(4950, 3432, 0.6875), (3414, 4717, 0), (4902, 3613, 0)]
        for uid, target, factor in cases:
            r = recommend(DraftState(ours=(uid,), theirs=(target,), experimental=True))
            self.assertEqual(r.leads[0].example.outgoing, factor)

    def test_no_hidden_team_or_implied_lead_when_preview_is_partial(self):
        state = DraftState(theirs=(4766, 4676), available=(4797,), revealed=(4950,))
        r = recommend(state)
        self.assertEqual(ids(r.bans), (4950,))
        self.assertEqual(r.picks[0].new_targets, (4676, 4766))
        self.assertEqual(r.picks, recommend(replace(state, theirs=(4676, 4766))).picks)
        self.assertEqual(r.picks, recommend(replace(state, revealed=(3788,))).picks)

    def test_ban_threat_compares_candidate_to_our_locks(self):
        state = DraftState(ours=(4766,), revealed=(4797, 4661))
        r = recommend(state)
        self.assertEqual(ids(r.bans), (4797, 4661))
        self.assertEqual(r.bans[0].example.target, 4766)
        self.assertEqual(r.bans[0].example.outgoing, 2)

    def test_each_fill_step_matches_a_fresh_ranking_and_does_not_recount_coverage(self):
        state = DraftState(ours=(4950,), theirs=(4766, 4676), team_size=4)
        r = recommend(state, limit=1)
        self.assertEqual(len(r.completion), 3)
        self.assertTrue(r.complete)
        covered = set()
        for row in r.completion:
            self.assertEqual(row, recommend(state, limit=1).picks[0])
            self.assertFalse(covered.intersection(row.new_targets))
            covered.update(row.new_targets)
            state = replace(state, ours=(*state.ours, row.uid))
        self.assertEqual(covered, {4766, 4676})

    def test_scores_are_explained_additive_and_deterministic(self):
        state = DraftState(ours=(4950, 3432), theirs=(4766, 4676), experimental=True)
        r = recommend(state, limit=242)
        self.assertEqual(r, recommend(state, limit=242))
        for rows in (r.picks, r.leads, r.bans):
            self.assertEqual(list(rows), sorted(rows, key=lambda x: (-x.score, x.uid)))
            for row in rows:
                self.assertAlmostEqual(sum(row.points.values()), row.score)
                self.assertTrue(row.reasons)
