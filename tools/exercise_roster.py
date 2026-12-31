"""Exercise the opt-in roster locally. A cast is not evidence of effect coverage."""
import argparse
from collections import Counter
from contextlib import ExitStack
from hashlib import sha256
import json
from pathlib import Path
import random

from pvp import catalog, items, terms, trial, trial_souls
from pvp.session import Match, TRIAL_FORMAT, canonical, outcome
from pvp.state import CURRENT_RULES
from pvp.trace import verify
from .seerapi_snapshot import COMMANDS, TARGET, triggered_effects


# Representative cases, including the four-slot pet, gated fifth, zero PP,
# multiple souls, missing clauses and the non-conflicting copy of 混色.
SMOKE = {(2987, 19100), (3665, 32300), (2724, 23975), (4500, 28328), (3711, 38319), (4358, 38358),
         (4950, 38568), (3896, 26810), (4861, 38237), (4861, 29242)}
FLAGS = ('entered', 'legal', 'executed', 'successful', 'invalid', 'blocked', 'prevented', 'all_skipped',
         'missed', 'hit_muted', 'bypass', 'replay_ok')


def _souls(pet):
    return [s['id'] for s in pet['souls']]


VIEWS = ('all', 'ranked120', 'legacy165', 'december', 'added', 'supplement')


def roster_ids(view):
    pool = set(trial.roster())
    if view == 'all':
        return pool
    if view == 'ranked120':
        return set(map(int, terms.trial_table(ranked_only=True)['pets']))
    recent = set(map(int, terms.supplement()['pets']))
    if view == 'supplement':
        return recent
    if view == 'legacy165':
        return pool - set(terms.expansion()['added']) - recent
    if view in ('december', 'added'):
        return set(terms.expansion()[view])
    raise ValueError(f'未知名单 {view}')


def combinations(*, default_only=False):
    """Catalogue candidates, before checking the actual in-battle action list."""
    return [(uid, soul, move['id'])
            for uid, p in sorted(trial.roster().items())
            for soul in (_souls(p)[-1:] if default_only else _souls(p))
            for move in sorted(p['skills'], key=lambda m: m['id'])]


def _counts(cases):
    return dict(pets=len({u for u, _, _ in cases}), souls=len({s for _, s, _ in cases if s is not None}),
                skills=len({m for _, _, m in cases}), pairs=len({(u, m) for u, _, m in cases}),
                combinations=len(cases))


def _require(condition, reason):
    if not condition:
        raise ValueError(reason)


def _setup(uid, soul, sid, foe, version, seed):
    _require(foe in COMMANDS, '对手需使用无附效的指定招式')
    refs = terms.references()
    _require(not refs['skills'][str(foe)] and str(foe) not in refs['hidden'], '对手招式有额外效果')
    pet = trial.roster()[uid]
    advanced = soul is not None and soul == _souls(pet)[-1]
    moves = [m.id for m in catalog.loadout(uid, advanced=advanced, experimental=True)]
    if sid not in moves:
        moves[4 if catalog.skill(uid, sid, experimental=True).fifth else 0] = sid
    prep = []
    right = [TARGET]
    if (uid, sid) == (4500, 28328):
        # 武心婵 must spend the three scales in battle, never edit the lock.
        moves = [28325, 28326, 28327, 36632, 28328]
        prep = [(28325, foe), (28326, foe)]
    if (uid, sid) == (4871, 38272) and version >= 11:
        # Two attempts with 火花 trigger 510 knots and then the dragon form.
        # Bring in the ordinary control on KO before the target command.
        right = [dict(uid=4517, moves=[10007, 28340, 28339, 36667, 36668],
                      panel={'hp': 1100, 'atk': 30, 'spa': 30, 'def': 25, 'spd': 25}), TARGET]
        prep = [(29266, 10007), (29266, 10007), (38271, 10007)]
    if uid == 4816 and sid != 38085 and version >= 11:
        # An opening ordinary skill is invalidated by the active resonator.
        # Spend the fifth normally, then observe the requested cast in isolation.
        right = [{**TARGET, 'panel': {**TARGET['panel'], 'hp': 2600, 'spd': 650}}]
        prep = [(38085, foe)]
    if uid == 4911 and sid != 38419 and version >= 11:
        # Consume the mandatory conversion first. Never credit the selected
        # ordinary move when the game actually executed a different slot.
        right = [{**TARGET, 'panel': {**TARGET['panel'], 'hp': 2600, 'spd': 650}}]
        prep = [(38419, foe)]
    setup = dict(left=[dict(uid=uid, soul=soul, moves=moves)], right=right,
                 seed=seed, experimental=True, rules_version=version)
    return setup, prep


def _check(b, trace):
    """Check opening and each decision, including both bodies and pending KOs."""
    for row in trace['net']:
        _require(row['residual'] == (None if row['before'] is None else 0), f'体力流水不平 {row}')
    for side, team in enumerate(b.teams):
        front = b.front(side)
        if not b.done:
            _require((front.hp == 0) == (side in b.pending), f'前排体力与补位不符 {side}')
            _require(b.actions(side), f'没有可选动作 {side}')
        for slot, u in enumerate(team):
            _require((u.side, u.slot) == (side, slot), f'位置错误 {side}/{slot}')
            _require(all(-6 <= n <= 6 for n in u.stages.values()), f'能力越界 {u.uid}')
            for body in (u.body, u.reserve):
                if body is None:
                    continue
                _require(0 <= body.hp <= u.maxhp, f'体力越界 {u.uid}/{body.role}')
                _require(body.pp.keys() == u.skills.keys(), f'PP 栏不符 {u.uid}')
                for sid, n in body.pp.items():
                    _require(0 <= n <= u.skills[sid].pp, f'PP 越界 {u.uid}/{sid}/{n}')


def _replay(game):
    """Round-trip the trial save schema in memory, with no observer on replay."""
    b = game.battle
    record = dict(format=TRIAL_FORMAT, experimental=True, seerapi=trial.source_versions(),
                  setup=game.setup, opening=b.opening, opening_trace=game.opening_trace,
                  steps=game.steps, result=outcome(b))
    saved = canonical(record)
    replay = Match.replay(saved, experimental=True).battle
    verify(canonical(b.snapshot()), canonical(replay.snapshot()), '终态快照')
    _require(b.rng.getstate() == replay.rng.getstate(), '复算随机状态不符')
    # No time, path or machine-dependent values enter the repeat check.
    content = json.dumps([saved, b.rng.getstate()], sort_keys=True, separators=(',', ':'))
    return sha256(content.encode()).hexdigest()


def _play(game, commands, attempted):
    b = game.battle
    attempted.append(list(commands))
    for side, command in enumerate(commands):
        _require(command in b.actions(side), f'非法动作 {b.turn}/{side}/{command}')
    game.play(*commands)
    trace = game.steps[-1]['trace']
    _check(b, trace)
    return trace


def _observe(game, sid, foe, attempted, row):
    """Read Cast flags on this instance only. Zero PP cost can still be a cast."""
    b = game.battle
    owner = b.front(0)
    execute = b.execute
    previous = owner.uses[sid]
    casts = []

    def observe(user, mid, first):
        cast = execute(user, mid, first)
        if user is owner and mid == sid and cast is not None:
            casts.append(cast)
        return cast

    b.execute = observe
    try:
        trace = _play(game, ('wait' if b.committed(0) else sid, foe), attempted)
    finally:
        del b.execute
    spent = [p for p in trace['pp'] if p['reason'] == '出招' and p['move'] == sid
             and (p['target']['side'], p['target']['slot'], p['target']['uid']) == (0, 0, owner.uid)]
    _require(len(casts) == len(spent) == owner.uses[sid] - previous <= 1, '出招流水与实际执行不符')
    row.update(executed=bool(casts), prevented=not casts, initiative=trace['initiative'])
    if casts:
        cast, = casts
        _require(cast.pp_slot == sid, '目标招式已被替换，不能计为执行')
        for key in ('invalid', 'blocked', 'missed', 'hit_muted', 'bypass'):
            row[key] = bool(getattr(cast, key))
        # Deliberately conservative. An invalid move can still trigger a
        # compensation, and a clean cast may contain skipped clauses.
        row['successful'] = not (cast.invalid or cast.blocked or cast.missed or cast.hit_muted)
    row['triggered'] = triggered_effects(trace['rules'], owner.uid, sid)
    row['skipped'] = [eid for r in trace['rules'] if r['skill'] == sid and
                      r['source']['side'] == 0 and r['source']['uid'] == owner.uid
                      for eid in r.get('skipped', ())]
    _require(row['skipped'] == (row['missing'] if casts else []), '未实现项与实际跳过记录不符')
    if row['skipped']:
        refs = terms.references()
        clauses = len(refs['skills'][str(sid)]) + int(str(sid) in refs['hidden'])
        row['all_skipped'] = len(row['skipped']) == clauses


def _failure(stage, exc, setup, attempted):
    return dict(stage=stage, error=type(exc).__name__, message=str(exc), setup=setup, commands=attempted)


def probe(uid, soul, sid, foe, *, rules_version=CURRENT_RULES, seed=17):
    """One selected soul and one target move against one controlled command."""
    row = dict.fromkeys(FLAGS, False)
    row.update(kind='probe', uid=uid, soul=soul, skill=sid, foe=foe, seed=seed,
               rules_version=rules_version, steps=0, failure=None, skipped=[], missing=[], triggered=[])
    attempted, setup, stage = [], None, 'setup'
    try:
        setup, prep = _setup(uid, soul, sid, foe, rules_version, seed)
        row['missing'] = list(trial.missing(uid, sid, rules_version=rules_version))
        row['soul_note'] = trial.soul_note(uid, soul, rules_version=rules_version)
        game = Match(**setup)
        b = game.battle
        owner = b.teams[0][0]
        row['entered'] = owner.entries > 0 and owner.soul == soul and owner.uid == uid
        _require(row['entered'] and sid in owner.skills, '未按配置登场')
        _check(b, game.opening_trace)
        stage = 'unlock'
        if prep and uid not in (4816, 4911):
            _require(sid not in b.actions(0), '第五技能提前解封')
        for pair in prep:
            _play(game, pair, attempted)
            row['steps'] += 1
        stage = 'target'
        _require(b.front(0) is owner, '目标回合对阵条件不符')
        row['legal'] = sid in b.actions(0)
        if (uid, sid) == (4871, 38272) and b.blind_replacement:
            # The final setup attack KOs the lead. Lock the fifth before the
            # forced switch, then observe the real cast on the wait command.
            _require(row['legal'] and b.pending == (1,) and b.actions(1) == ['switch:1'],
                     '嘲风解封后需要对手单方补位')
            before = owner.pp[sid], owner.uses[sid]
            _play(game, (sid, 'switch:1'), attempted)
            row['steps'] += 1
            _require(b.committed(0) and b.actions(0) == ['wait'] and b.front(1).uid == TARGET['uid']
                     and before == (owner.pp[sid], owner.uses[sid]), '补位锁招或扣次时机错误')
        # 2190[1/2] modifies the carried soul; there is no action to reproduce.
        if uid == 4657 and soul == 1859 and sid in (28764, 37429):
            from pvp.soul_arrivals import passive
            _require(passive(owner, sid) and not row['legal'] and owner.pp[sid] == 0
                     and not b.free_pp(owner, sid), '日月轮携带条件或零 PP 错误')
            row['unavailable'] = '日月轮仅供携带，不能主动出招'
            row['carry_only'] = True
        elif foe not in b.actions(1):
            # A legitimate opening drain (e.g. 1499) can wipe the *control*
            # move. Do not invent PP, substitute a different move or let a
            # missing template/other invalid command pass as a successful test.
            target = b.front(1)
            drained = any(p['target']['side'] == 1 and p['target']['slot'] == target.slot
                          and p['move'] == foe and p['before'] > 0 and p['after'] == 0
                          for p in game.opening_trace['pp'])
            _require(not prep and row['legal'] and not b.done and target.hp and drained
                     and target.pp.get(foe) == 0 and not b.free_pp(target, foe),
                     '目标回合对阵条件不符')
            row['unavailable'] = '对手指定招式在首轮选招前被清空 PP'
            row['opponent_drained'] = True
        elif row['legal']:
            _observe(game, sid, foe, attempted, row)
            row['steps'] += 1
        else:
            # 987 starts with 自然祝福, not the zero-PP waiver 宁界之律.
            _require((uid, soul, sid) == (3711, 987, 38319) and not owner.pp[sid]
                     and not b.free_pp(owner, sid), f'目标招式不可选 {uid}/{soul}/{sid}')
            row['unavailable'] = '旧魂印开局无免耗，目标招式 PP 为零'
        stage = 'replay'
        row['digest'] = _replay(game)
        row['replay_ok'] = True
    except Exception as exc:
        row['failure'] = _failure(stage, exc, setup, attempted)
    return row


def _teams(control, rng, view):
    if control:
        # One deterministic low-HP lead to exercise replacement without
        # changing any state after battle creation.
        return ([dict(uid=2724, moves=TARGET['moves'], panel={'hp': 1}), 4358, 3432, 4586, 4422, 3711],
                [4950, 4766, 3896, 4861, 4500, 3437])
    pool = trial.roster()
    selected = roster_ids(view)
    def draw():
        if len(selected) >= 6:
            return rng.sample(sorted(selected), 6)
        # With a single new species, put it first and fill distinct allies from the full roster.
        return sorted(selected) + rng.sample(sorted(pool.keys() - selected), 6 - len(selected))

    return [[dict(uid=u, soul=rng.choice(_souls(pool[u]))) for u in draw()] for _ in range(2)]


def _team_command(b, side, rng, first_case):
    actions = b.actions(side)
    if side in b.pending or b.committed(side):
        return actions[0] if first_case else rng.choice(actions)
    if first_case and b.turn == 1 and not b.pending:
        return (10390, 38567)[side]
    switches = [a for a in actions if str(a).startswith('switch:')]
    if switches and (b.turn == 2 or rng.randrange(10) == 0):
        return rng.choice(switches)
    bags = [a for a in actions if a in items.COMMANDS]
    if bags and (first_case or b.turn % 3 == 0):
        return bags[0] if first_case else rng.choice(bags)
    return rng.choice([a for a in actions if type(a) is int] or actions)


def team_game(index, *, seed=17, rules_version=CURRENT_RULES, steps=24, with_items=False, view='all'):
    """A separate deterministic selector never draws from the battle RNG."""
    seed += index
    rng = random.Random(seed)
    control = index == 0 and view == 'all'
    left, right = _teams(control, rng, view)
    setup = dict(left=left, right=right, seed=seed, experimental=True, rules_version=rules_version)
    if with_items:
        setup['inventory'] = items.practice_inventory()
    attempted, stage = [], 'setup'
    row = dict(kind='team', index=index, seed=seed, rules_version=rules_version,
               step_limit=steps, with_items=with_items,
               steps=0, switches=0, replacements=0, auto_replacements=0, items=Counter(),
               casts=0, prevented=0, replay_ok=False, failure=None)
    try:
        game = Match(**setup)
        b = game.battle
        _check(b, game.opening_trace)
        stage = 'step'
        locked = {}
        while not b.done and row['steps'] < steps:
            commands = [_team_command(b, s, rng, control) for s in (0, 1)]
            pending = b.pending
            # A blind switch is locked before the replacement is revealed.
            # Its entry can make the switch illegal. Only that cancellation
            # is allowed to skip entry. Legal switches must still be observed.
            cancelled = {s for s, cmd in locked.items() if not pending
                         and str(cmd).startswith('switch:') and b.committed(s)
                         and cmd not in b._regular_actions(s)}
            entries = [[u.entries for u in team] for team in b.teams]
            before = [items.remaining(b, side) for side in (0, 1)]
            trace = _play(game, commands, attempted)
            row['steps'] += 1
            row['auto_replacements'] += sum(x['phase'] == '自动补位' and 'hook' not in x
                                             for x in trace['timeline'])
            for side, command in enumerate(commands):
                if pending and side not in pending and b.blind_replacement:
                    if b.committed(side):
                        locked.setdefault(side, command)
                    else:
                        locked.pop(side, None)
                    command = 'wait'
                elif not pending:
                    command = locked.pop(side, command)
                else:
                    locked.pop(side, None)
                if str(command).startswith('switch:'):
                    slot = int(command[7:])
                    entered = b.teams[side][slot].entries > entries[side][slot]
                    if side in cancelled:
                        _require(not entered, '补位封锁的切换仍然执行')
                        row['prevented'] += 1
                    else:
                        _require(entered, '切换后未实际登场')
                        row['replacements' if pending else 'switches'] += 1
                if type(command) is int:
                    used = any(p['target']['side'] == side and p['move'] == command and p['reason'] == '出招'
                               for p in trace['pp'])
                    row['casts' if used else 'prevented'] += 1
                after = items.remaining(b, side)
                for ident, quantity in before[side].items():
                    # A reversal is another rule for the same item. Only
                    # the stock debit has a remaining quantity (items.use).
                    debits = [r['remaining'] for r in trace['rules']
                              if r.get('item_id') == ident and r['source']['side'] == side
                              and r['triggered'] and 'remaining' in r]
                    spent = len(debits)
                    _require(quantity - after[ident] == spent <= int(items.COMMANDS.get(command) == ident)
                             and (not spent or debits[0] == after[ident]),
                             f'道具流水不符 {side}/{ident}')
                    if spent:
                        row['items'][str(ident)] += spent
        row['finished'] = b.done
        row['pending'] = list(b.pending)
        stage = 'replay'
        row['digest'] = _replay(game)
        row['replay_ok'] = True
    except Exception as exc:
        row['failure'] = _failure(stage, exc, setup, attempted)
    return row


def _repeat(run, repeat):
    row = run()
    for i in range(1, repeat):
        if row['failure']:
            break
        again = run()
        if again != row:
            if again['failure']:
                row = again
            else:
                row['failure'] = dict(stage='repeat', message='同配置重复执行结果不一致',
                                      first=row.get('digest'), next=again.get('digest'))
            row['failure']['run'] = i+1
            break
    return row


def _totals(rows):
    counts = dict(cases=len(rows), steps=sum(r['steps'] for r in rows),
                  failed=sum(r['failure'] is not None for r in rows))
    counts.update({key: sum(r[key] for r in rows) for key in FLAGS})
    counts.update(unavailable=sum('unavailable' in r for r in rows),
                  opponent_drained=sum(bool(r.get('opponent_drained')) for r in rows),
                  carry_only=sum(bool(r.get('carry_only')) for r in rows),
                  executed_replayed=sum(r['replay_ok'] and r['executed'] for r in rows),
                  successful_without_skips=sum(r['successful'] and not r['skipped'] for r in rows),
                  pairs_with_skips=len({(r['uid'], r['skill']) for r in rows if r['skipped']}),
                  with_skips=sum(bool(r['skipped']) for r in rows),
                  skipped_clauses=sum(len(r['skipped']) for r in rows))
    return counts


def _summary(args, candidates, probes, teams):
    pool = trial.roster()
    partial = trial_souls.partial_for(args.rules_version)
    activated = {(r['uid'], r['soul'], r['skill']) for r in probes if r['executed']}
    defaults = [r for r in probes if r['soul'] == _souls(pool[r['uid']])[-1]]
    triggered = {(r['skill'], eid) for r in probes for eid in r['triggered']}
    status = Counter('standard' if uid in catalog.DEFAULT else
                     'partial' if s['id'] in partial and partial[s['id']].owner == uid else 'unimplemented'
                     for uid, p in pool.items() for s in p['souls'])
    totals = _totals(probes)
    totals.update(by_opponent={str(m): _totals([r for r in probes if r['foe'] == m])
                               for m in COMMANDS if args.foe in (None, m)},
                  actually_used=_counts(activated), default_souls=_totals(defaults),
                  traced_skill_effects=len(triggered))
    team_counts = {k: sum(r[k] for r in teams) for k in
                   ('steps', 'switches', 'replacements', 'auto_replacements',
                    'casts', 'prevented', 'replay_ok')}
    team_counts.update(cases=len(teams), failed=sum(r['failure'] is not None for r in teams),
                       items=dict(sum((r['items'] for r in teams), Counter())))
    failed = [r for r in probes + teams if r['failure']]
    return dict(experimental=True, rules_version=args.rules_version, seed=args.seed, roster=args.roster,
                seerapi=trial.source_versions(), repeat=args.repeat, catalog=_counts(combinations()),
                soul_status=dict(status), selected=_counts(candidates), probes=totals, teams=team_counts,
                unavailable=[r for r in probes if 'unavailable' in r], failed=len(failed),
                first_failure=failed[0] if failed else None)


def _line(file, row):
    if file:
        file.write(json.dumps(row, ensure_ascii=False, allow_nan=False, sort_keys=True) + '\n')


def main(argv=None):
    parser = argparse.ArgumentParser(description='离线逐招演练与复算。仅限试验，不用于训练或正式评测。')
    parser.add_argument('--roster', choices=VIEWS, default='all', help='限定逐招持有者和整队演练名单')
    parser.add_argument('--smoke', action='store_true', help='只演练代表性组合')
    parser.add_argument('--default-only', action='store_true', help='只用默认魂印，复现历史口径')
    parser.add_argument('--uid', type=int, help='只测某精灵')
    parser.add_argument('--soul', type=int, help='只测某魂印')
    parser.add_argument('--skill', type=int, help='只测某技能')
    parser.add_argument('--foe', type=int, choices=COMMANDS, help='仅指定一种对手招式')
    parser.add_argument('--seed', type=int, default=17)
    parser.add_argument('--rules-version', type=int, default=CURRENT_RULES, choices=range(1, CURRENT_RULES+1))
    parser.add_argument('--teams', type=int, default=0, help='额外演练的 6v6 局数')
    parser.add_argument('--teams-only', action='store_true', help='仅演练 6v6')
    parser.add_argument('--steps', type=int, default=24, help='每局 6v6 最多决策步数，含补位')
    parser.add_argument('--items', action='store_true', help='在 6v6 中启用每方四药各一份')
    parser.add_argument('--repeat', type=int, default=1, help='相同配置重复演练并比较完整记录')
    parser.add_argument('--json', action='store_true', help='输出 JSON 汇总')
    parser.add_argument('--details', type=Path, help='所有案例 JSONL，须为新文件')
    parser.add_argument('--failures', type=Path, help='仅异常案例 JSONL，须为新文件')
    args = parser.parse_args(argv)
    if args.items and args.rules_version < 5:
        parser.error('用药需要规则 5 或以上')
    if args.steps < 1 or args.repeat < 1 or args.teams < 0:
        parser.error('步数、重复次数应为正整数，局数不能为负')
    if args.teams_only or args.items:
        args.teams = args.teams or 1
    eligible = roster_ids(args.roster)
    selected = [] if args.teams_only else [
        (u, s, m) for u, s, m in combinations(default_only=args.default_only)
        if u in eligible and args.uid in (None, u) and args.soul in (None, s) and args.skill in (None, m)
        and (not args.smoke or (u, m) in SMOKE)]
    if not selected and not args.teams_only:
        parser.error('未找到对应精灵、魂印和招式，请检查筛选条件')
    probes, teams = [], []
    with ExitStack() as stack:
        try:
            details, failures = [stack.enter_context(p.open('x', encoding='utf8')) if p else None
                                 for p in (args.details, args.failures)]
        except OSError as exc:
            parser.error(str(exc))

        def collect(run, rows):
            row = _repeat(run, args.repeat)
            rows.append(row)
            _line(details, row)
            if row['failure']:
                _line(failures, row)

        for uid, soul, sid in selected:
            for foe in COMMANDS:
                if args.foe in (None, foe):
                    collect(lambda: probe(uid, soul, sid, foe, rules_version=args.rules_version,
                                          seed=args.seed), probes)
        for index in range(args.teams):
            collect(lambda: team_game(index, seed=args.seed, rules_version=args.rules_version,
                                       steps=args.steps, with_items=args.items, view=args.roster), teams)

    report = _summary(args, selected, probes, teams)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, allow_nan=False, sort_keys=True))
    else:
        c, p, t = report['selected'], report['probes'], report['teams']
        print(f"试验规则 {args.rules_version}，{c['pets']} 只 / {c['souls']} 魂印 / {c['skills']} 招，"
              f"{c['pairs']} 个精灵招式对，{c['combinations']} 种候选配置。")
        print(f"逐招 {p['cases']} 场，登场 {p['entered']}，合法 {p['legal']}，实出 {p['executed']}，"
              f"正常执行 {p['successful']}，未出手 {p['prevented']}，无效 {p['invalid']}，"
              f"被抵挡 {p['blocked']}，未命中 {p['missed']}，命中效果受抑制 {p['hit_muted']}，"
              f"有跳过项 {p['with_skips']}，其中全部词条跳过 {p['all_skipped']}，"
              f"实出并复算一致 {p['executed_replayed']}。")
        for r in report['unavailable']:
            print(f"不可选 {r['uid']}/{r['soul']}/{r['skill']} 对 {r['foe']}，{r['unavailable']}。")
        if teams:
            print(f"6v6 共 {t['cases']} 局 {t['steps']} 步，切换 {t['switches']}，决策补位 {t['replacements']}，"
                  f"用药 {sum(t['items'].values())} 次，复算一致 {t['replay_ok']} 局。")
        print(f"每例运行 {args.repeat} 次，异常 {report['failed']} 例。结果不用于训练或正式评测。")
        if report['first_failure']:
            print(json.dumps(report['first_failure'], ensure_ascii=False))
    return int(bool(report['failed']))


if __name__ == '__main__':
    raise SystemExit(main())
