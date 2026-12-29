"""Build the additional trial rows without changing the pinned ranked120 files."""
import argparse
from pathlib import Path

from .import_seerapi_combat import DATA, effect_tags, read, render, resource, skill_values
from .import_seerapi_trial import keywords, stats
from .roster_pool import RESERVE, read_reserve

PIN = '4c7b35c49228fe433658b2287ccb80e8ae56ad65'


def build(root):
    roster = {str(uid): row for uid, row in read_reserve(RESERVE).items()}
    old = read(DATA / 'trial.json')
    refs = read(DATA / 'effect_refs.json')
    base = read(DATA / 'combat.json')
    if not old['pets'].keys() < roster.keys():
        raise ValueError('储备名单必须保留双榜原池')
    hashes = {}
    pets = resource(root, 'pet', hashes, roster.keys() - old['pets'].keys())
    advances = resource(root, 'pet_advance', hashes,
                        {str(p['advance']['id']) for p in pets.values() if p['advance']})
    souls = resource(root, 'soulmark', hashes,
                     {str(s['id']) for p in pets.values() for s in p['soulmark']})
    skills = resource(root, 'skill', hashes,
                      {str(m['skill']['id']) for p in pets.values() for m in p['skill']})
    if hashes != old['resource_hash'] or any(hashes[k] != v for k, v in refs['resource_hash'].items()):
        raise ValueError('扩展池与原试验池的 SeerAPI 数据版本不一致')
    if souls.keys() & refs['souls'].keys() or skills.keys() & refs['conflicts'].keys():
        raise ValueError('出现跨池魂印或来源冲突技能，需复核')
    december = sorted(int(k) for k, row in roster.items() if '12月补充名单' in row['入池依据'].split('、'))
    added = sorted(int(k) for k, row in roster.items() if row['入池依据'] == '12月补充名单')
    if (len(december), len(added), len(roster) - len(added)) != (222, 77, 164) or "12" in roster:
        raise ValueError('12 月补充名单与保留的 164 只名单不一致')
    if not set(added) <= set(map(int, pets)):
        raise ValueError('新增编号与双榜名单有重叠')
    marks = {}
    for k, s in souls.items():
        e = s['effect']
        marks[k] = [e['effect']['id'], e['effect_args'] or []]
        if any(type(i) is not int for i in (marks[k][0], *marks[k][1])):
            raise ValueError(f'魂印 {k} 的 EID 或参数无效')
    rows = {}
    for k, p in pets.items():
        tid = p['type']['id']
        element = ''.join(base['elements'][str(t)] for t in base['combinations'][str(tid)])
        if (p['name'], element) != (roster[k]['精灵名称'], roster[k]['属性']):
            raise ValueError(f'精灵 {k} 的名称或属性不匹配')
        owners = [s['id'] for s in p['soulmark']]
        if any(p['id'] not in {q['id'] for q in souls[str(sid)]['pet']} for sid in owners):
            raise ValueError(f'精灵 {k} 的魂印归属不符')
        moves = [[m['skill']['id'], m['is_fifth'], m['is_advanced'], m['is_special']] for m in p['skill']]
        if (len({m[0] for m in moves}) != len(moves)
                or any(type(flag) is not bool for m in moves for flag in m[1:])):
            raise ValueError(f'精灵 {k} 的技能编号或槽位标记无效')
        row = dict(name=p['name'], element=tid, stats=stats(p['base_stats']), souls=owners, moves=moves)
        if p['advance']:
            a = advances[str(p['advance']['id'])]
            if a['pet']['id'] != p['id'] or a['soulmark']['id'] not in owners:
                raise ValueError(f'精灵 {k} 的进阶信息不符')
            row.update(advanced=stats(a['base_stats']), advanced_soul=a['soulmark']['id'])
        rows[k] = row
    names = {str(m['id']): m['name'] for p in read(DATA / 'facts.json') for m in p['skills']}
    extra = {k: v for k, v in skills.items() if k not in refs['skills']}
    effects = {k: [[e['effect']['id'], e['args']] for e in s['skill_effect']] for k, s in extra.items()}
    hidden = {k: s['hide_effect']['id'] for k, s in extra.items() if s['hide_effect']}
    refs['skills'].update(effects)
    refs['hidden'].update(hidden)
    panels = {}
    for k, s in skills.items():
        name = names.get(k, s['name'])
        panel = skill_values(k, s, name, refs, base['combinations'])
        if k in extra:
            panels[k] = [name, *panel]
        elif k in base['skills']:
            if panel != base['skills'][k] or k not in names:
                raise ValueError(f'共享技能 {k} 与标准池不一致')
        elif [name, *panel] != old['skills'][k]:
            raise ValueError(f'共享技能 {k} 与原试验池不一致')
    hints = {k: [keywords(e, base['statuses'].values()) for e in s['skill_effect']]
             for k, s in extra.items() if s['skill_effect']}
    return dict(source=f'https://github.com/SeerAPI/api-data/tree/{PIN}/data/v1/sharded_data',
                resource_hash=hashes, december=december, added=added, pets=rows, souls=marks, skills=panels, effects=effects,
                hidden=hidden, hints=hints, effect_tags=effect_tags(skills))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='从同一版 SeerAPI 分片导出双榜以外的储备精灵')
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    table = build(args.source)
    with args.output.open('x', encoding='utf8', newline='\n') as out:
        out.write(render(table))
    print(f"新增 {len(table['pets'])} 只，{len(table['skills'])} 个独立技能，{len(table['souls'])} 枚魂印")
