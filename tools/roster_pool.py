"""Inspect the reserve roster without changing the simulator's selectable pools."""
import argparse
import csv
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / 'data'
RESERVE = DATA / 'roster/reserve.csv'
RANKINGS = DATA / 'rankings/竞技精灵池.json'
VIEWS = {
    'reserve': '完整储备', 'season': '赛季候选', 'playable': '赛季已接入', 'pending': '尚不可选',
    'expanded': '扩展试验', 'legacy165': '原有名单', 'december': '12 月名单', 'added': '12 月新增', 'supplement': '新精灵',
    'verify': '优先核验', 'onboard': '优先补效果', 'later': '后续观察', 'banned': '本季限 0',
}


def read_reserve(path):
    """Read one row per ID. Names alone cannot distinguish different forms."""
    members = {}
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ['精灵ID', '精灵名称', '属性', '入池依据']:
            raise ValueError('储备名单表头不匹配')
        for row in reader:
            if None in row or not all(value and value.strip() for value in row.values()):
                raise ValueError(f'储备名单第 {reader.line_num} 行有空字段或多余字段')
            raw = row['精灵ID']
            if not raw.isascii() or not raw.isdigit() or raw.startswith('0') or int(raw) in members:
                raise ValueError(f'储备名单编号无效或重复 {raw}')
            members[int(raw)] = row
    if not members:
        raise ValueError('储备名单为空')
    return members


def build_pool():
    from pvp import catalog, terms
    from pvp.draft.rules import SEASON, restrictions

    reserve = read_reserve(RESERVE)
    standard = catalog.data()
    trial = catalog.data(experimental=True)
    extra = terms.expansion()
    expanded = set(map(int, extra['pets']))
    recent = set(map(int, terms.supplement()['pets']))
    december, added = set(extra['december']), set(extra['added'])
    if (recent != {k for k, r in reserve.items() if r['入池依据'] == '新精灵'} or
            december != {k for k, r in reserve.items() if '12月补充名单' in r['入池依据'].split('、')} or
            added != {k for k, r in reserve.items() if r['入池依据'] == '12月补充名单'}):
        raise ValueError('补充名单与图鉴不一致，请核对并重新导出')
    snapshot = json.loads(RANKINGS.read_text(encoding='utf8'))
    monthly, = (g for g in snapshot['by_tier'] if g['tier_name'] == '圣皇' and g['seasonMode'] == 1)
    ranks = {row['id']: row for row in monthly['members']}
    top = set(monthly['appearance_top100_ids'])
    if len(ranks) != len(monthly['members']) or top != {
            uid for uid, row in ranks.items() if row['appearance_rank'] <= 100}:
        raise ValueError('圣皇月榜出场排名与名单不一致')

    rules = restrictions(SEASON)
    caps = {uid: cap for cap, group in rules.groups for uid in group}
    eligible = rules.eligible((), reserve)
    rows = []
    for uid, pet in reserve.items():
        name = pet['精灵名称']
        if any(uid in source and source[uid]['name'] != name for source in (trial, ranks)):
            raise ValueError(f'储备名单与图鉴或圣皇榜的名称不一致 {uid} {name}')
        if uid in trial and trial[uid]['element'] != pet['属性']:
            raise ValueError(f'储备名单与图鉴的属性不一致 {uid} {name}')
        mode = '标准' if uid in standard else '试验' if uid in trial else '待接入'
        if uid in expanded:
            mode = '扩展试验'
        if uid not in eligible:
            queue = 'banned'
        elif uid in top:
            queue = 'verify' if uid in trial and uid not in expanded else 'onboard'
        else:
            queue = 'later'
        rank = ranks.get(uid, {})
        rows.append(dict(id=uid, name=name, element=pet['属性'], source=pet['入池依据'],
                         mode=mode, cap=caps.get(uid), queue=queue,
                         appearance_rank=rank.get('appearance_rank'), ban_rank=rank.get('ban_rank')))

    # Keep missing ranks distinct from a measured zero. Discard no reserve rows.
    rows.sort(key=lambda r: (r['appearance_rank'] is None, r['appearance_rank'], r['id']))
    views = {key: [] for key in VIEWS}
    for row in rows:
        uid = row['id']
        views['reserve'].append(uid)
        views['supplement' if uid in recent else 'added' if uid in added else 'legacy165'].append(uid)
        if uid in december:
            views['december'].append(uid)
        views[row['queue']].append(uid)
        if uid in expanded:
            views['expanded'].append(uid)
        if uid not in trial:
            views['pending'].append(uid)
        if uid in eligible:
            views['season'].append(uid)
            if uid in trial:
                views['playable'].append(uid)
    return dict(season=SEASON, ranking_date=snapshot['date'], views=views, members=rows)


def main():
    parser = argparse.ArgumentParser(description='离线核对精灵储备池、赛季候选和接入进度')
    parser.add_argument('--view', choices=VIEWS, help='列出指定分组，省略时显示汇总')
    parser.add_argument('--json', action='store_true', help='输出可复用的名单与分组编号')
    args = parser.parse_args()
    report = build_pool()
    views = report['views']
    if args.view:
        selected = set(views[args.view])
        report['members'] = [row for row in report['members'] if row['id'] in selected]
        report['views'] = {args.view: views[args.view]}
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    print(f"赛季快照 {report['season']}　圣皇月榜 {report['ranking_date']}")
    for key, ids in report['views'].items():
        print(f'{key:10} {VIEWS[key]} {len(ids)} 只')
    if args.view:
        for row in report['members']:
            cap = '未列限组' if row['cap'] is None else f"限 {row['cap']}"
            print(f"{row['id']:5}  {row['name']}　{row['element']}　{row['mode']}　{cap}　"
                  f"出场排名 {row['appearance_rank'] or '—'}　禁场排名 {row['ban_rank'] or '—'}　"
                  f"{VIEWS[row['queue']]}")


if __name__ == '__main__':
    main()
