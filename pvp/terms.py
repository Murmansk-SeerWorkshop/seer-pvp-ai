"""Pinned SeerAPI inputs. Only explicitly bound effects supply simulation parameters."""
from functools import lru_cache
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / 'data/roster' / 'ranked120'


@lru_cache(None)
def supplement():
    return json.loads((ROOT.parent / 'supplement.json').read_text(encoding='utf8'))


@lru_cache(None)
def expansion(*, original=False):
    """Apply only disjoint additions. Both December snapshots can still be rebuilt."""
    table = json.loads((ROOT.parent / 'expansion.json').read_text(encoding='utf8'))
    if not original:
        update = supplement()
        for key in ('pets', 'skills', 'effects', 'souls', 'hidden', 'hints'):
            _append(table[key], update[key], key)
        _merge_tags(table, update)
    return table


def _append(target, extra, kind):
    if target.keys() & extra.keys():
        raise ValueError(f'扩展精灵池的{kind}与原表冲突')
    target.update(extra)


@lru_cache(None)
def references(*, original=False):
    refs = json.loads((ROOT / 'effect_refs.json').read_text(encoding='utf8'))
    extra = expansion(original=original)
    if (any(extra['resource_hash'].get(k) != v for k, v in refs['resource_hash'].items())
            or extra['effects'].keys() != extra['skills'].keys()
            or extra['skills'].keys() & refs['conflicts'].keys()):
        raise ValueError('扩展精灵池的技能、效果或魂印版本不一致')
    _append(refs['skills'], extra['effects'], '技能效果')
    _append(refs['souls'], extra['souls'], '魂印')
    _append(refs['hidden'], extra['hidden'], '隐藏效果')
    return refs


@lru_cache(None)
def combat():
    table = json.loads((ROOT / 'combat.json').read_text(encoding='utf8'))
    refs = references()
    if table['resource_hash']['skill'] != refs['resource_hash']['skill']:
        raise ValueError('SeerAPI 技能面板和效果参数来自不同版本，不能混用')
    if table['skills'].keys() & refs['conflicts'].keys() or table['skills'].keys() - refs['skills'].keys():
        raise ValueError('战斗表含未核对的技能编号')
    elements = table['elements']
    if (elements.keys() != table['relations'].keys() or len(set(elements.values())) != len(elements)
            or any(len(row) != len(elements) or not set(row) <= {0, .5, 1, 2}
                   for row in table['relations'].values())):
        raise ValueError('SeerAPI 单系克制表不完整或含未知倍率')
    return table


def status_name(code):
    try:
        return combat()['statuses'][str(code)]
    except KeyError as exc:
        raise ValueError(f'SeerAPI 异常状态编号 {code} 未收录') from exc


def source_versions():
    return {**combat()['resource_hash'], **references()['resource_hash']}


@lru_cache(None)
def _triggers():
    tags = combat()['effect_tags']
    result = {eid: tag for tag, ids in tags.items() for eid in ids}
    expected = {eid for sid in combat()['skills'] for eid, _ in references()['skills'][sid]}
    if result.keys() != expected or len(result) != sum(map(len, tags.values())):
        raise ValueError('SeerAPI 技能效果标签缺失或重复')
    return result


def trigger_tag(eid):
    known = _triggers()
    return known[eid] if eid in known else _trial_tags()[eid]


def tag_label(eid):
    return {'iconHit':'命中', 'iconInherent':'固有', 'iconComp':'复合', 'unmarked':'未标注'}[trigger_tag(eid)]


@lru_cache(None)
def trial_table(*, ranked_only=False):
    table = json.loads((ROOT / 'trial.json').read_text(encoding='utf8'))
    if any(table['resource_hash'].get(k) != v for k, v in references()['resource_hash'].items()):
        raise ValueError('试验池的 SeerAPI 技能或魂印版本不一致')
    if ranked_only:
        return table
    extra = expansion()
    if table['resource_hash'] != extra['resource_hash']:
        raise ValueError('扩展精灵池与双榜资料的 SeerAPI 版本不一致')
    for key in ('pets', 'skills', 'hints'):
        _append(table[key], extra[key], key)
    _merge_tags(table, extra)
    return table


def _merge_tags(table, extra):
    tags = {eid: tag for tag, ids in table['effect_tags'].items() for eid in ids}
    for tag, ids in extra['effect_tags'].items():
        for eid in ids:
            if tags.setdefault(eid, tag) != tag:
                raise ValueError(f'技能效果 {eid} 的触发标签与原表冲突')
        table['effect_tags'][tag] = sorted(set(table['effect_tags'][tag]).union(ids))


@lru_cache(None)
def _trial_tags():
    tags = trial_table()['effect_tags']
    return {eid: tag for tag, ids in tags.items() for eid in ids}


def _skill_binding(sid):
    from .skill_terms import COVERAGE, DAMAGE, SPECIAL
    from .peak_terms import is_reviewed
    if str(sid) not in combat()['skills']:
        if str(sid) in trial_table()['skills']:
            return '试验池使用 SeerAPI 面板。下列未实现项不参与结算。'
        return '仅图鉴索引，当前模拟器未接入。'
    if is_reviewed(sid):
        rows = references()['skills'][str(sid)]
        n = sum(bool(args) for _, args in rows)
        parts = ([f'{n} 条效果读取词条参数'] if n else [])
        if len(rows) > n:
            parts.append(f'{len(rows)-n} 条无参效果核对编号与标签')
        source = '，'.join(parts) + '，本地脚本处理触发与结算'
    elif sid in COVERAGE:
        source = '共享效果按词条编译（' + '、'.join(map(str, COVERAGE[sid])) + '）'
    elif sid in DAMAGE:
        source = '增伤读取词条参数（' + '、'.join(map(str, DAMAGE[sid])) + '），其他效果按本地脚本处理'
    elif sid in SPECIAL:
        params = [str(eid) for eid, args in references()['skills'][str(sid)] if args]
        source = ('专属脚本读取词条参数（' + '、'.join(params) + '）' if params else
                  '校验无参效果编号，执行逻辑来自本地脚本')
    else:
        source = '效果由本地脚本处理'
    return f'模拟器采用 SeerAPI 面板，{source}。'


def _soul_binding(soul, rules_version):
    uses = {410: '反击保命与回血', 622: '星皇之怒、星皇之赐及开局星皇之佑',
            638: '上次受击附伤和复活增威时长', 728: '禁强、恢复、抵挡概率与减伤',
            748: '减伤、残血先制、增伤、吸血与弹控', 832: '护盾、伤害提升与恢复上限',
            879: '克制上限、抗性、受击阈值和祝福回血', 909: '限伤与后继护盾护罩',
            959: '先后手增减伤、睡眠与先制', 987: '自然祝福获得与消耗',
            1061: '驱逐、辛分担与闪避等', 1578: '限伤与下回合先制',
            1639: '护盾、疲惫概率、减伤、回气与恢复', 1825: '攻击伤害上限',
            1967: '武道恢复、附伤与增伤'}
    if soul in uses:
        return f'模拟器采用 EID 参数计算{uses[soul]}，触发时机由本地脚本控制。'
    from .peak_terms import SOULS
    if soul in SOULS:
        return 'EID 已核对。参数未提供具体结算规则，按魂印说明和术语由本地脚本处理。'
    from .trial_souls import partial_for
    mark = partial_for(rules_version).get(soul)
    if mark:
        return (f'试验池部分接入。{mark.active}。{mark.missing}未实现。'
                '攻击后分支暂按攻击伤害大于零才判断，零伤、溢出治疗及与其他效果的先后顺序待实战核实。')
    return '仅试验池可选，魂印效果未实现，不参与结算。'


def _args(kind, uid, effect_id, arity, rows):
    description = f'{kind} {uid} / 效果 {effect_id}'
    if (any(type(i) is not int or i <= 0 for i in (uid, effect_id))
            or type(arity) is not int or arity < 0):
        raise ValueError(f'{description} 编号或参数个数无效')
    if not isinstance(rows, list) or not all(
            isinstance(row, list) and len(row) == 2 and type(row[0]) is int for row in rows):
        raise ValueError(f'{description} 缺失或记录格式错误')
    matches = [args for eid, args in rows if eid == effect_id]
    if len(matches) != 1:
        raise ValueError(f'{description} 需要唯一匹配，实际有 {len(matches)} 条')
    args = matches[0]
    if not isinstance(args, list) or len(args) != arity or any(type(x) is not int for x in args):
        raise ValueError(f'{description} 需要 {arity} 个整数参数，实际为 {args!r}')
    return tuple(args)


def skill_args(sid: int, effect_id: int, arity: int) -> tuple[int, ...]:
    refs = references()
    if str(sid) in refs['conflicts']:
        raise ValueError(f'技能 {sid} 存在来源冲突，禁止自动套用效果')
    return _args('技能', sid, effect_id, arity, refs['skills'].get(str(sid)))


def soul_args(soul: int, eid: int, arity: int) -> tuple[int, ...]:
    row = references()['souls'].get(str(soul))
    return _args('魂印', soul, eid, arity, [row])


@lru_cache(None)
def _names():
    from .catalog import data
    path = Path(__file__).resolve().parents[1] / 'data/roster' / 'ranked120' / 'facts.json'
    rows = json.loads(path.read_text(encoding='utf8')) + list(data().values())
    skills = {s['id']:s['name'] for row in rows for s in row['skills']}
    skills.update({int(sid): panel[0] for sid, panel in trial_table()['skills'].items()})
    souls = {s['id']:row['name'] for row in rows for s in row['souls']}
    souls.update({sid: p['name'] for p in expansion()['pets'].values() for sid in p['souls']})
    return skills, souls


@lru_cache(None)
def _shared_with_trial():
    from .catalog import DEFAULT
    return {mid for key, p in trial_table()['pets'].items() if int(key) not in DEFAULT
            for mid, *_ in p['moves'] if str(mid) in combat()['skills']}


def explain(kind, uid, *, rules_version=None):
    if rules_version is None:
        from .state import CURRENT_RULES
        rules_version = CURRENT_RULES
    if type(uid) is not int or uid <= 0:
        raise ValueError('词条查询需要正整数编号。')
    refs = references()
    skills, souls = _names()
    api = 'https://api.seerapi.com/v1/'
    lines = [f"SeerAPI 社区数据 · {refs['retrieved']} · 收录不代表已实现，执行顺序须实战核对。"]
    if kind == 'glossary':
        lines.append(f'术语释义链接  {api}glossary_entry/{uid}')
    elif kind == 'skill' and str(uid) in refs['skills']:
        conflict = refs['conflicts'].get(str(uid))
        if conflict:
            lines += [f'编号 {uid} 存在来源冲突，暂不合并。',
                      f"SeerAPI  {conflict['source_name']}  {api}skill/{uid}",
                      f"本地图鉴  {conflict['local_name']}  效果 {conflict['local_effects']}",
                      f'https://wiki.biligame.com/seer/技能:{uid}']
            return '\n'.join(lines)
        lines.append(f'技能 {uid}  {skills[uid]}  {api}skill/{uid}')
        lines.append(_skill_binding(uid))
        if uid == 38567:
            lines.append('玩家确认 · 首次登场先手增伤 200%，每次再登场少 25 个百分点，最低 100%。钺主位另算。')
        if uid in (38018, 37353):
            lines.append('术语 310 · 直接转化原异常，不响应附加和受到。未写明持续时间时暂按 1 回合。')
        if uid in (29466, 36141):
            lines.append('待实战核对 · 星火压制静默时，暂按无伤害且命中效果失效处理，不单独触发整招无效的补偿。')
        effects = refs['skills'][str(uid)]
        trial_only = str(uid) in trial_table()['skills']
        trial_move = trial_only or uid in _shared_with_trial()
        hints = trial_table().get('hints', {}).get(str(uid), ())
        if trial_move:
            from .trial_effects import covered
            flags = covered(uid, rules_version=rules_version)
        if not effects:
            lines.append('未列普通效果，不能据此推断技能无效。')
        for i, (effect, args) in enumerate(effects, 1):
            label = ''
            if str(uid) in combat()['skills'] or trial_only:
                label = ' · ' + tag_label(effect)
                if trial_move:
                    label += ' · 新增精灵已接入' if flags[i-1] else ' · 新增精灵未实现'
                    if i <= len(hints) and hints[i-1]:
                        label += ' · 相关词 ' + hints[i-1]
            lines.append(f'{i}. 效果 {effect}{label}  参数 {args}  {api}skill_effect_type/{effect}')
        if str(uid) in refs['hidden']:
            lines.append(f"隐藏效果  {api}skill_hide_effect/{refs['hidden'][str(uid)]}")
    elif kind == 'soul' and str(uid) in refs['souls']:
        eid, args = refs['souls'][str(uid)]
        lines += [f'魂印 {uid}  {souls[uid]}  {api}soulmark/{uid}', f'EID {eid}  参数 {args}  {api}eid_effect/{eid}']
        lines.append(_soul_binding(uid, rules_version))
        if uid == 728:
            lines.append('玩家确认 · 抵挡成功时本招所有攻击段归零，固伤等命中效果仍可触发。')
        if uid == 1878:
            lines.append('术语 277 · 米斯蒂克离场后，有锁时攻击技仍不能附加异常和弱化。')
        if uid == 2072:
            lines.append('术语 487、488 · 宁界之律按普通减伤结算，琼华之庇的额外减伤单独相乘。')
    elif kind == 'effect':
        lines.append(f'技能效果 {uid}  {api}skill_effect_type/{uid}')
        matches = [f'技能 {sid}  {skills[int(sid)]}  参数 {args}' for sid, entries in refs['skills'].items()
                   for effect, args in entries if effect == uid]
        lines.extend(matches or ['当前索引没有包含该效果的技能。'])
    elif kind == 'eid':
        lines.append(f'魂印效果 {uid}  {api}eid_effect/{uid}')
        matches = [f'魂印 {sid}  {souls[int(sid)]}  参数 {args}'
                   for sid, (eid, args) in refs['souls'].items() if eid == uid]
        lines.extend(matches or ['当前索引没有包含该 EID 的魂印。'])
    else:
        raise ValueError(f'本地索引未收录 {kind} {uid}。')
    return '\n'.join(lines)
