"""Replays of ordinary commands with unmodified opening souls on both sides."""
from dataclasses import replace
import unittest

from pvp import trial_effects, trial_souls
from pvp.catalog import loadout
from pvp.session import Match
from pvp.trial_extra_i_common import actual_cast
from tests.pvp.test_trial_extra_i import fixture
from tests.pvp.test_trial_session import record


def team(uid, fast, *, hp=9000, moves=None, **stats):
    return [dict(uid=uid, panel=dict(hp=hp, spe=700 if fast else 120, **stats), moves=moves)]


def reactions(match, eid):
    b = match.battle
    return [r for r in b.ledger.report(b)['rules'] if r.get('source_skill') and r['triggered']
            and any(e['effect_id'] == eid for e in r.get('seerapi', ()))]


class Replays(unittest.TestCase):
    def check_replay(self, game):
        data = record(game)
        replay = Match.replay(data, experimental=True)
        self.assertEqual(record(replay), data)
        self.assertEqual(game.battle.rng.getstate(), replay.battle.rng.getstate())
        self.assertFalse(any(r['residual'] for r in game.battle.ledger.report(game.battle)['net']))

    def test_724_sees_the_actual_crit_modified_and_element_modified_attack(self):
        for form in (False, True):
            with self.subTest(form=form):
                owner = team(4706, True, hp=6000,
                             moves=[28882, 28880 if form else 28884, 28885, 37647, 28886])
                foe = (team(4872, False, hp=6000, moves=[10157, 20044, 29270, 38274, 38275])
                       if form else team(4163, False, hp=6000))
                m = Match(owner, foe, seed=1, rules_version=5, experimental=True)
                # Soul 2059 rewrites the type in the fourth turn. EID 696
                # independently changes the crit rate of 34778 during prepare.
                for _ in range(3 if form else 0):
                    m.play(28880, 20044)
                m.play(28882, 10157 if form else 34778)
                self.assertEqual(len(reactions(m, 724)), 1)
                events = m.battle.ledger.report(m.battle)['events']
                self.assertEqual([e['kind'] for e in events[:2]], ['攻击', '恢复'])
                self.assertEqual(events[0]['loss'], events[1]['recovered'])
                self.check_replay(m)

    def test_1011_block_debits_the_attacker_as_true_damage(self):
        m = Match(team(4808, True), team(4163, False), seed=1, experimental=True)
        m.play(29128, 34778)
        packets = [e for e in m.battle.ledger.report(m.battle)['events'] if e['skill'] == 34778]
        self.assertEqual((packets[0]['kind'], packets[0]['loss']), ('攻击', 0))
        self.assertEqual((packets[1]['kind'], packets[1]['loss']), ('真实', packets[0]['raw']))
        self.check_replay(m)

    def test_1011_recognizes_696_on_either_side(self):
        for owner in (0, 1):
            teams = [team(4808, True), team(4163, False)]
            order = 1 if owner == 0 else -1
            m = Match(*teams[::order], seed=1, rules_version=5, experimental=True)
            m.play(*(29128, 34778)[::order])
            self.assertEqual([r['source']['side'] for r in reactions(m, 1011)], [owner])
            attacks = [e for e in m.battle.ledger.report(m.battle)['events'] if e['skill'] == 34778]
            self.assertEqual((attacks[0]['kind'], attacks[0]['loss']), ('攻击', 0))
            self.assertEqual((attacks[1]['kind'], attacks[1]['loss']), ('直接扣除', attacks[0]['raw']))
            self.check_replay(m)

    def test_cast_identity_still_rejects_other_skills_or_a_changed_category(self):
        _, c = fixture(4163, 34778)
        move = c.move
        for change in (dict(power=move.power+1), dict(attack=False), dict(id=0),
                       dict(fifth=not move.fifth), dict(priority=move.priority+1)):
            c.move = replace(move, **change)
            self.assertFalse(actual_cast(c, c.user, c.target))

    def test_rule_four_preserves_the_preexisting_29128_and_37295_order(self):
        m = Match(team(4808, True), team(4186, False), seed=19, rules_version=4, experimental=True)
        m.play(29128, 37295)
        self.assertFalse(reactions(m, 545))
        self.assertNotIn('流血', m.battle.front(1).status)
        self.check_replay(m)

    def test_1228_targets_the_attacker_after_the_attack_on_either_side(self):
        for side in (0, 1):
            order = 1 if side == 0 else -1
            m = Match(*(team(4749, True), team(4600, False))[::order],
                      seed=11, rules_version=5, experimental=True)
            m.play(*(29026, 37093)[::order])
            reaction, = reactions(m, 1228)
            self.assertEqual((reaction['source']['side'], reaction['skill']), (side, 37093))
            self.assertIn('烧伤', m.battle.front(1-side).status)
            self.assertNotIn('烧伤', m.battle.front(side).status)
            self.check_replay(m)

    @unittest.skipUnless('after_ko' in trial_effects.EXTRA_EVENTS, '需要击败后通知')
    def test_2456_redeems_the_previous_fifth_on_the_next_skill_ko(self):
        m = Match(team(3847, True, hp=6000), team(4600, False, hp=800),
                  seed=11, rules_version=5, experimental=True)
        m.play(38455, 37093)
        self.assertGreater(m.battle.front(1).hp, 0)
        self.assertFalse(reactions(m, 2456))
        m.play(33205, 37093)
        reaction, = reactions(m, 2456)
        self.assertEqual((reaction['source_skill'], reaction['skill']), (38455, 33205))
        u = m.battle.front(0)
        self.assertEqual(u.pp, {mid: move.pp for mid, move in u.skills.items()})
        self.check_replay(m)

    @unittest.skipUnless('after_damage' in trial_effects.EXTRA_EVENTS, '需要引擎的实扣通知')
    def test_545_direct_deduction_is_separate_from_later_percentage_loss(self):
        m = Match(team(4808, True), team(4186, False), seed=19, rules_version=5, experimental=True)
        m.play(29128, 37295)
        self.assertEqual(len(reactions(m, 1011)), 1)
        self.assertEqual(len(reactions(m, 545)), 1)
        self.assertEqual(m.battle.front(1).status['流血'], 3)
        self.check_replay(m)

    @unittest.skipUnless('after_damage' in trial_effects.EXTRA_EVENTS, '需要引擎的实扣通知')
    def test_1300_heavy_first_segment_triggers_one_random_pair_after_reduction(self):
        moves = [s.id for s in loadout(4712, experimental=True)]
        moves[0] = 11904
        m = Match(team(3550, True, **{'def': 85, 'spd': 85}),
                  team(4712, False, moves=moves, spa=1200, atk=1300),
                  seed=19, rules_version=5, experimental=True)
        m.play(25898, 11904)
        hits = [e for e in m.battle.ledger.report(m.battle)['events'] if e['kind'] == '攻击']
        self.assertGreater(len(hits), 1)
        self.assertTrue(all(e['loss'] == e['raw']//2 for e in hits))
        self.assertEqual([e['loss'] > 280 for e in hits], [True]+[False]*(len(hits)-1))
        self.assertEqual(len(reactions(m, 1300)), 1)
        self.check_replay(m)

    @unittest.skipUnless('before_opponent_damage' in trial_effects.EXTRA_EVENTS, '需要攻击伤害前通知')
    def test_1236_one_third_precedes_the_incoming_attack(self):
        m = Match(team(5000, True), team(2724, False), seed=19, rules_version=5, experimental=True)
        m.play(25678, 12011)
        events = [e for e in m.battle.ledger.report(m.battle)['events'] if e['skill'] == 12011]
        self.assertEqual([(e['kind'], e['target']['side']) for e in events[:2]],
                         [('百分比', 1), ('攻击', 0)])
        self.assertEqual(events[0]['loss'], 3000)
        self.assertEqual(len(reactions(m, 1236)), 1)
        self.check_replay(m)

    @unittest.skipUnless('reflect_status' in trial_effects.EXTRA_EVENTS, '需要反弹异常通知')
    def test_1687_and_1932_do_not_double_reflect_the_opening_soul(self):
        for owner, sid, eid in ((4761, 29055, 1687), (4186, 29188, 1932)):
            with self.subTest(eid=eid):
                m = Match(team(owner, True), team(5000, False),
                          seed=19, rules_version=5, experimental=True)
                if owner == 4761:
                    # 1972 already reflects in the first turn. The skill's
                    # window remains active even if its next use is invalid.
                    m.play(sid, 25678)
                    self.assertFalse(reactions(m, eid))
                m.play(sid, 25678)
                self.assertEqual(len(reactions(m, eid)), 1)
                self.assertNotIn('疲惫', m.battle.front(0).status)
                self.assertFalse(hasattr(m.battle, '_trial_stack'))
                self.check_replay(m)

    def test_2271_failed_stone_grants_two_attacks_without_spending_on_status(self):
        left = team(4995, False, hp=16000)
        right = team(3407, True, hp=30000)
        left[0]['resist'] = {'麻痹': 100, '焚烬': 100}
        right[0]['resist'] = {'石化': 100}
        m = Match(left, right, seed=19, rules_version=5, experimental=True)
        if not hasattr(m.battle, 'grant_next_crit'):
            self.skipTest('需要当前持有者的按次必暴接口')
        m.play(29464, 38408)
        m.play(29463, 38407)
        self.assertEqual(len(reactions(m, 2271)), 1)
        for critical in (True, True, False):
            m.play(38549, 38408)
            attack, = [e for e in m.battle.ledger.report(m.battle)['events']
                       if e['skill'] == 38549 and e['kind'] == '攻击']
            self.assertIs(attack['crit'], critical)
        self.check_replay(m)

    @unittest.skipUnless('after_damage' in trial_effects.EXTRA_EVENTS, '需要本回合护盾承伤计数')
    def test_1626_reflects_only_this_turns_absorption_before_1752_and_2318(self):
        moves = [s.id for s in loadout(4712, experimental=True)]
        moves[0] = 11904
        m = Match(team(3516, False, hp=16000), team(4712, True, moves=moves, hp=24000, atk=400, spa=400),
                  seed=19, rules_version=5, experimental=True)
        for mid in (25873, 38009, 38009):
            m.play(mid, 11904)
        before = m.battle.front(0).shield
        m.play(38010, 11904)
        ledger = m.battle.ledger.report(m.battle)
        absorbed = sum(e['shield'] for e in ledger['events'] if e['skill'] == 11904)
        self.assertGreater(before, absorbed)
        self.assertGreater(absorbed, 0)
        remaining = before - absorbed
        damage = [(e['kind'], e['raw']) for e in ledger['events']
                  if e['skill'] == 38010 and e['kind'] in ('百分比', '固定')]
        soul_break = trial_souls.get_hook(m.battle, m.battle.front(0), 'shield_broken')
        extra = [('百分比', 8000)] if soul_break else []
        self.assertEqual(damage, [('百分比', absorbed*40//100), *extra, ('固定', 300),
                                  ('百分比', remaining + remaining//400*40)])
        self.assertFalse(m.battle.front(0).temp['本回合护盾承伤'])
        self.check_replay(m)
