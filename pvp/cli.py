"""Command line and frozen executable entry points for the offline text simulator."""
import argparse
import json
from pathlib import Path
from .catalog import data, loadout, profile, skill
from .text_session import new_match, replay, engine_label
from .session import LEFT, RIGHT, LABELS, check_setup, describe, summary, lineup, resolve, outcome
from .trace import details


def _soul_label(uid, soul):
    from .trial import soul_note
    note = soul_note(uid, soul)
    return f'【{note}】' if note else f'魂印 {soul}'


def roster(*, experimental=False):
    for uid, row in data(experimental=experimental).items():
        if experimental:
            souls = ' / '.join(_soul_label(uid, s['id']) for s in row['souls']) or '无魂印'
        else:
            souls = '魂印 ' + '/'.join(str(s['id']) for s in row['souls'])
        print(uid, row['name'], row['element'], '  '+souls, '  可选技能', len(row['skills']))


def moves(uid, *, experimental=False):
    row = profile(uid, experimental=experimental)
    defaults = {m.id for m in loadout(uid, experimental=experimental)}
    print(uid, row['name'], '  ★ 为默认配招')
    if experimental:
        from .trial import skill_note
        if not row['souls']:
            print('无魂印')
        for soul in row['souls']:
            print(_soul_label(uid, soul['id']))
        if 'trial_presets' in row:
            print('试验配招按图鉴标签、先制和威力等信息推选，尚未核实实战使用频率。')
        if len(defaults) == 4:
            print('当前仅有四个普通技能位，未配置第五技能。')
    for entry in row['skills']:
        m = skill(uid, entry['id'], experimental=experimental)
        kind = ('特攻' if m.special else '物攻') if m.attack else '属性'
        note = skill_note(uid, m.id) if experimental else ''
        print('★' if m.id in defaults else ' ', m.id, m.name, '第五' if m.fifth else '',
              m.element, kind, m.power, f'先制{m.priority:+d}', 'PP', m.pp,
              ('必中' if m.sure else f'命中 {m.accuracy:.0%}') + (f'  【{note}】' if note else ''))


def choose_team(label, default, *, experimental):
    pool = data(experimental=experimental)
    names = '、'.join(pool[uid]['name'] for uid in default)
    while True:
        value = input(f'{label}阵容，回车使用 {names} > ').strip()
        if not value:
            return list(default)
        if value.lower() == 'q':
            return None
        if value == '?':
            roster(experimental=experimental)
            continue
        try:
            ids = lineup(value.replace('、', ','), experimental=experimental)
            if not 1 <= len(ids) <= 6 or len(set(ids)) != len(ids):
                raise ValueError('同队需要 1 至 6 只不同的精灵。')
            return ids
        except ValueError as exc:
            print(exc)


def select(b, side):
    options = b.actions(side)
    if (b.pending or b.committed(side)) and len(options) == 1:
        return options[0]
    print('\n' + LABELS[side] + ('选择补位' if side in b.pending else '提前锁招' if b.pending else '选招'))
    for i, command in enumerate(options, 1):
        print(f'  {i}. {describe(b, side, command)}')
    while True:
        answer = input('输入编号，回车选第 1 项，q 结束本局 > ').strip().lower()
        if answer == 'q':
            return None
        if answer == '':
            return options[0]
        if len(answer) <= 2 and answer.isdecimal() and 1 <= int(answer) <= len(options):
            return options[int(answer)-1]
        print(f'请输入 1 至 {len(options)} 的编号。')


def show_step(step, trace=False):
    print('我方选择', step['actions'][0], '  对方选择', step['actions'][1])
    for line in step['events']:
        print('  '+line)
    if trace:
        for line in details(step['trace']):
            print(line)


def play(m, auto, trace=False):
    b = m.battle
    print(f'离线文字对战  ·  {engine_label(b)}  ·  种子 {b.seed}  ·  上限 {b.limit} 回合')
    print(LABELS[b.order[0]] + '房主，先制和速度相同则' + ('房主先手' if b.tie_break == 'host' else '随机先手') +
          '，回合结束时' + ('先手方优先' if b.turn_end_order == 'initiative' else '房主优先'))
    print('按公开机制推演，默认面板未含刻印等装备。')
    print('固定演示，每次取合法动作列表首项。' if auto else '请手动选择双方动作。')
    for side in (0,1):
        print(LABELS[side], ' / '.join(u.name for u in b.teams[side]))
    for event in b.opening:
        print('  '+event)
    if trace:
        for line in details(m.opening_trace):
            print(line)
    while not b.done:
        print(f'\n—— 第 {b.turn} 回合' + (' · 阵亡补位（不消耗出招）' if b.pending else '') + ' ——')
        for side in (0, 1):
            print(LABELS[side], summary(b.front(side)))
        order = (1,0) if b.blind_replacement and tuple(b.pending) == (0,) else (0,1)
        commands = [None, None]
        for side in order:
            commands[side] = b.actions(side)[0] if auto else select(b, side)
            if commands[side] is None:
                break
        if None in commands:
            break
        a, d = commands
        first = None
        if not auto and b.rules_version >= 6 and len(b.pending) != 1 and all(str(cmd).startswith('switch:') for cmd in (a, d)):
            fallback = b.pending[0] if b.pending else b.order[1]
            while True:
                answer = input(f'双换顺序  1 我方先  2 对方先  回车未知（暂按{LABELS[fallback]}先换） > ').strip()
                if answer in ('', '1', '2'):
                    first = int(answer)-1 if answer else None
                    break
                if answer.lower() == 'q':
                    return
        m.play(a, d, switch_first=first)
        show_step(m.steps[-1], trace)
    print('\n'+(outcome(b) if b.done else '已退出本局。'))


def main(argv=None):
    parser = argparse.ArgumentParser(prog='--pvp', description='巅峰文字模拟器 · 离线对战与结算核对',
                                     allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--list', action='store_true', help='查看可用精灵')
    mode.add_argument('--skills', help='列出指定精灵的技能编号')
    mode.add_argument('--audit', action='store_true', help='显示实战局部核对与录像统计')
    mode.add_argument('--terms', nargs=2, metavar=('类型', '编号'),
                      help='查技能 skill、技能效果 effect、魂印 soul、魂印效果 eid 或术语链接 glossary')
    mode.add_argument('--examples', help='按名称或编号查看录像的实战出招和视频时间点')
    mode.add_argument('--auto', action='store_true', help='固定演示，每次取双方合法动作列表首项')
    mode.add_argument('--both', action='store_true', help='手动选择双方动作（默认）')
    mode.add_argument('--replay', type=Path, help='重新结算并核对本地回放')
    mode.add_argument('--choose', action='store_true', help='先输入双方阵容，再手动选招')
    pool = parser.add_mutually_exclusive_group()
    pool.add_argument('--experimental', action='store_true',
                      help='使用 242 只试验池及独立回放格式，读取试验配置和回放时须指定')
    pool.add_argument('--standard', action='store_true', help='限定原 24 只标准精灵')
    parser.epilog = '查表和新对战默认可选 242 只。只有标准精灵时沿用标准格式。'
    parser.add_argument('--engine', choices=('auto','cpp','python'), default='auto',
                        help='新局优先本地 C++，python 用于核对，回放默认按原格式复算')
    parser.add_argument('--left', help='我方精灵名或编号，逗号分隔，第一位首发')
    parser.add_argument('--right', help='对方精灵名或编号，逗号分隔')
    parser.add_argument('--seed', type=int, help='随机种子，默认 1')
    parser.add_argument('--limit', type=int, help='回合上限，默认 50')
    parser.add_argument('--host', type=int, choices=(0, 1), help='房主方，0 为我方，1 为对方')
    parser.add_argument('--tie-break', choices=('host', 'random'), help='先制与速度均相同，默认随机先手')
    parser.add_argument('--turn-end-order', choices=('initiative', 'host'), help='回合结束时默认被挑战方（房主）优先')
    parser.add_argument('--setup', type=Path, help='自定义配招及面板 JSON')
    parser.add_argument('--items', action='store_true', help='练习用药，双方各带全能、修、龙、雷诺一份')
    parser.add_argument('--save', type=Path, help='保存可核验 JSON 回放，不覆盖已有文件')
    parser.add_argument('--trace', action='store_true', help='展开逐击扣血、护盾、回血和效果判定')
    args = parser.parse_args(argv)
    try:
        full_pool = not args.standard
        notice = '【242 只试验版】部分效果待核实。试验回放请用 --experimental 读取。'
        if args.experimental and (args.audit or args.examples is not None):
            parser.error('试验版不能用于实战核对或录像评测，请移除 --experimental。')
        if args.experimental or (full_pool and (args.list or args.skills)):
            print(notice)
        if args.list:
            return roster(experimental=full_pool)
        if args.terms:
            from .terms import explain
            print(explain(args.terms[0], int(args.terms[1])))
            return
        if args.audit:
            from .evidence import audit
            print(audit())
            return
        if args.examples:
            from .evidence import examples
            from .observations import history, name
            for actor in history().actions:
                if args.examples.strip() in (str(actor),name(actor)):
                    print(examples(actor))
                    return
            parser.error('该精灵暂无录像出招记录。')
        if args.skills:
            return moves(resolve(args.skills, experimental=full_pool), experimental=full_pool)
        if args.replay:
            m = replay(json.loads(args.replay.read_text(encoding='utf-8-sig')),
                       experimental=args.experimental, engine=args.engine)
            print('回放裁判  ·  '+engine_label(m.battle))
            if args.trace:
                for line in details(m.opening_trace):
                    print(line)
            for step in m.steps:
                print(f"\n—— 第 {step['turn']} 回合 · {step['decision']} ——")
                show_step(step, args.trace)
            turns = sum(s['decision']=='出招' for s in m.steps)
            print(f'模拟回放一致性校验通过，共 {turns} 回合、{len(m.steps)} 步，{outcome(m.battle)}。未与实机比对。')
            return
        config = json.loads(args.setup.read_text(encoding='utf-8-sig')) if args.setup else {}
        if not isinstance(config, dict):
            raise ValueError('配置文件需要一个 JSON 对象。')
        if args.items:
            if 'inventory' in config:
                parser.error('配置已指定库存，请不要同时传 --items。')
            from .items import practice_inventory
            config['inventory'] = practice_inventory()
        if args.experimental:
            config.setdefault('experimental', True)
        check_setup(config, experimental=args.experimental)
        if args.choose:
            if args.setup or args.left is not None or args.right is not None:
                parser.error('--choose 不能与 --setup、--left、--right 同用。')
            print(f'可选 {len(data(experimental=full_pool))} 只。输入名称或编号，用逗号分隔，首位首发。? 查看名单，q 退出。')
        for key, label, default in zip(('left', 'right'), LABELS, (LEFT, RIGHT)):
            if args.choose:
                ids = choose_team(label, default, experimental=full_pool)
                if ids is None:
                    return
            elif getattr(args, key) is not None:
                ids = lineup(getattr(args, key), experimental=full_pool)
            else:
                continue
            if 'experimental' not in config and any(uid not in data() for uid in ids):
                if args.setup:
                    parser.error('含试验精灵的配置须显式启用 --experimental。')
                config['experimental'] = True
                print(notice)
            config[key] = ids
        for key in ('seed', 'limit', 'host', 'tie_break', 'turn_end_order'):
            if getattr(args, key) is not None:
                config[key] = getattr(args, key)
        m = new_match(config,engine=args.engine)
        if args.engine == 'auto' and getattr(m.battle,'backend',None) != 'cpp':
            print('未安装 C++ 文字裁判，本局使用 Python 验证器。')
        play(m, args.auto, args.trace)
        if args.save:
            m.save(args.save)
            print('已保存', args.save)
    except FileExistsError:
        parser.error('回放文件已存在，请另选文件名。')
    except (TypeError, ValueError, KeyError, OSError) as exc:
        parser.error(str(exc))
    except (EOFError, KeyboardInterrupt):
        print('\n已退出本局。')
