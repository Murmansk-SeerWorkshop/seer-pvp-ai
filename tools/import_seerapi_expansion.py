"""Build the additional trial rows without changing the pinned ranked120 files."""
import argparse
from pathlib import Path

from .import_seerapi_combat import DATA, effect_tags, read, render, resource, skill_values
from .import_seerapi_trial import keywords, stats
from .roster_pool import RESERVE, read_reserve

PIN = '4c7b35c49228fe433658b2287ccb80e8ae56ad65'


UPDATE = 'ec2cf6bf408f9e87b10b8f10266a56981bb047d8'
UPDATE_HASHES = {'pet': 'a8f05432', 'element_type_combination': '518d9618',
                 'soulmark': '41f00d51', 'skill': '1847ca2'}


def build(root, *, supplement=False):
    roster = {str(uid): row for uid, row in read_reserve(RESERVE).items()
              if (row['入池依据'] == '新精灵') == supplement}
    old = read(DATA / 'trial.json')
    refs = read(DATA / 'effect_refs.json')
    base = read(DATA / 'combat.json')
    if not supplement and not old['pets'].keys() < roster.keys():
        raise ValueError('储备名单必须保留双榜原池')
    hashes = {}
    pets = resource(root, 'pet', hashes, roster.keys() - old['pets'].keys())
    if supplement:
        if set(pets) != {'4982'} or pets['4982']['advance'] or pets['4982']['type']['id'] != 134:
            raise ValueError('新精灵清单或形态有变')
        pair = resource(root, 'element_type_combination', hashes, {'134'})['134']
        combinations = {'134': [pair['primary']['id'], pair['secondary']['id']]}
        if combinations != {'134': [18, 10]} or '134' in base['combinations']:
            raise ValueError('远古超能系别有变或已存在')
        base['combinations'].update(combinations)
    else:
        advances = resource(root, 'pet_advance', hashes,
                            {str(p['advance']['id']) for p in pets.values() if p['advance']})
    souls = resource(root, 'soulmark', hashes,
                     {str(s['id']) for p in pets.values() for s in p['soulmark']})
    skills = resource(root, 'skill', hashes,
                      {str(m['skill']['id']) for p in pets.values() for m in p['skill']})
    if supplement:
        original = read(DATA.parent / 'expansion.json')
        if (hashes != UPDATE_HASHES or skills.keys() & (original['skills'].keys() | refs['skills'].keys())
                or souls.keys() & original['souls'].keys() or pets.keys() & (old['pets'].keys() | original['pets'].keys())):
            raise ValueError('新精灵数据版本不符或与已固定条目冲突')
    elif hashes != old['resource_hash'] or any(hashes[k] != v for k, v in refs['resource_hash'].items()):
        raise ValueError('扩展池与原试验池的 SeerAPI 数据版本不一致')
    if souls.keys() & refs['souls'].keys() or skills.keys() & refs['conflicts'].keys():
        raise ValueError('出现跨池魂印或来源冲突技能，需复核')
    december = sorted(int(k) for k, row in roster.items() if '12月补充名单' in row['入池依据'].split('、'))
    added = sorted(int(k) for k, row in roster.items() if row['入池依据'] == '12月补充名单')
    if not supplement and ((len(december), len(added), len(roster) - len(added)) != (222, 77, 164) or '12' in roster):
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
    pin = UPDATE if supplement else PIN
    groups = dict(combinations=combinations) if supplement else dict(december=december, added=added)
    return dict(source=f'https://github.com/SeerAPI/api-data/tree/{pin}/data/v1/sharded_data',
                resource_hash=hashes, **groups, pets=rows, souls=marks, skills=panels, effects=effects,
                hidden=hidden, hints=hints, effect_tags=effect_tags(skills))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='从同一版 SeerAPI 分片导出双榜以外的储备精灵')
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--supplement', action='store_true', help='单独导出新精灵，使用新版本分片')
    args = parser.parse_args()
    table = build(args.source, supplement=args.supplement)
    with args.output.open('x', encoding='utf8', newline='\n') as out:
        out.write(render(table))
    print(f"新增 {len(table['pets'])} 只，{len(table['skills'])} 个独立技能，{len(table['souls'])} 枚魂印")
