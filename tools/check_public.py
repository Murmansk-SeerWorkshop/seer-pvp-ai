"""Check Git objects before a public commit, push or Windows release. Standard library only."""
from __future__ import annotations

import hashlib
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import unicodedata

BRANCHES = {'main', 'codex/engine', 'codex/pets', 'codex/liveboard'}
DESTINATIONS = {
    'https://github.com/yozakur4/astraseer',
    'git@github.com:yozakur4/astraseer',
    'ssh://git@github.com/yozakur4/astraseer',
}
TAGS = re.compile(r'refs/tags/v\d{4}\.\d{2}\.\d{2}-\d{4}', re.ASCII)
# Keep the reviewed offline referee separate from every other native project.
SBS_LOCK = 'cpp/sbs/upstream.sha256'
SBS_LOCK_HASH = '34bb7eec7c92e2d04c678375cd8d72857cd94359dcbdc67043b445d0a4a8e941'
SBS = {'cpp/sbs/' + name for name in (
    'Apache-2.0.txt',
    'CMakeLists.txt',
    'NOTICE.txt',
    'README.md',
    'catalog.py',
    'upstream.sha256',
    'engine/include/astra_gear.h',
    'engine/include/astra_shenliu_data.h',
    'engine/include/astra_shenliu.h',
    'engine/resources/gaia_wudao_runtime.h',
    'engine/resources/moves_lib/astra_shenliu.cpp',
    'engine/resources/soul_lib/astra_shenliu.cpp',
    'engine/include/astra_outfit_effects.h',
    'engine/include/astra_priority.h',
    'engine/include/fsm/battleContext.h',
    'engine/resources/moves_lib/add06_4903.cpp',
    'engine/resources/moves_lib/astra_catalog.cpp',
    'engine/resources/moves_lib/damage_modifier.cpp',
    'engine/resources/moves_lib/j41_second_preempt.cpp',
    'engine/resources/moves_lib/j_hit_counter.cpp',
    'engine/resources/moves_lib/pets_a.cpp',
    'engine/resources/moves_lib/swarm176_skills.cpp',
    'engine/resources/soul_lib/add02_dragon.cpp',
    'engine/resources/soul_lib/add06_4258.cpp',
    'engine/resources/soul_lib/add10_oscar.cpp',
    'engine/resources/soul_lib/add13_dark.cpp',
    'engine/resources/soul_lib/add20_rong.cpp',
    'engine/resources/soul_lib/add20_xuan.h',
    'engine/resources/soul_lib/astra_catalog.cpp',
    'engine/resources/soul_lib/swarm173_souls.cpp',
    'engine/resources/soul_lib/swarm174_marks.cpp',
    'engine/resources/soul_lib/swarm175_souls.cpp',
    'engine/resources/soul_lib/swarm184_marks.cpp',
    'engine/resources/soul_lib/swarm66D.cpp',
    'engine/resources/soul_lib/wuji_shengwu_4800.cpp',
    'engine/resources/soul_lib/wuxin_chan_4500.cpp',
    'engine/resources/suit_lib/shengmang_476.cpp',
    'engine/resources/suit_lib/astra_outfits.cpp',
    'engine/src/db/official_data_repository.cpp',
    'engine/src/entities/pet_factory.cpp',
    'engine/src/entities/skills.cpp',
    'engine/src/fsm/battleContext.cpp',
    'engine/src/fsm/battleFsm.cpp',
    'engine/src/primitives/battle_primitives.cpp',
    'prepare.py',
    'referee.cpp',
    'roster.hpp',
    'runtime.hpp',
    'session.hpp',
    'text.hpp',
    'tests/display.cpp',
    'tests/learnset.inc',
    'tests/mechanics.cpp',
    'tests/menu.cpp',
    'tests/protocol.py',
    'tests/test_prepare.py',
)}
CPP_SENSITIVE = re.compile(
    r'(?im)(?:^\s*#\s*include\s*[<"](?:torch|c10|tensorflow|onnxruntime|pybind11|'
    r'openvino|onnx|tensorrt|safetensors)(?:[/.>_"]|$)|\b(?:torch|Ort|tensorflow|c10)\s*::'
    r'|[a-z]:[\\/]Users[\\/]|(?:^|[\s"])/(?:Users|home)/)')
TEXT = {'.py', '.md', '.js', '.cjs', '.html', '.css', '.svg', '.json', '.jsonl', '.csv',
        '.in', '.txt', '.m', '.cs', '.ps1', '.command', '.spec', '.yml', '.yaml', '.sh', '.toml'}
SPECIAL = {'.gitattributes', '.gitignore', 'LICENSE', '.githooks/pre-commit', '.githooks/pre-push'}
REQUIRED = SPECIAL | {'AGENTS.md', 'tools/check_public.py', 'tools/public_assets.py',
                      'docs/modules/engine/AGENTS.md', 'docs/modules/pets/AGENTS.md',
                      'docs/modules/liveboard/AGENTS.md'}
# Allow only the original OCR demo and ranking sheet, including exact Git blob IDs.
MEDIA = {
    'data/rankings/国服竞技双榜.xlsx': '78140138bfb62786d143de6c27d9577dd3b51313',
    'replays/demo/frames/000001.jpg': '1a6c7c8bc15a3c64ec1feff2464a14c3a218b3de',
    'replays/demo/frames/000002.jpg': '73ec44b199137cff4f5bca9047fb4fbf81189b33',
    'replays/demo/frames/000003.jpg': '59532925ea0842ee35bcc062926ef7e5e2411e9e',
    'replays/demo/frames/000004.jpg': '875c4b8596d350678bd7275d1d41e6d2bbf7a8ac',
    'replays/demo/frames/000005.jpg': '9179144608957f7f0ecd60da68588adf0791ff80',
    'replays/demo/frames/000006.jpg': 'fc63ea3ed675efb2b2f970daffc9734530e18564',
    'replays/demo/frames/000007.jpg': '2221713e0b4071a570f59b07f3c74e0c6371faa2',
    'replays/demo/frames/000008.jpg': 'e63a60aa763c2c160cf5ed9aa9392799ab2c0817',
    'replays/demo/frames/000009.jpg': '6c92aa922641743406f6b0e770e8da1bdfae1e8e',
    'replays/demo/frames/000010.jpg': '3bb80e1b67e8d2fd4057d5344e55d7a0880216f3',
    'replays/demo/frames/000011.jpg': '167eb77018828bd03672036e0514b826d834ab07',
    'replays/demo/frames/000012.jpg': 'fe3a3a2c5852c1171290e716ef70a6d98a72c9c2',
    'replays/demo/ocr-fixture.mp4': '14573214e63a744293eeb907556648da069c1b71',
}
# A name check catches both files and packages, including forced additions to the index.
PRIVATE = re.compile(
    r'(?:^|[/_. -])(?:training|train|trainer|pretrain|pretraining|rl|policy|model[s]?|'
    r'learn|learned|advisor|advice|imitation|inference|infer|predictor|prediction|'
    r'odds|weights?|checkpoints?|prior|ppo|gru|selfplay|self_play|matchup[_-]?net|'
    r'optimizer|rollouts?|replay_buffer|embeddings?|tensorboard|wandb|private|'
    r'人工对练|战报胜率|模型权重|预训练|自博弈|训练集|训练数据|出招模型|推理模型)(?:[/_. 0-9-]|$)'
    r'|(?:^|/)(?:\.env(?:\.|$)|\.cache/|\.venv/|\.ssh/|\.aws/|dist/|build/|legacy/|'
    r'native/|runs?/|artifacts?/|datasets?/|运行记录/|credentials\.|id_rsa|secrets?\.|'
    r'record_demo\.|merge_demos\.|demo_panel|build_native\.|replays/(?:fit|visible|compare)\.)')
# model.js here is the public reader's state store. It still receives the content check.
PUBLIC_NAMES = {'liveboard/web/model.js', 'liveboard/test_model.cjs'}
SECRETS = re.compile(
    r'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_)[A-Za-z0-9_]{32,}'
    r'|https?://[^\s/@]+:[^\s/@]+@github\.com|^version https://git-lfs\.github\.com/spec/', re.M)
SENSITIVE = re.compile(
    r'(?im)(?:^\s*(?:from|import)\s+(?:torch(?:vision)?|onnx(?:runtime)?|safetensors|'
    r'keras|tensorflow|stable_baselines3|sb3_contrib|transformers|jax|xgboost|sklearn|'
    r'pvp\.rl|training|legacy\.learn|pvp\.(?:advice|imitation)|liveboard\.(?:web_)?odds)\b'
    r'|^\s*from\s+(?:pvp|[.]+)\s+import\s+(?:rl|advice|imitation)\b'
    r'|\b(?:torch|onnxruntime|safetensors|tensorflow)\s*\.|\b(?:[M]askablePPO|[R]LAdvisor|'
    r'[M]atchupNet|[s]tate_dict|[l]oad_state_dict|[p]olicy_state_dict|[m]odel_state_dict|'
    r'[o]ptimizer_state_dict|[P]POTrainer|nn\.GRU|nn\.Embedding)\b'
    r'|\b(?:pvp[/.]rl|training[/]data)(?:[/.\\]|\b)|["\x27](?:weights|[s]tate_dict|'
    r'[o]ptimizer_state_dict|[m]odel_state_dict|policy_weights)["\x27]\s*:)')
MAX_BYTES = 4 * 1024 * 1024


class Blocked(ValueError):
    """Stop before anything reaches the public repository."""


def git(*args, data=None):
    return subprocess.run(['git', *args], input=data, stdout=subprocess.PIPE, check=True).stdout


def git_text(*args):
    return git(*args).decode('utf8').strip()


def sbs_originals(tree):
    # Only the pinned names from the staged/committed lock can extend SBS.
    if SBS_LOCK not in tree:
        return {}
    oid = tree[SBS_LOCK]
    if int(git('cat-file', '-s', oid)) > MAX_BYTES:
        raise Blocked('引擎来源清单过大')
    raw = git('cat-file', 'blob', oid)
    if hashlib.sha256(raw).hexdigest() != SBS_LOCK_HASH:
        raise Blocked('C++ 上游来源清单与审核版本不符')
    return {'cpp/sbs/engine/' + name: digest for digest, name in
            (line.split('  ', 1) for line in raw.decode('ascii').splitlines())}


def validate_name(path, sbs=SBS):
    normalized = unicodedata.normalize('NFKC', path).casefold()
    if ('\\' in normalized or ':' in normalized or any(ord(c) < 32 or ord(c) == 127 for c in path)
            or any(part.endswith((' ', '.')) for part in normalized.split('/'))
            or (normalized not in PUBLIC_NAMES and PRIVATE.search(normalized))):
        raise Blocked('非公开路径或文件名异常 ' + repr(path))
    if normalized.startswith('cpp/') and path not in sbs:
        raise Blocked('未审核的 C++ 模块文件 ' + repr(path))
    if (path not in MEDIA and path not in SPECIAL and path not in sbs and
            PurePosixPath(normalized).suffix not in TEXT):
        raise Blocked('未审核的文件类型 ' + repr(path))


def validate_text(path, raw):
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        raise Blocked('禁止二进制或非 UTF-8 文件 ' + path) from None
    if '\0' in text or SECRETS.search(text):
        raise Blocked('疑似二进制、LFS 指针或凭据 ' + path)
    if path.startswith('cpp/sbs/') and CPP_SENSITIVE.search(text):
        raise Blocked('C++ 裁判包含非公开依赖或本机路径 ' + path)
    # Ignore rules intentionally spell the directories they exclude.
    if path != ".gitignore" and SENSITIVE.search(text):
        raise Blocked('疑似私有依赖、训练或模型数据 ' + path)


def entries(revision=None):
    index = revision is None
    listing = git('ls-files', '--stage', '-z') if index else git('ls-tree', '-r', '-z', revision)
    out = {}
    for entry in listing.rstrip(b'\0').split(b'\0'):
        if not entry:
            continue
        meta, raw_path = entry.split(b'\t', 1)
        mode, a, b = meta.decode('ascii').split()
        path = raw_path.decode('utf8')
        if mode not in ('100644', '100755') or (index and b != '0'):
            raise Blocked('不能发布未合并的文件、符号链接或子模块 ' + repr(path))
        if path.startswith('.githooks/') and mode != '100755':
            raise Blocked('Git 钩子缺少可执行权限 ' + path)
        out[path] = a if index else b
    return out


def check_tree(tree, checked):
    originals = sbs_originals(tree)
    sbs = SBS | originals.keys()
    missing = REQUIRED - tree.keys()
    if sbs.intersection(tree):
        missing.update(sbs.difference(tree))
    if missing:
        raise Blocked('缺少许可或防误传文件 ' + ', '.join(sorted(missing)))
    todo = {}
    for path, oid in tree.items():
        validate_name(path, sbs)
        if path in MEDIA:
            if MEDIA[path] != oid:
                raise Blocked('未经复核的二进制内容 ' + path)
        else:
            # Identical contents may appear under different validation rules.
            scope = 'sbs' if path in sbs else 'ignore' if path == '.gitignore' else 'text'
            # Keep the provenance check even when an identical blob is used elsewhere.
            if path in originals:
                scope = path
            if (oid, scope) not in checked:
                todo[oid, scope] = path
    if not todo:
        return
    # Read the index or commit blobs, never the possibly different worktree files.
    ids = ('\n'.join(oid for oid, _ in todo) + '\n').encode('ascii')
    sizes = git('cat-file', '--batch-check=%(objectsize)', data=ids).splitlines()
    if len(sizes) != len(todo):
        raise Blocked('Git 对象数量异常')
    for path, size in zip(todo.values(), sizes):
        if int(size) > MAX_BYTES:
            raise Blocked('超过公开文本大小上限，请先人工核对 ' + path)
    data = git('cat-file', '--batch', data=ids)
    pos = 0
    for (oid, scope), path in todo.items():
        end = data.index(b'\n', pos)
        key, kind, length = data[pos:end].split()
        if key.decode() != oid or kind != b'blob':
            raise Blocked('Git 对象异常 ' + path)
        pos = end + 1
        raw = data[pos:pos+int(length)]
        validate_text(path, raw)
        if path in originals and hashlib.sha256(raw).hexdigest() != originals[path]:
            if not raw.startswith(b'// Modified by AstraSeer '):
                raise Blocked('改写上游文件须保留修改标记 ' + path)
        pos += int(length) + 1
        checked.add((oid, scope))


def check_push(remote, url, updates):
    if remote != 'origin' or url.casefold().rstrip('/').removesuffix('.git') not in DESTINATIONS:
        raise Blocked('仅允许推送到指定的公开 origin')
    checked, commits = set(), set()
    for update in updates:
        local, new, target, old = update.split()
        if not new.strip('0'):
            raise Blocked('常规发布禁止删除远程引用')
        if not all(re.fullmatch('[0-9a-f]{40}', oid) for oid in (new, old)):
            raise Blocked('无效的 Git 对象名')
        if TAGS.fullmatch(target):
            if old.strip('0') or local != target or git_text('symbolic-ref', '--short', 'HEAD') != 'main':
                raise Blocked('只有总控可以发布新版本标签')
            tip = git_text('rev-parse', '--verify', new + '^{commit}')
            if tip != git_text('rev-parse', 'HEAD'):
                raise Blocked('新版本标签只能指向已核对的当前主线')
            if new != tip:
                validate_text(target, git('cat-file', 'tag', new))
        elif target.startswith('refs/heads/') and target[11:] in BRANCHES:
            tip = new
            if local == 'HEAD':
                local = git_text('symbolic-ref', 'HEAD')
            if local != target:
                raise Blocked('只能推送同名的公开开发分支')
            if old.strip('0'):
                git('merge-base', '--is-ancestor', old, new)
        else:
            raise Blocked('未经授权的公开分支或标签 ' + target)
        # Check every new commit, including private files removed before the final tip.
        # Existing public ancestors are not rewritten, and the tip is always checked.
        bounds = ['^' + old] if old.strip('0') else []
        commits.update(git_text('rev-list', tip, *bounds, '--not', '--remotes=origin').splitlines())
        commits.add(tip)
    for commit in sorted(commits):
        validate_text(commit, git('cat-file', 'commit', commit))
        check_tree(entries(commit), checked)
    print(f'公开推送已检查 {len(commits)} 个提交。')


def main(args):
    if args in ([], ['pre-commit'], ['release']):
        if args == ['pre-commit'] and git_text('branch', '--show-current') not in BRANCHES:
            raise Blocked('请选择自己的公开工作分支')
        tree = entries()
        check_tree(tree, set())
        if args == ['release']:
            git('diff', '--quiet', '--')
            if git('ls-files', '--others', '--exclude-standard', '-z'):
                raise Blocked('发布前请先核对未跟踪文件')
        print(f'已检查公开暂存区的 {len(tree)} 个文件。')
    elif len(args) == 3 and args[0] == 'pre-push':
        check_push(args[1], args[2], sys.stdin)
    elif len(args) == 2 and args[0] == 'tree':
        check_tree(entries(git_text('rev-parse', '--verify', '--end-of-options', args[1] + '^{commit}')), set())
        print('公开目录检查通过。')
    else:
        raise Blocked('使用 python -m tools.check_public [tree HEAD | release]')


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f'公开检查未通过。{error}')
