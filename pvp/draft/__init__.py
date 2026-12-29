"""Visible-information BP for the local simulator. See docs/BP.md."""
from dataclasses import dataclass
import json

from .. import catalog, terms
from .rules import DraftState, SEASON, parse_ids, restrictions
from .scoring import Suggestion, rank

__all__ = ['DraftState', 'DraftResult', 'Suggestion', 'SEASON', 'parse_ids', 'recommend']


@dataclass(frozen=True)
class DraftResult:
    experimental: bool
    season: str | None
    rank_date: str
    bans: tuple[Suggestion, ...]
    leads: tuple[Suggestion, ...]
    picks: tuple[Suggestion, ...]
    completion: tuple[Suggestion, ...]
    team: tuple[int, ...]
    complete: bool
    warnings: tuple[str, ...]


def recommend(state: DraftState, *, limit=5) -> DraftResult:
    """Rank independent alternatives, then greedily refill without applying any suggested ban."""
    if type(limit) is not int or limit < 1:
        raise ValueError('展示条数应为正整数。')
    pool = catalog.data(experimental=state.experimental)
    rules = restrictions(state.season)
    ours, theirs = state.ours, state.theirs
    available = set(pool if state.available is None else state.available).difference(state.banned)
    shown = set(pool if state.revealed is None else state.revealed).difference(state.banned)
    if not state.allow_mirror:
        available.difference_update(theirs)
        shown.difference_update(ours)
    free = rules.eligible(ours, available)
    opposing = rules.eligible(theirs, shown)
    notes = [rules.description]
    for side, requested, pool_ids, eligible, locked in (
            ('我方候选', state.available, available, free, ours),
            ('对方展示', state.revealed, shown, opposing, theirs)):
        if requested is not None:
            excluded = pool_ids.difference(eligible, locked)
            for cap, group in rules.groups:
                if blocked := sorted(excluded.intersection(group)):
                    notes.append(f'{side}受赛季同组上限 {cap} 限制，已排除 {blocked}。')
    if len(ours) == state.team_size:
        free.clear()
    if len(theirs) == state.team_size:
        opposing.clear()

    if state.experimental:
        notes.append('241 只试验池含未实现技能与魂印，不用于正式评测。缺少赛季总榜名次的单项不加分。')
    notes.append(('允许双方同名' if state.allow_mirror else '双方共用候选池，同名互斥')
                 + '。已禁对双方生效，不假定禁选轮次。')
    if state.revealed is None and opposing:
        notes.append('未填对方展示，禁用仅列全池关注对象，不推断对方持有。')
    if not theirs and not opposing:
        notes.append('对方没有可比较的目标，首发仅看双榜与基础先制，补人仅看双榜。')
    elif not theirs:
        source = '对方展示的可选项' if state.revealed is not None else '池内可选项'
        notes.append(f'对方未锁定，首发与补人按{source}等权比较。')
    if not ours and free:
        notes.append('我方未锁定，首发从可选中排，禁用威胁按我方可选项等权比较。')
    elif not ours:
        notes.append('我方没有可比较的目标，禁用仅看双榜。')

    # A global ban cannot touch either locked team, even in mirror mode.
    bannable = opposing.difference(ours)
    needed = state.team_size - len(ours)
    capacity = rules.capacity(ours, free)
    protected = {uid for uid in bannable & free
                 if rules.capacity(ours, free - {uid}) < min(needed, capacity)}
    if protected:
        notes.append(f'为保留我方可补人数，已排除 {len(protected)} 个关键禁用候选。')
    if not bannable - protected:
        notes.append('无可禁候选。')
    options = dict(experimental=state.experimental, allow_mirror=state.allow_mirror, limit=limit)
    bans = rank('ban', bannable - protected, ours or free, (), **options)
    leads = rank('lead', ours or free, theirs or opposing, (), **options)

    team = ours
    completion = []
    picks = ()
    while len(team) < state.team_size and free:
        rows = rank('pick', free, theirs or opposing, team, **options)
        if not completion:
            picks = rows
        choice = rows[0]
        completion.append(choice)
        team += (choice.uid,)
        free = rules.eligible(team, free)
        if not state.allow_mirror:
            opposing.discard(choice.uid)
    complete = len(team) == state.team_size
    if not complete:
        notes.append(f'我方候选不足，只能组成 {len(team)}/{state.team_size} 只，未补入池外精灵。')
    rank_date = json.loads((terms.ROOT / 'summary.json').read_text(encoding='utf8'))['date']
    notes.append(f'依据 {rank_date} 全段位竞技赛季总榜与默认正威力攻击的静态系别倍率。'
                 '不计实际配招、面板、魂印或招式特效，分数不代表胜率。')
    notes.append('禁用、首发、补人各自独立。补齐只逐步加入我方首选，未执行建议的禁用。')
    return DraftResult(state.experimental, state.season if rules.groups else None, rank_date,
                       bans, leads, picks, tuple(completion), team, complete, tuple(notes))
