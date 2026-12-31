"""Offline regression checks for detection, data origins and local serving."""
import io
import json
import struct
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from liveboard import reader, server


def word(text, x, y):
    return {'text': text, 'x': (x - 5) / 1120, 'y': (y - 5) / 760, 'w': 10 / 1120, 'h': 10 / 760}


def fixture():
    # Tokens and centres only. No screen pixels, browser profile or player ID.
    return [
        word('LV.100', 85, 40), word('狂沙之主・萨特', 267, 40), word('878/1121', 880, 40),
        word('Lv.300冰・柯尔徳!', 433, 130), word('100.0%', 849, 132),
        word('第36回合', 128, 234), word('百州禁', 146, 388), word('天驳', 144, 337),
        word('5/5', 778, 351), word('枯骨遗沙锁', 210, 469), word('5/5', 835, 469),
        word('日月合璧', 210, 553), word('次数20/20', 811, 552),
        word('万碛干山', 209, 636), word('5/5', 830, 634),
        word('濛若沙尘', 210, 715), word('5/5', 830, 716)]


class ScreenRead(unittest.TestCase):
    def test_shenliu_name_and_skill_vocabulary(self):
        actor = reader.read_pet('神流')
        self.assertEqual((actor['name'], actor['id'], actor['element'], actor['source']),
                         ('神流', 4982, '远古超能', 'ocr'))
        self.assertEqual(reader.read_pet('Lv100神流')['id'], 4982)
        self.assertEqual(reader.read_banner('enemy', ['神烬讨邪'], '神流')['source'], 'ocr')
        move = reader.read_skill(5, '拉卡伊神话', '', '神流')
        self.assertEqual((move['source'], move['power'], move['pp']), ('ocr', 160, None))
        self.assertNotEqual(reader.read_skill(1, '拉卡伊神话', '', '神流')['source'], 'ocr')

    def test_banner_uses_only_actor_and_text_including_short_fifth_and_follow_up(self):
        for owner,title in [('天奔流·东辉','静默'),('天奔流·东辉','狂浪之心'),
                            ('帝皇之戎','钺·破夜黎明'),('圣光莫妮卡','王·再见桃花源'),
                            ('圣光莫妮卡','王·圣语空心')]:
            raw = title.replace('·',' ')
            self.assertEqual(reader.read_banner('enemy',[raw,''],owner),
                             dict(side='enemy',name=title,raw_name=raw,source='ocr',owner=owner))
        self.assertEqual(reader.read_banner('me',['神昊涤荡',''],'圣光莫妮卡')['source'],'matched')
        self.assertEqual(reader.read_banner('me',['神昊涤荡','神灵涤荡'],'圣光莫妮卡')['source'],'ocr')
        self.assertEqual(reader.read_banner('me',['悼','悼'],'迹')['name'],'悼')

    def test_banner_drops_wrong_owner_ambiguous_partial_and_conflicting_reads(self):
        for owner,texts in [('帝皇之戎',['静默']), (None,['静默']),
                            ('天奔流·东辉',['静黔']), ('迹',['悼','']),
                            ('天奔流·东辉',['狂浪之心','大雨滂沱']),
                            ('天奔流·东辉',['天奔八式']),
                            ('圣光莫妮卡',['王·再见桃花']), ('涂蝶',['混色']),
                            ('极度冰凌·阿克希亚',['极度冰点'])]:
            self.assertIsNone(reader.read_banner('enemy',texts,owner),(owner,texts))

    def test_chinese_level_separator_keeps_exact_names_verified(self):
        pet=reader.read_pet('Lv、100混沌地王莱茵哈特')
        self.assertEqual((pet['name'],pet['source']),('混沌地王莱茵哈特','ocr'))
        self.assertEqual(pet['raw_name'],'Lv、100混沌地王莱茵哈特')
        self.assertEqual(reader.read_pet('L归00圣光莫妮卡')['source'],'matched')

    def test_damaged_level_prefix_is_removed_only_for_pet_matching(self):
        for raw, expected in [('L100无圣武','无极圣武'), ('fr无圣武','无极圣武'),
                              ('Lvh00万霆神律·雷伊','万霆神律·雷伊'),
                              ('L归00圣光莫妮卡','圣光莫妮卡'), ('0万霆神律雷伊','万霆神律·雷伊')]:
            with self.subTest(raw=raw):
                pet = reader.read_pet(raw)
                self.assertEqual((pet['name'],pet['source'],pet['raw_name']),(expected,'matched',raw))
        self.assertEqual(reader.read_pet('Lv.100极渊DS-001')['name'],'极渊DS-001')
        self.assertEqual(reader.read_pet('SP新的对手')['name'],'SP新的对手')

    def test_partial_title_is_not_a_verified_shorter_pet(self):
        for raw in ('·柯尔德','Lv.100·艾欧丽娅','·迹'):
            with self.subTest(raw=raw):
                pet = reader.read_pet(raw)
                self.assertIsNone(pet['id'])
                self.assertEqual(pet['raw_name'],raw)
        for clean in ('迹','圣光灵神SP','艾欧丽娅','卫岳','极渊DS-001'):
            self.assertEqual(reader.read_pet('Lv.100'+clean)['name'],clean)

    def test_montage(self):
        got = reader.decode(list(reversed(fixture())))
        self.assertTrue(got['usable'])
        self.assertEqual((got['observed'], got['total'], got['turn']), (15, 15, 36))
        self.assertEqual((got['me']['id'], got['me']['hp'], got['me']['max']), (4354, 878, 1121))
        self.assertEqual((got['enemy']['id'], got['enemy']['pct'], got['enemy']['digits']), (3886, 100, 1))
        self.assertEqual(got['status'], 'unknown')
        self.assertNotIn('max', got['enemy'])
        self.assertNotIn('win_rate', got)
        self.assertEqual([s['pp'] for s in got['skills']], [5, 5, 20, 5, 5])
        self.assertEqual([s['name'] for s in got['skills']],
                         ['天驳百洲禁', '枯骨遗沙镇', '日月合璧', '万碛千山', '濛若沙尘'])
        self.assertEqual(got['skills'][0]['source'], 'matched')
        self.assertEqual(got['skills'][2]['priority'], 3)
        self.assertEqual(got['skills'][0]['raw_name'], '天驳百州禁')

    def test_do_not_fill_pp_from_wiki(self):
        got = reader.decode([v for v in fixture() if '次数' not in v['text']])
        self.assertTrue(got['usable'])
        self.assertEqual(got['observed'], 14)
        self.assertIsNone(got['skills'][2]['pp'])
        self.assertIsNone(got['skills'][2]['max_pp'])

    def test_ranges_and_format(self):
        self.assertEqual(reader.fraction('0 / ５', 99), (0, 5))
        self.assertEqual(reader.fraction('０ ／ １１２１', 99999), (0, 1121))
        for raw in ('11/10', '0/0', '20/20/2', '125/500', '120/20', '-1/5', '5/5 4/5',
                    '4&1/5', '7?2/10', '2/5字9'):
            self.assertEqual(reader.fraction(raw, 99), (None, None))
        self.assertEqual(reader.percent('剩余０.０％'), (0., 1))
        self.assertEqual(reader.percent('78,34%'), (78.34, 2))
        self.assertEqual(reader.percent('100·0%'), (100., 1))
        self.assertEqual(reader.percent('37·2%'), (37.2, 1))
        for raw in ('-1%', '100.1%', '198%', '80', '9999%', '0.003%', '15%20%',
                    '5&8%', '4?0%', '58·x8%', '5字8%', '3%7', '6−3%'):
            self.assertIsNone(reader.percent(raw)[0], raw)
        for raw in ('第0回合', '1024回合', '36/49', '5', '敌方 100%'):
            self.assertIsNone(reader.read_turn(raw))
        self.assertEqual(reader.read_turn('第 8 回合'), 8)

    def test_clipped_turn_must_not_be_read_as_a_single_digit(self):
        for raw in ('第]9回合《', '第1?9回合', '第口9回合', '1?9回合', '第19回合第20回合'):
            with self.subTest(raw=raw):
                self.assertIsNone(reader.read_turn(raw))
        for raw in ('》第19回合飞', '19回合', '第 I9 回合', '第19囬合'):
            self.assertEqual(reader.read_turn(raw), 19)

    def test_weak_match_is_explicit(self):
        result = reader.read_skill(1, '枯胥遗沙锁', '4/5', '狂沙之主·萨特')
        self.assertEqual(result['source'], 'candidate')
        self.assertEqual(result['raw_name'], '枯胥遗沙锁')
        self.assertIsNone(reader.read_skill(3, '', '5/5', '狂沙之主·萨特')['name'])
        self.assertIsNone(reader.match('盖亚', ['灭战神决·盖亚', '圣甲·盖亚']))

    def test_no_signal(self):
        for sample in ([], [word('第3回合', 130, 230)], [word('敌方 100%', 742, 130)],
                       [word('11.6%', 806, 300), word('36/49', 130, 230)]):
            self.assertFalse(reader.decode(sample)['usable'])

    def test_outside_book_and_zero(self):
        result = reader.decode([word('Lv.100 新的对手', 200, 132), word('0.0%', 780, 132),
                                 word('第17回合', 125, 228), word('0/5', 803, 469)])
        self.assertTrue(result['usable'])
        self.assertEqual(result['enemy']['name'], '新的对手')
        self.assertEqual(result['enemy']['source'], 'unverified')
        self.assertEqual(result['enemy']['pct'], 0)
        self.assertEqual(result['skills'][1]['pp'], 0)

    def test_optional_tsv(self):
        text = 'level\tleft\ttop\twidth\theight\ttext\n5\t10\t200\t200\t50\t第17回合\n'
        self.assertEqual(reader.decode(server.parse_tsv(text))['turn'], 17)


class LocalOnly(unittest.TestCase):
    """Exercise the handler without opening a socket or the user's screen."""
    def setUp(self):
        self.engine = SimpleNamespace(label='test', command=['test'], error='', lock=threading.Lock(),
                                      recognize=lambda _: fixture())
        self.app = SimpleNamespace(authority='127.0.0.1:49991', engine=self.engine, key='test-only')
        self.png = b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' + struct.pack('>II',1120,760) + bytes(9)

    def request(self, path, body=None, host=None, origin=None, key='test-only', content_type='image/png'):
        host = host or self.app.authority
        headers = f"Host: {host}\r\n"
        method = 'GET' if body is None else 'POST'
        if body is not None:
            origin = origin or 'http://' + self.app.authority
            headers += f"Origin: {origin}\r\nX-Hud-Key: {key}\r\nContent-Type: {content_type}\r\n"
            headers += f"Content-Length: {len(body)}\r\n"
        raw = f"{method} {path} HTTP/1.0\r\n{headers}\r\n".encode() + (body or b'')
        output = io.BytesIO()
        request = SimpleNamespace(makefile=lambda *a: io.BytesIO(raw), settimeout=lambda n: None,
                                  sendall=output.write)
        server.Handler(request, ('127.0.0.1', 56789), self.app)
        head, data = output.getvalue().split(b'\r\n\r\n', 1)
        self.assertIn(b'Cache-Control: no-store', head)
        return int(head.split(b' ')[1]), data

    def test_only_listed_files(self):
        for asset in server.ASSETS:
            code, page = self.request(asset)
            self.assertEqual(code, 200)
            self.assertGreater(len(page), 80)
        code, body = self.request('/api/info')
        self.assertEqual(code, 200)
        self.assertEqual(set(json.loads(body)), {'engine', 'error', 'gameWindow', 'key', 'roster'})
        self.assertEqual(self.request('/api/odds', b'{}', content_type='application/json')[0], 403)
        for path in ('/../start.py', '/.git/config', '/reader.py', '/api/read'):
            self.assertEqual(self.request(path)[0], 404)
        self.assertEqual(self.request('/', host='example.test')[0], 403)

    def test_montage_and_origin(self):
        path = '/api/read'
        self.assertEqual(self.request(path, self.png, key='')[0], 403)
        self.assertEqual(self.request(path, self.png, origin='https://example.test')[0], 403)
        self.assertEqual(self.request(path, self.png, content_type='image/jpeg')[0], 415)
        self.assertEqual(self.request(path, bytes(50))[0], 400)
        self.assertEqual(self.request(path, b'')[0], 413)
        self.assertFalse(server.is_montage(self.png[:16] + bytes(20)))
        with self.engine.lock:
            self.assertEqual(self.request(path, self.png)[0], 429)
        status, data = self.request(path, self.png)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data)['turn'], 36)

    @patch('liveboard.server.windows.detect')
    def test_windows_at_start_and_when_refreshed(self, detect):
        empty = dict(state='ok', count=0, minimized=0)
        found = dict(state='ok', count=2, minimized=1)
        detect.side_effect = [empty, found]
        self.assertEqual(json.loads(self.request('/api/info')[1])['gameWindow'], empty)
        self.assertEqual(json.loads(self.request('/api/window')[1]), found)
        self.assertEqual(self.request('/api/window', host='example.test')[0], 403)
        self.assertEqual(detect.call_count, 2)

    def test_unavailable_ocr(self):
        self.engine.command = None
        self.assertEqual(self.request('/api/read', self.png)[0], 503)


if __name__ == '__main__':
    unittest.main()

