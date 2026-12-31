"""Fetch the public ID shards and test the *pinned* simulator against them.

Source-checkout tool. The network is used only with --fetch. Never change the
published tables, add a pet to a pool, or run code from the data repository.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from . import import_seerapi_combat, import_seerapi_trial

ORIGIN = 'https://github.com/SeerAPI/api-data.git'
SHARDS = 'data/v1/sharded_data'
NAME = re.compile(r'[a-z0-9_]+')
BLOB = re.compile(r'(?:metadata|index)\.json|[a-z0-9_]+/(?:resource\.hash|(?:id|name)-index\.json|id/shards/\d+\.json)')


def _git(*args, stdin=None):
    # Background maintenance can hold the temporary repo open on Windows.
    return subprocess.run(['git', '-c', 'maintenance.auto=false', '-c', 'gc.auto=0',
                           *map(str, args)], input=stdin, check=True,
                          stdout=subprocess.PIPE, timeout=240).stdout


def _blob_id(raw):
    return hashlib.sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()


def fetch(dest, commit):
    """Only sharded_data can be materialized. The other trees contain invalid NT paths."""
    if not re.fullmatch('[0-9a-f]{40}', commit):
        raise ValueError('请指定完整的 40 位 SeerAPI/api-data 提交号')
    if dest.exists():
        raise FileExistsError(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        repo = Path(tmp) / 'repo'
        _git('clone', '--quiet', '--filter=blob:none', '--bare', '--no-tags',
             '--depth=1', f'--revision={commit}', ORIGIN, repo)
        tree = f'{commit}:{SHARDS}'
        blobs = {}
        for item in _git('-C', repo, 'ls-tree', '-r', tree).decode('utf8').splitlines():
            attrs, name = item.split('\t')
            mode, kind, oid = attrs.split()
            if mode != '100644' or kind != 'blob' or not BLOB.fullmatch(name):
                raise ValueError(f'分片目录中有不支持的文件 {name}')
            blobs[name] = oid
        # Fetch all blobs in a single request, without checking out the repo.
        ids = ''.join(oid+'\n' for oid in sorted(set(blobs.values())))
        _git('-C', repo, '-c', 'fetch.negotiationAlgorithm=noop', 'fetch', '--quiet',
             '--no-recurse-submodules', '--no-write-fetch-head', '--no-tags', '--filter=blob:none',
             '--stdin', 'origin', stdin=ids.encode('ascii'))
        archive = Path(tmp) / 'data.tar'
        _git('--no-lazy-fetch', '-C', repo, 'archive', '--format=tar', '-o', archive, tree)
        ready = Path(tmp) / 'data'
        pending = set(blobs)
        with tarfile.open(archive, 'r:') as stream:
            for member in stream:
                if member.isdir():
                    continue
                if not member.isfile() or member.name not in pending:
                    raise ValueError('意外的分片路径或文件类型')
                raw = stream.extractfile(member).read()
                if _blob_id(raw) != blobs[member.name]:
                    raise ValueError(f'分片与 Git 对象不符 {member.name}')
                pending.remove(member.name)
                target = ready / member.name
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open('xb') as f:
                    f.write(raw)
        if pending or not {'index.json', 'metadata.json'} <= blobs.keys():
            raise ValueError('下载的分片不完整')
        manifest = dict(commit=commit, blobs=blobs)
        (ready / 'source-manifest.json').write_text(json.dumps(manifest, indent=2), encoding='ascii')
        ready.rename(dest)


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('分片包含重复的 JSON 键')
    return result


def _read(path):
    return json.loads(path.read_text('utf-8-sig'), object_pairs_hook=_unique)


def verify_manifest(root):
    """Recheck downloaded files on offline runs. Plain upstream checkouts lack a manifest."""
    manifest = root / 'source-manifest.json'
    if not manifest.is_file():
        return None
    data = _read(manifest)
    blobs = data['blobs']
    paths = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
    if (not re.fullmatch('[0-9a-f]{40}', data['commit']) or not blobs
            or blobs.keys() != {name for name in paths if BLOB.fullmatch(name)}):
        raise ValueError('本地分片文件清单与下载记录不符')
    for name, oid in blobs.items():
        path = (root / name).resolve()
        path.relative_to(root.resolve())
        if _blob_id(path.read_bytes()) != oid:
            raise ValueError(f'本地分片内容与下载记录不符 {name}')
    return data['commit']


def read_resource(root, name):
    """Full v1 snapshot, including ID zero. Do not accept filtered test fixtures."""
    if not NAME.fullmatch(name):
        raise ValueError('资源名称不合法')
    base = (root / name).resolve()
    base.relative_to(root.resolve())
    index = _read(base / 'id-index.json')
    expected_hash = (base / 'resource.hash').read_text('ascii').strip()
    if (index['format'] != 'sharded-v1' or index['resource_hash'] != expected_hash
            or len(index['shards']) != index['shard_count'] or not index['by_id']):
        raise ValueError(f'{name} 索引格式、分片数或资源版本不符')
    rows = {}
    for key, shard in index['shards'].items():
        if not key.isdigit() or shard['path'] != f'id/shards/{key}.json':
            raise ValueError(f'{name} 分片路径不合法')
        path = (base / shard['path']).resolve()
        path.relative_to(base)
        part = _read(path)
        part.pop('hash', None)
        if len(part) != shard['count']:
            raise ValueError(f'{name} 分片 {key} 条数不符')
        for uid, row in part.items():
            if (type(row['id']) is not int or str(row['id']) != uid
                    or index['by_id'].get(uid) != key or uid in rows):
                raise ValueError(f'{name} 分片 {key} 编号 {uid} 与索引不符')
        rows.update(part)
    if rows.keys() != index['by_id'].keys():
        raise ValueError(f'{name} 缺少索引中的记录')
    return rows


def argument_issues(skills, types):
    """Keep occurrence numbers. Extra arguments may encode repeated groups."""
    issues = []
    for sid, skill in skills.items():
        for pos, clause in enumerate(skill['skill_effect'], 1):
            eid = clause['effect']['id']
            expected = types.get(str(eid), {}).get('args_num')
            if len(clause['args']) != expected:
                issues.append((int(sid), pos, eid, expected, clause['args']))
    return sorted(issues)


def effect_index(skills, types):
    """Check both directions. Repeated clauses on one skill are separate uses."""
    actual = Counter((c['effect']['id'], int(sid)) for sid, row in skills.items()
                     for c in row['skill_effect'])
    reverse = Counter((int(eid), s['id']) for eid, row in types.items() for s in row['skill'])
    if actual != reverse:
        eid, sid = next(k for k in actual.keys() | reverse.keys() if actual[k] != reverse[k])
        raise ValueError(f'效果 {eid} 与技能 {sid} 的双向引用次数不符')
    return {eid: dict(info=row['info'], args_num=row['args_num'], clauses=len(row['skill']),
                      skills=len({s['id'] for s in row['skill']})) for eid, row in types.items()}


def soul_issues(marks, eids):
    missing, mismatched = [], []
    for key, mark in marks.items():
        effect = mark['effect']
        if not effect:
            missing.append(int(key))
            continue
        eid, args = effect['effect']['id'], effect['effect_args']
        count = eids.get(str(eid), {}).get('args_num')
        if len(args or []) != count:
            mismatched.append((int(key), eid, count, args))
    return sorted(missing), sorted(mismatched)


def inspect(root):
    """Return a compact inventory. Keep incompatible snapshots available for review."""
    commit = verify_manifest(root)
    names = sorted(_read(root / 'index.json').keys() - {'hash'})
    if set(names) != {p.name for p in root.iterdir() if p.is_dir()}:
        raise ValueError('分片目录与资源索引不符')
    sizes, tables = {}, {}
    for name in names:
        values = read_resource(root, name)
        sizes[name] = len(values)
        if name in ('skill', 'skill_effect_type', 'soulmark', 'eid_effect'):
            tables[name] = values
    skills, types = tables['skill'], tables['skill_effect_type']
    marks, eids = tables['soulmark'], tables['eid_effect']
    missing, mismatched = soul_issues(marks, eids)
    summary = dict(source=ORIGIN, commit=commit,
                   generated=_read(root / 'metadata.json')['generate_time'], resources=sizes,
                   records=sum(sizes.values()),
                   ordinary=sum(len(s['skill_effect']) for s in skills.values()),
                   hidden=sum(s['hide_effect'] is not None for s in skills.values()),
                   effect_types=effect_index(skills, types),
                   argument_issues=argument_issues(skills, types),
                   soul_without_effect=missing, soul_argument_issues=mismatched)
    return summary, tables


def verify_bindings(root, tables):
    """Reject a changed upstream before exercising any locally bound mechanics."""
    from pvp.terms import combat, expansion, references, trial_table
    from . import import_seerapi_expansion
    refs = references(original=True)
    for key, expected in refs['skills'].items():
        skill = tables['skill'][key]
        actual = [[row['effect']['id'], row['args']] for row in skill['skill_effect']]
        hidden = skill['hide_effect']
        if (actual != expected or (hidden and hidden['id']) != refs['hidden'].get(key)
                or (hidden is not None and type(hidden['id']) is not int)
                or any(type(x) is not int for eid, args in actual for x in (eid, *args))):
            raise ValueError(f'技能 {key} 的效果顺序、参数或隐藏效果已变更')
    for key, expected in refs['souls'].items():
        mark = tables['soulmark'][key]['effect']
        if (not mark or [mark['effect']['id'], mark['effect_args'] or []] != expected
                or type(mark['effect']['id']) is not int
                or any(type(x) is not int for x in mark['effect_args'] or [])):
            raise ValueError(f'魂印 {key} 的 EID 或参数已变更')
    # The pinned combat exporter canonicalizes integral floats before signing.
    rebuilt = json.loads(import_seerapi_combat.render(import_seerapi_combat.build(root)))
    if (rebuilt != combat() or import_seerapi_trial.build(root) != trial_table(ranked_only=True)
            or import_seerapi_expansion.build(root) != expansion(original=True)):
        raise ValueError('重建的标准或试验表与已发布数据不同，请先复核')
    return dict(skills=len(refs['skills']), souls=len(refs['souls']), hidden=len(refs['hidden']),
                excluded=sorted(map(int, refs['conflicts'])))


def coverage(issues):
    from pvp import catalog, trial_effects, trial_souls
    from pvp.state import CURRENT_RULES
    from pvp.terms import references
    pool = catalog.data(experimental=True)
    trial = {u: p for u, p in pool.items() if u not in catalog.DEFAULT}
    moves = {m['id'] for p in trial.values() for m in p['skills']}
    defaults = {m.id for u in trial for m in catalog.loadout(u, experimental=True)}
    refs = references()
    pending, preset, by_effect = Counter(), Counter(), {}
    total = 0
    for sid in sorted(moves):
        flags = trial_effects.covered(sid)
        pairs = zip(refs['skills'][str(sid)], flags, strict=True)
        for pos, ((eid, args), ok) in enumerate(pairs, 1):
            total += 1
            by_effect.setdefault(eid, []).append((sid, pos, args, ok))
            if not ok:
                pending[eid] += 1
                if sid in defaults:
                    preset[eid] += 1
    return dict(rules=CURRENT_RULES, pets=len(trial), skills=len(moves),
                clauses=total, covered=total-sum(pending.values()),
                by_effect=by_effect, preset_skills=sorted(defaults),
                missing_by_type=pending, preset_missing_by_type=preset,
                partial_souls=len(trial_souls.partial_for(CURRENT_RULES)),
                argument_issues=[v for v in issues if v[0] in moves])


def triggered_effects(rules, uid, sid):
    """Only explicit positive trace records. Group by effect ID, never infer a slot."""
    return sorted({item['effect_id'] for row in rules
                   if row['triggered'] is True and row['skill'] == sid
                   and row['source']['side'] == 0 and row['source']['uid'] == uid
                   for item in row.get('seerapi', ()) if 'effect_id' in item})


# A controlled trial opponent. 影球 and 电光火石 have no extra clauses.
TARGET = dict(uid=2724, moves=[10008, 10390, 20030, 10421], panel=dict(hp=1080, atk=100, spa=100))
COMMANDS = (10390, 10008)


def probe(uid, sid, folder, *, foe=10390):
    """Use only legal commands. A cast does not imply every clause triggered."""
    from pvp.catalog import DEFAULT, loadout, skill
    from pvp.session import Match
    from pvp.trial import missing
    preset = [m.id for m in loadout(uid, experimental=True)]
    moves = preset.copy()
    if sid not in moves:
        moves[4 if skill(uid, sid, experimental=True).fifth else 0] = sid
    # 武心婵's fifth requires spending all three scales first.
    unlock = (uid, sid) == (4500, 28328)
    if unlock:
        moves = [28325, 28326, 28327, 36632, 28328]
    game = Match([dict(uid=uid, moves=moves)], [TARGET], experimental=True, seed=17)
    b = game.battle
    if unlock:
        if sid in b.actions(0):
            raise ValueError('武心婵的第五技能提前解封')
        game.play(28325, foe)
        game.play(28326, foe)
    game.play(sid, foe)
    if any(r['residual'] for s in game.steps for r in s['trace']['net']):
        raise ValueError(f'{uid}/{sid} 体力流水不平')
    path = folder / f'{uid}-{sid}-{foe}.json'
    game.save(path)
    replay = Match.replay(_read(path), experimental=True)
    if b.rng.getstate() != replay.battle.rng.getstate():
        raise ValueError(f'{uid}/{sid} 复算随机状态不一致')
    trace = game.steps[-1]['trace']
    return dict(pet=uid, skill=sid, preset=sid in preset, steps=len(game.steps),
                used=bool(b.teams[0][0].uses[sid]), opponent_move=foe,
                initiative=trace['initiative'], triggered=triggered_effects(trace['rules'], uid, sid),
                hp_after=[team[0].hp for team in b.teams],
                skipped=list(missing(uid, sid)) if uid not in DEFAULT else None)


def simulate():
    from pvp.catalog import data
    from pvp.terms import references
    refs = references()
    if any(refs['skills'][str(mid)] or str(mid) in refs['hidden'] for mid in COMMANDS):
        raise ValueError('测试对手的招式带有额外效果，请先复核')
    pool = data(experimental=True)
    with TemporaryDirectory() as folder:
        results = [probe(uid, m['id'], Path(folder), foe=foe) for uid, p in sorted(pool.items())
                   for m in sorted(p['skills'], key=lambda x: x['id']) for foe in COMMANDS]
    pairs = {(r['pet'], r['skill']) for r in results}
    with_skips = {(r['pet'], r['skill']) for r in results if r['skipped']}
    positive = {(r['skill'], eid) for r in results for eid in r['triggered']}
    return dict(pets=len(pool), skills=len({r['skill'] for r in results}), pairs=len(pairs),
                cases=len(results), opponent=TARGET, seed=17, traced_skill_effects=len(positive),
                used=sum(r['used'] for r in results), steps=sum(r['steps'] for r in results),
                trial_pairs_with_skips=len(with_skips), results=results)


def main():
    parser = argparse.ArgumentParser(description='核对 SeerAPI 全量分片和当前试验版机制')
    parser.add_argument('source', type=Path, help='本地 sharded_data 路径')
    parser.add_argument('--fetch', metavar='COMMIT', help='下载指定提交到新目录。省略则完全离线')
    parser.add_argument('--simulate', action='store_true', help='校验已接入数据后逐宠逐招出招并复算')
    parser.add_argument('--output', type=Path, help='另存完整 JSON 核对结果，不覆盖已有文件')
    args = parser.parse_args()
    try:
        if args.output and args.output.exists():
            raise FileExistsError(args.output)
        if args.fetch:
            fetch(args.source, args.fetch)
        report, tables = inspect(args.source)
        print(f"SeerAPI {report['generated']}，{len(report['resources'])} 类，共 {report['records']} 条记录")
        print(f"普通效果 {report['ordinary']} 条，实参数量待核 {len(report['argument_issues'])} 条")
        print(f"魂印缺效果映射 {len(report['soul_without_effect'])} 枚，"
              f"另有 {len(report['soul_argument_issues'])} 枚实参数量待核")
        if args.simulate:
            report['bindings'] = verify_bindings(args.source, tables)
            info = report['trial'] = coverage(report['argument_issues'])
            print(f"规则 {info['rules']} 扩展池普通效果 {info['covered']}/{info['clauses']}，"
                  f"缺 {len(info['missing_by_type'])} 种，部分接入魂印 {info['partial_souls']} 个")
            sim = report['simulation'] = simulate()
            print(f"{sim['pets']} 只 / {sim['skills']} 招，共 {sim['pairs']} 种搭配，"
                  f"其中扩展池有跳过项 {sim['trial_pairs_with_skips']} 种。")
            print(f"复算 {sim['cases']} 场，实际出招 {sim['used']} 场，日志记录正向触发的技能与效果组合"
                  f" {sim['traced_skill_effects']} 种。流程验证不代表实战准确率。")
        if args.output:
            with args.output.open('x', encoding='utf8', newline='\n') as f:
                json.dump(report, f, ensure_ascii=False, indent=2, allow_nan=False)
                f.write('\n')
        if args.simulate and sim['used'] != sim['cases']:
            parser.error('存在未实际出招的组合，请核对动作条件')
    except (ValueError, KeyError, TypeError, OSError, tarfile.TarError, subprocess.SubprocessError) as exc:
        parser.error(f'核对中止，未更改战斗数据。{exc}')


if __name__ == '__main__':
    main()
