"""Decode the small OCR montage created by web/vision.js.

Only a layout, a name/skill vocabulary and ranges are assumed. PP, current HP,
max HP and turn are never taken from the reference book or a previous frame.
"""
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
import json
import re
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
WIDTH, HEIGHT = 1120, 760
SLOTS = (5, 1, 2, 3, 4)
SKILL_ROWS = (355, 470, 552, 634, 716)


def compact(text):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', str(text)))[:100]


def spelling(value):
    value = compact(value).translate(str.maketrans('徳爾薩爭靈戰鎮濛', '德尔萨争灵战镇濛'))
    return re.sub(r'[^\u3400-\u9fffA-Za-z0-9]', '', value).lower()


def _label(value):
    value = re.sub(r'(?i)^.*?L[VY][\.·,、:]?\d{1,3}', '', compact(value))
    return re.sub(r'[^\u3400-\u9fffA-Za-z0-9·-]', '', re.sub(r'[・‧•⋅●]', '·', value))


def plain_name(value):
    return _label(value).strip('·-')


@lru_cache(maxsize=1)
def roster():
    with (ROOT / 'data/roster/ranked120/facts.json').open(encoding='utf8') as f:
        book = {row['name']: row for row in json.load(f)}
    # Keep the archived ranking unchanged. Use the same panel and fifth-slot
    # metadata as the simulator, never the default loadout as an OCR result.
    from pvp.catalog import profile
    from pvp.terms import supplement
    for uid in supplement()['pets']:
        row = profile(int(uid), experimental=True)
        book[row['name']] = row
    return book


def match(text, names, is_skill=False):
    """Return a candidate only on an exact or unambiguous close match."""
    key = spelling(text)
    if not key:
        return None
    ranked = []
    for candidate in names:
        target = spelling(candidate)
        if target == key:
            return candidate
        if min(len(target), len(key)) < 3:
            continue
        score = SequenceMatcher(None, key, target, autojunk=False).ratio()
        # A shorter name can be a separate pet (圣光灵神 / 圣光灵神SP).
        # Keep the ambiguity check even when the shorter text is contained.
        ranked.append((score, candidate))
    ranked.sort(reverse=True)
    if not ranked:
        return None
    score, candidate = ranked[0]
    cutoff = .74 if is_skill else .78
    if score >= cutoff and (len(ranked) == 1 or score - ranked[1][0] >= .075):
        return candidate
    return None


def as_number(text):
    return compact(text).translate(str.maketrans('Oo〇Il|／', '000111/'))


def fraction(text, limit):
    text = as_number(text)
    # Never salvage only the tail of an unreadable number, e.g. 9?4/1013.
    hit = re.fullmatch(r'(?:(?:次数|体力|血量|HP|PP):?)?(\d{1,5})/(\d{1,5})', text)
    if not hit:
        return None, None
    a, b = map(int, hit.groups())
    return (a, b) if 0 <= a <= b <= limit and b else (None, None)


def percent(text):
    # Windows Chinese OCR can render a decimal point as a middle dot.
    digits = as_number(text).replace('·', '.').replace('、', '.')
    hit = re.fullmatch(r'(?:(?:敌方|对方|剩余|体力|血量|HP):?)*(\d{1,3}(?:[.,]\d{1,2})?)%', digits)
    if hit:
        v = hit[1].replace(',', '.')
        if float(v) <= 100:
            return float(v), len(v.split('.', 1)[1]) if '.' in v else 0
    return None, None


def _percent_conflict(fragment, value, digits):
    """A partial decimal cannot validate a surviving integer tail."""
    text = as_number(fragment)
    if not text:
        return False
    if digits == 0:
        return True
    tail = re.search(r'[.,·、](\d{1,2})%?$', text)
    if tail:
        return not f'{value:.{digits}f}'.endswith('.'+tail[1])
    return False


def read_turn(text):
    value = as_number(text)
    hits = list(re.finditer(r'(?<![\d.\-])(\d{1,3})(?:回|囬|輪)', value))
    if len(hits) != 1:
        return None
    # A dimmed 19 can look like 第]9 or 1?9. Do not treat the surviving
    # suffix as a turn. Decorations outside an intact label are harmless.
    prefix = value[:hits[0].start()]
    if not prefix.endswith('第') and ('第' in prefix or any(c.isdigit() for c in prefix)):
        return None
    turn = int(hits[0][1])
    return turn or None


def read_pet(raw):
    label = _label(raw)
    observed = label.strip('·-')
    book = roster()
    # A leading separator can expose only the tail of a longer title.
    # In particular, ·迹 must not be logged as a confirmed appearance of 迹.
    if label.startswith('·') and any(n.endswith('·' + observed) for n in book):
        observed = ''
    if re.search(r'(?i)首个|史上|直播|bilibili',observed):
        observed = ''
    name = observed if observed in book else match(observed, book)
    if not name:
        # The HUD level can survive plain_name as Lvh00, L归00 or just
        # letters. Retry against the book only, retaining the original text
        # and the lower confidence even if the remaining name is exact.
        suffix = re.fullmatch(r'(?i)(?:.{0,3}[0o口]{2}|[a-z0-9]{1,5})[·一-]?([\u3400-\u9fff].*)', observed)
        if suffix:
            name = match(suffix[1], book)
    known = book.get(name, {})
    if not re.search(r'[\u3400-\u9fff]', observed) or len(observed) > 12:
        observed = ''
    return {'name': name or observed or None, 'id': known.get('id'),
            'element': known.get('element'), 'raw_name': raw or None,
            'source': 'ocr' if name and spelling(observed) == spelling(name) else
                      'matched' if name else 'unverified' if observed else 'missing'}


def _banner_name(raw, pool):
    key = spelling(raw)
    if not key:
        return None
    exact, near = [], []
    for skill in pool:
        name = skill['name']
        target = spelling(name)
        if key == target:
            exact.append(name)
        elif (len(key) >= 4 and len(target) == len(key)
              and sum(a != b for a,b in zip(key,target)) == 1):
            near.append(name)
    choices = exact or near
    if len(choices) != 1:
        return None
    return choices[0], 'ocr' if exact else 'matched', raw


def read_banner(side, texts, owner):
    """Match all scales against this actor's full book, including fifth and follow-up moves."""
    pool = roster().get(owner, {}).get('skills', ())
    candidates = [c for text in texts if (c := _banner_name(text, pool))]
    if len({c[0] for c in candidates}) != 1:
        return None
    name, source, raw = next((c for c in candidates if c[1] == 'ocr'),candidates[0])
    if len(spelling(name)) == 1 and len(candidates) < 2:
        return None
    return dict(side=side, owner=owner, name=name, raw_name=raw, source=source)


@lru_cache(maxsize=1)
def _banner_owners():
    owners = {}
    for pet, entry in roster().items():
        for skill in entry['skills']:
            owners.setdefault(spelling(skill['name']),set()).add(pet)
    return owners


def distinctive_banner(event, texts):
    """A weak actor needs two exact readings of an unshared title."""
    key = spelling(event['name'])
    return (event['source'] == 'ocr' and len(key) >= 2
            and sum(spelling(v) == key for v in texts) >= 2
            and _banner_owners().get(key) == {event['owner']})


def read_skill(slot, raw, raw_pp, owner):
    pp, max_pp = fraction(raw_pp, 99)
    pool = roster().get(owner, {}).get('skills', [])
    # A fifth move and the regular four occupy different regions of this layout.
    options = {s['name']: s for s in pool if ('第五' in (s.get('role') or '')) == (slot == 5)}
    name = match(raw, options, True)
    # A weak candidate requires at least three aligned characters, the same
    # first character and a matching PP cap. Keep it explicitly unconfirmed.
    weak = False
    key = spelling(raw)
    if not name and len(key) >= 5 and max_pp:
        plausible = [n for n, sk in options.items()
                     if sk.get('pp') == max_pp and len(spelling(n)) == len(key)
                     and key[0] == spelling(n)[0]
                     and sum(a == b for a, b in zip(spelling(n), key)) >= len(key) - 2]
        if len(plausible) == 1:
            name = plausible[0]
            weak = True
    data = options.get(name, {})
    text = plain_name(raw)
    if not re.search(r'[\u3400-\u9fff]', text) or len(text) > 18:
        text = ''
    return {'slot': slot, 'name': name or text or None, 'pp': pp, 'max_pp': max_pp,
            'power': data.get('power'), 'priority': data.get('priority'), 'kind': data.get('kind'),
            'raw_name': raw or None, 'raw_pp': raw_pp or None,
            'source': 'candidate' if weak else 'ocr' if name and spelling(raw) == spelling(name) else
                      'matched' if name else 'unverified' if text else 'missing'}


def decode(lines, *, check_percent=False, visible_decimal=False):
    tokens, checks = [], []
    for line in lines:
        x = (line['x'] + .5 * line['w']) * WIDTH
        y = (line['y'] + .5 * line['h']) * HEIGHT
        if check_percent and 255 < x <= 644 and abs(y-232) <= 46:
            checks.append((x,compact(line['text'])))
        elif 0 <= x <= WIDTH and 0 <= y <= HEIGHT:
            tokens.append((x, y, compact(line['text'])))

    def field(mid, right=False, tolerance=39):
        words = [p for p in tokens if (p[0] > 644) == right and abs(p[1] - mid) <= tolerance]
        # The fifth skill wraps onto two lines. Do not invert them on OCR jitter.
        words.sort(key=lambda p: (int(mid == 355 and p[1] > 363), p[0]))
        return ''.join(p[2] for p in words)[:100]

    raw = {'turn': field(232, False, 46), 'me': field(40), 'enemy': field(130),
           'health': field(40, True), 'percent': field(130, True)}
    turn = read_turn(raw['turn'])
    me, enemy = read_pet(raw['me']), read_pet(raw['enemy'])
    me['hp'], me['max'] = fraction(raw['health'], 99999)
    me['pct'] = round(me['hp'] * 100 / me['max'], 3) if me['max'] else None
    enemy['pct'], enemy['digits'] = percent(raw['percent'])
    if check_percent:
        raw['percent_check'] = ''.join(t for x,t in sorted(checks))[:100]
        value, digits = percent(raw['percent_check'])
        if value is not None and enemy['pct'] is not None:
            if enemy['pct'] != value:
                enemy.update(pct=None, digits=None, percent_conflict=True)
            else:
                enemy['digits'] = max(digits, enemy['digits'])
        elif value is not None or enemy['pct'] is not None:
            partial = raw['percent'] if value is not None else raw['percent_check']
            if value is not None:
                enemy.update(pct=value, digits=digits)
            if _percent_conflict(partial, enemy['pct'], enemy['digits']):
                enemy.update(pct=None, digits=None, percent_conflict=True)
        # Both OCR crops may lose the same decimal, e.g. 3.3% -> 33%.
        if visible_decimal and enemy['digits'] == 0:
            enemy.update(pct=None, digits=None, percent_conflict=True)
    skills = [read_skill(slot, field(y, False, 65 if slot == 5 else 39),
                         field(y, True), me['name']) for slot, y in zip(SLOTS, SKILL_ROWS)]
    fields = [turn, me['name'], me['hp'], enemy['name'], enemy['pct']]
    for skill in skills:
        fields.extend([skill['name'], skill['pp']])
    # No state is created solely because a number or name was visible elsewhere.
    usable = (turn is not None and (me['hp'] is not None or enemy['pct'] is not None)
              and bool(me['name'] or enemy['name']))
    return {'turn': turn, 'me': me, 'enemy': enemy, 'skills': skills, 'status': 'unknown',
            'raw': raw, 'usable': usable, 'observed': sum(x is not None for x in fields),
            'total': len(fields)}
