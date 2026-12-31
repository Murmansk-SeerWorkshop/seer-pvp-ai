"""Offline BP rankings. Run with python3 -B -m tools.draft --help."""
import argparse
from dataclasses import asdict
import json

from pvp import catalog
from pvp.draft import DraftState, SEASON, parse_ids, recommend


def render(state, result, pool):
    label = '242 只试验池' if state.experimental else '标准 24'
    team = '、'.join(f"{pool[i]['name']}({i})" for i in result.team) or '空'
    lines = [f'{label} · 离线 BP 建议 · 排序分不代表胜率',
             f'参考阵容 {len(result.team)}/{state.team_size}  {team}']
    for note in result.warnings:
        lines.append(f'· {note}')
    ban_title = '禁用关注榜' if state.revealed is None else '禁用建议'
    for title, rows in ((ban_title, result.bans), ('首发排名', result.leads),
                        ('下一位选人排名', result.picks), ('逐步补齐', result.completion)):
        lines.append(f'\n【{title}】')
        if not rows:
            lines.append('  无需选择或无可用候选。')
        for i, row in enumerate(rows, 1):
            lines.append(f'{i}. {row.name} ({row.uid} · {row.element})  {row.score:.2f} 分')
            lines.extend(f'   {reason}' for reason in row.reasons)
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description='离线 BP，精灵用编号或全名，多个用逗号分隔。',
                                     allow_abbrev=False)
    parser.add_argument('--ours', default='', help='我方已锁定')
    parser.add_argument('--theirs', default='', help='对方公开锁定')
    parser.add_argument('--banned', default='', help='已全局禁用')
    parser.add_argument('--available', help='限制我方可选范围，省略为全池')
    parser.add_argument('--revealed', help='对方展示的候选，省略仅列全池禁用关注榜')
    parser.add_argument('--team-size', type=int, default=6, help='每方人数 1 至 6，默认 6')
    parser.add_argument('--limit', type=int, default=5, help='各榜显示条数，默认 5，补齐步骤单列')
    parser.add_argument('--experimental', action='store_true', help='显式启用242 只试验池')
    parser.add_argument('--allow-mirror', action='store_true', help='允许双方同名，仍遵守全局已禁')
    parser.add_argument('--season', help=f'选用赛季快照 {SEASON}，默认不应用分组上限')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--list', action='store_true', help='只列该池图鉴、系别和双榜名次')
    mode.add_argument('--json', action='store_true', help='输出完整计算结果 JSON')
    args = parser.parse_args(argv)
    try:
        pool = catalog.data(experimental=args.experimental)
        if args.list:
            print('242 只试验池' if args.experimental else '标准 24')
            print('编号  名称  系别  赛季总榜出场名次  禁用名次')
            for uid, pet in pool.items():
                ranks = pet['ranks']['season']
                print(uid, pet['name'], pet['element'], ranks['appearance_rank'] or '—', ranks['ban_rank'] or '—')
            return
        inputs = {key: parse_ids(value, experimental=args.experimental)
                  for key in ('ours', 'theirs', 'banned', 'available', 'revealed')
                  if (value := getattr(args, key)) is not None}
        state = DraftState(**inputs, team_size=args.team_size, experimental=args.experimental,
                           season=args.season, allow_mirror=args.allow_mirror)
        result = recommend(state, limit=args.limit)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    else:
        print(render(state, result, pool))


if __name__ == '__main__':
    main()
