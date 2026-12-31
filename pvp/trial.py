"""Opt-in peak roster. No patching the standard registry, learnsets or soul hooks."""
from functools import lru_cache
import json

from . import catalog, terms, trial_effects, trial_souls
from .state import CURRENT_RULES


def source_versions():
    # Trial data schema. The resolver version is stored in setup.rules_version.
    return {**terms.source_versions(), **terms.trial_table()['resource_hash'], 'trial_rules': 1,
            'supplement': terms.supplement()['resource_hash'].copy()}


def _preset(entries, advanced):
    """Role labels first. For missing labels use priority, status and finishing moves.

    The resulting four regular slots are editable suggestions, not frequency data.
    Never substitute an ordinary skill for a missing fifth.
    """
    available = [m for m in entries if advanced or not m['advanced']]
    fifths = [m for m in available if m['fifth']]
    choices = [m for m in available if not m['fifth']]
    if len(choices) < 4:
        raise ValueError('试验配招缺少普通技能')
    selected = []
    for role in ('先手', '防御', '强化', '制敌'):
        candidates = [m for m in choices if m['role'] == role]
        if not candidates:
            unlabeled = [m for m in choices if m['role'] in (None, '追加')]
            candidates = [m for m in unlabeled if (m['kind'] == '属性攻击') == (role in ('防御', '强化'))]
        if role == '制敌':
            key = lambda m: (m['power'], m['index'])
        elif role == '先手':
            key = lambda m: (m['priority'], m['advanced'], m['special'], m['power'], m['index'])
        else:
            key = lambda m: (m['advanced'], m['index'])
        chosen = max(candidates or choices, key=key)
        selected.append(chosen['id'])
        choices.remove(chosen)
    if fifths:
        selected.append((fifths[-1] if advanced else fifths[0])['id'])
    # 龙琰's five chart labels all point to non-damaging moves. The trial
    # cannot rely on its unimplemented mechanics for a way to deal damage.
    attacks = [m for m in available if m['kind'] != '属性攻击' and m['power'] > 0]
    if not any(m['id'] in selected for m in attacks):
        regular = [m for m in attacks if not m['fifth']]
        if regular:
            selected[3] = max(regular, key=lambda m: m['power'])['id']
    return tuple(selected)


def _expanded_rows():
    names, _ = terms._names()
    for key, p in terms.expansion()['pets'].items():
        souls = [dict(id=sid, name='进阶魂印' if sid == p.get('advanced_soul') else '魂印',
                      effect_id=terms.references()['souls'][str(sid)][0]) for sid in p['souls']]
        skills = [dict(id=sid, name=names[sid]) for sid, *_ in p['moves']]
        # These additions have no all-tier ranking in the pinned two-list chart.
        ranks = {k: dict(appearance_rank=None, ban_rank=None, appearances=None, bans=None)
                 for k in ('season', 'month')}
        yield dict(id=int(key), name=p['name'], skills=skills, souls=souls, ranks=ranks,
                   base_total=sum(p['stats']), total=sum(p.get('advanced', p['stats'])))


@lru_cache(None)
def _archived_bird():
    """Rebuild the old four-slot profile from shared move data outside the active roster."""
    ids = (10001, 20002, 10008, 10009, 20015, 10057, 10036, 20016, 10037, 10038, 10033, 20017, 10039)
    names, _ = terms._names()
    moves = [dict(id=s, index=i, name=names[s], role=None, fifth=False, advanced=False, special=False)
             for i, s in enumerate(ids)]
    row = dict(id=int(catalog._ArchivedId.BIRD), name='波克尔', element='飞行', souls=[], skills=moves,
               stats=dict(zip(catalog.NAMES.values(), (120, 70, 50, 55, 100, 85))),
               bonus=dict.fromkeys(catalog.NAMES.values(), 0),
               trial_presets=((10008, 20017, 20016, 10039),) * 2)
    panels = {**terms.combat()['skills'], **{k: v[1:] for k, v in terms.trial_table()['skills'].items()}}
    catalog.apply_panels(row, panels)
    return row


@lru_cache(None)
def roster():
    table = terms.trial_table()
    refs = terms.references()
    standard = catalog.data()
    panels = {**terms.combat()['skills'], **{k: v[1:] for k, v in table['skills'].items()}}
    rows = {}
    chart = json.loads((terms.ROOT / 'facts.json').read_text(encoding='utf8'))
    for row in (*chart, *_expanded_rows()):
        uid = row['id']
        if uid in standard:
            rows[uid] = standard[uid]
            continue
        p = table['pets'][str(uid)]
        row['element'] = catalog._TYPES[str(p['element'])]
        row['stats'] = dict(zip(catalog.NAMES.values(), p['stats'], strict=True))
        row['bonus'] = {k: n-row['stats'][k] for k, n in
                        zip(catalog.NAMES.values(), p.get('advanced', p['stats']), strict=True)}
        soul_ids = {s['id']: s for s in row['souls']}
        if (set(p['souls']) != set(soul_ids) or any(
                refs['souls'][str(sid)][0] != mark['effect_id'] for sid, mark in soul_ids.items())):
            raise ValueError(f'试验池 {uid} 的魂印归属或 EID 不符')
        row['souls'] = sorted(soul_ids.values(), key=lambda s: s['id'] == p.get('advanced_soul'))
        raw = {m['id']:m for m in row['skills']}
        row['skills'] = []
        for index, (sid, fifth, advanced, special) in enumerate(p['moves']):
            if str(sid) in refs['conflicts']:
                raise ValueError(f'试验池不得启用来源冲突技能 {sid}')
            m = dict(raw[sid]) if sid in raw else dict(id=sid, name=table['skills'][str(sid)][0])
            role = m.get('role')
            if fifth:
                role = '追加第五' if advanced or special else '第五'
            elif role and '第五' in role:
                role = None
            m.update(role=role, fifth=fifth, advanced=advanced, special=special, index=index)
            row['skills'].append(m)
        catalog.apply_panels(row, panels)
        row['trial_presets'] = tuple(_preset(row['skills'], advanced) for advanced in (False, True))
        if uid == 3488:
            # 黄泉妖偈 2545 + 幽冥鬼甲 -> 幽迹之秘 (545) -> 瑰·伏心命朽.
            row['trial_presets'] = tuple(
                (31388, 29402, 25415, 31390, 38463) if bar[-1] == 38463 else bar
                for bar in row['trial_presets'])
        rows[uid] = row
    if set(map(str, rows)) != set(table['pets']) or len(rows) != len(chart) + len(terms.expansion()['pets']):
        raise ValueError('试验池与双榜及扩展名单不一致')
    return rows


@lru_cache(None)
def missing(uid, sid, *, rules_version=CURRENT_RULES):
    if uid in catalog.DEFAULT:
        return ()
    refs = terms.references()
    rows = refs['skills'][str(sid)]
    flags = trial_effects.covered(sid, rules_version=rules_version)
    skipped = [str(eid) for (eid, _), ok in zip(rows, flags, strict=True) if not ok]
    hidden = refs['hidden'].get(str(sid))
    if hidden is not None and not trial_effects.hidden_covered(sid, rules_version=rules_version):
        skipped.append(f'隐藏{hidden}')
    return tuple(skipped)


def skill_note(uid, sid, *, rules_version=CURRENT_RULES):
    skipped = missing(uid, sid, rules_version=rules_version)
    return '未实现 ' + '、'.join(skipped) if skipped else ''


def skill_detail(uid, sid, *, rules_version=CURRENT_RULES):
    """One line per skipped occurrence, even when an effect ID repeats."""
    if not missing(uid, sid, rules_version=rules_version):
        return ''
    refs = terms.references()
    hints = terms.trial_table().get('hints', {}).get(str(sid), ())
    lines = ['试验版未实现项 · 相关词仅供查找']
    flags = trial_effects.covered(sid, rules_version=rules_version)
    for i, ((eid, _), ok) in enumerate(zip(refs['skills'][str(sid)], flags, strict=True)):
        if not ok:
            label = hints[i] if i < len(hints) and hints[i] else terms.tag_label(eid)
            lines.append(f'第 {i+1} 条 · {eid}  {label}')
    if str(sid) in refs['hidden'] and not trial_effects.hidden_covered(sid, rules_version=rules_version):
        lines.append(f"隐藏效果 {refs['hidden'][str(sid)]}")
    return '\n'.join(lines)


def soul_note(uid, soul, *, rules_version=CURRENT_RULES):
    if uid in catalog.DEFAULT:
        return ''
    if soul is None:
        return '无魂印'
    mark = trial_souls.partial_for(rules_version).get(soul)
    if mark and uid == mark.owner:
        suffix = '' if rules_version >= 10 and mark.missing.endswith('待核') else '未实现'
        return f'魂印 {soul} 部分接入，{mark.missing}{suffix}'
    return f'魂印 {soul} 未实现'
