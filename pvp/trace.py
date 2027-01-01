"""Decision-local diagnostics. No recorded value is fed back into battle resolution."""
import json
import random


class TracedRandom(random.Random):
    """Keep the exact stdlib random and integer streams, including rejection draws."""

    def __init__(self, seed):
        super().__init__(seed)
        self.draws = []

    def random(self):
        value = super().random()
        self.draws.append(['random', value])
        return value

    def getrandbits(self, k):
        value = super().getrandbits(k)
        self.draws.append(['bits', k, value])
        return value


def capture(b):
    return dict(timeline=b.timeline[:], draws=b.rng.draws[:],
                pending=list(b.pending), initiative=list(b.initiative),
                finish_reason=b.finish_reason, **b.ledger.report(b))


def _short(value):
    return json.dumps(value, ensure_ascii=False)[:120]


def verify(saved, resolved, where, path=''):
    """Raise on the first unequal field. Compare types, including bool vs int."""
    def fail(a, b):
        raise ValueError(f'{where} {path} 结算不一致，记录 {a}，复算 {b}。')
    if type(saved) is not type(resolved):
        fail(_short(saved), _short(resolved))
    if isinstance(resolved, dict):
        for k, v in resolved.items():
            key = f'{path}.{k}' if path else k
            if k not in saved:
                raise ValueError(f'{where} 缺少记录 {key}。')
            verify(saved[k], v, where, key)
        for k in saved.keys() - resolved.keys():
            raise ValueError(f'{where} 多余记录 {path}.{k}。')
    elif isinstance(resolved, list):
        for i, (a, b) in enumerate(zip(saved, resolved)):
            verify(a, b, where, f'{path}[{i}]')
        if len(saved) != len(resolved):
            fail(f'{len(saved)} 项', f'{len(resolved)} 项')
    elif saved != resolved:
        fail(_short(saved), _short(resolved))


def _who(target):
    return ('我' if not target['side'] else '对') + str(target['slot']+1) + target['role']


def details(trace):
    """Render only the event and state detail supplied by the active judge."""
    if 'native' in trace:
        from .native_report import details as native_details
        yield from native_details(trace)
        return
    for e in trace['events']:
        stages = '  '.join(f'{label} {e[key]}' for key, label in
                           [('shield','盾'), ('cover','罩'), ('shared','辛')] if e[key])
        result = '  '.join(x for x in (stages, e['reason']) if x)
        loss = f"净扣血 {e['total_loss']:+}"
        if e['total_loss'] != e['net_loss']:
            loss += f"（含连带，本项 {e['net_loss']:+}）"
        yield (f"  #{e['seq']} {e['phase']}  {_who(e['target'])}  {e['kind']} {e['raw']}  "
               f"{e['before']}→{e['after']}  {loss}  {result}").rstrip()
    for n in trace['net']:
        if n['net_loss'] or n['residual']:
            diff = f"  另有体力变化 {n['residual']:+}" if n['residual'] else ''
            if n.get('retired_hp'):
                diff += f"  含副位退场 {n['retired_hp']}"
            yield f"  {_who(n)} 合计净扣血 {n['net_loss']:+}（{n['before']}→{n['after']}）{diff}"
    for rule in trace['rules']:
        label = '触发' if rule['triggered'] else '未触发'
        yield f"  {rule['phase']}  {_who(rule['source'])}  {rule['name']}  {label}"
