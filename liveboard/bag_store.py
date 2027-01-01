"""Local-only player builds. Replays retain the resolved stats, never a live file reference."""
import json
import os
from hashlib import sha256
from pathlib import Path

from PySide6.QtCore import QIODevice, QLockFile, QSaveFile


def empty():
    return dict(version=1, pets=[], team=[], gear=dict(suit=0, title=0, eye=0))


def default_path():
    base = os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local'
    return Path(base) / 'AstraSeer' / 'backpack.json'


def lineup(doc):
    """Validate the whole library, then take an ordered snapshot of the selected team."""
    from pvp import equipment
    if not isinstance(doc, dict) or type(doc.get('version')) is not int or doc['version'] != 1:
        raise ValueError('无法读取这个版本的背包，请检查文件或使用匹配的程序版本。')
    if (doc.keys() != {'version', 'pets', 'team', 'gear'} or not isinstance(doc['pets'], list)
            or not isinstance(doc['team'], list) or not isinstance(doc['gear'], dict)):
        raise ValueError('背包需要精灵列表、出战顺序和全队装备。')
    gear = doc['gear']
    if gear.keys() != {'suit', 'title', 'eye'} or any(type(v) is not int for v in gear.values()):
        raise ValueError('套装、称号和目镜需使用整数编号。')
    equipment.normalize([gear, {}])
    if doc['pets']:
        from pvp.bag_build import compile_member
    entries = {}
    for index, row in enumerate(doc['pets'], 1):
        if (not isinstance(row, dict) or row.keys() - {'key', 'uid', 'label', 'iv', 'effort', 'marks'}
                or type(row.get('uid')) is not int or not isinstance(row.get('label', ''), str)):
            raise ValueError(f'第 {index} 个方案的字段不正确。')
        key = row.get('key')
        if not isinstance(key, str) or not key.strip() or key in entries:
            raise ValueError(f'第 {index} 个方案缺少唯一标识或标识重复。')
        try:
            entries[key] = compile_member(row, gear, experimental=True, bake_eye=False)
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f'第 {index} 个方案有误。{exc}') from exc
    team = doc['team']
    if len(team) > 6 or any(not isinstance(k, str) or k not in entries for k in team):
        raise ValueError('出战队伍最多 6 只，且都应来自当前背包。')
    if len({entries[k]['uid'] for k in team}) != len(team):
        raise ValueError('同一只精灵只能选择一套方案出战。')
    return [entries[k] for k in team]


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError('背包文件包含重名字段。')
    return result


def _decode(blob):
    try:
        doc = json.loads(blob.decode('utf-8-sig'), object_pairs_hook=_unique)
        lineup(doc)
        return doc
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError('背包文件不是完整的 UTF-8 JSON。') from exc


def _atomic_write(path, data):
    output = QSaveFile(str(path))
    output.setDirectWriteFallback(False)
    if not output.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError(output.errorString())
    if output.write(data) != len(data):
        output.cancelWriting()
        raise OSError(output.errorString())
    if not output.commit():
        raise OSError(output.errorString())


def _bytes(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


class Backpack:
    """One edit session. Do not hold a process lock while the player edits a team."""
    def __init__(self, path=None):
        self.path = default_path() if path is None else Path(path)
        self.backup = self.path.with_suffix('.json.bak')
        self._opened = self._broken = False
        self._before = None

    def read(self):
        self._opened = False
        self._before = _bytes(self.path)
        self._broken = False
        try:
            doc = empty() if self._before is None else _decode(self._before)
        except ValueError:
            self._broken = True
            raise
        self._opened = True
        return doc

    def recovery(self):
        """Offer the last valid version. Do not change either file until explicit save."""
        if not self._broken:
            return None
        blob = _bytes(self.backup)
        if blob is None:
            return None
        doc = _decode(blob)
        self._opened = True
        return doc

    def save(self, doc):
        if not self._opened:
            raise ValueError('请先打开背包，确认内容后再保存。')
        team = lineup(doc)
        content = (json.dumps(doc, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode('utf8')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = QLockFile(str(self.path) + '.lock')
        if not lock.tryLock(100):
            raise OSError('背包文件正忙或目录不可写，请稍后重试。')
        try:
            if _bytes(self.path) != self._before:
                raise ValueError('背包在其他窗口已更改，请重新打开后再编辑。')
            if content != self._before:
                if self._before is not None:
                    backup = self.backup
                    if self._broken:
                        digest = sha256(self._before).hexdigest()[:16]
                        backup = self.path.with_suffix(f'.damaged-{digest}.json')
                    _atomic_write(backup, self._before)
                _atomic_write(self.path, content)
                self._before = content
                self._broken = False
        finally:
            lock.unlock()
        return team
