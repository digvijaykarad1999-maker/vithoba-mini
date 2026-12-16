#!/usr/bin/env python3
"""Vithoba MM-6 on the Mac mini: the memory, the brain against a stand-in Ollama (streaming, thinking aloud, a missing
model, Ollama off, stopping), remembering, the house, who may open it, BUFFER (the original river engine, if numpy is here) and its weather, air and headlines (from canned answers, no network), and the page
over real HTTP."""
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import vithoba_mini as V


class FakeOllama(BaseHTTPRequestHandler):
    S = None

    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        S = self.S
        if self.path == '/api/tags':
            return self._json(200, {'models': [{'name': n} for n in S.models]})
        if self.path == '/api/ps':
            return self._json(200, {'models': [{'name': n, 'size_vram': 37_000_000_000} for n in S.loaded]})
        self._json(404, {})

    def do_POST(self):
        S = self.S
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])) or b'{}')
        S.asked.append((self.path, body))
        if self.path == '/api/generate':
            S.loaded.add(body['model'])
            return self._json(200, {'done': True})
        if self.path != '/api/chat':
            return self._json(404, {})
        if body['model'] not in S.models:
            return self._json(404, {'error': 'model "%s" not found, try pulling it first' % body['model']})
        if body.get('think') and S.no_think:
            return self._json(400, {'error': '"%s" does not support thinking' % body['model']})
        S.loaded.add(body['model'])
        self.send_response(200); self.send_header('Content-Type', 'application/x-ndjson'); self.end_headers()
        parts = []
        if body.get('think'):
            parts += [{'message': {'role': 'assistant', 'content': '', 'thinking': t}} for t in ('Let me ', 'consider.')]
        parts += [{'message': {'role': 'assistant', 'content': t}} for t in S.reply]
        for p in parts:
            self.wfile.write((json.dumps(p) + '\n').encode()); self.wfile.flush()
            time.sleep(S.delay)
        self.wfile.write((json.dumps({'done': True, 'eval_count': 40, 'eval_duration': 2_000_000_000}) + '\n').encode())


class Stand:
    def __init__(self):
        self.models = ['qwen4:35b-a3b', 'qwen3.8:27b']
        self.loaded = set()
        self.asked = []
        self.no_think = False
        self.delay = 0.0
        self.reply = ['Namaskar', ', Digvijay.', ' **Ready.**']
        FakeOllama.S = self
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), FakeOllama)
        self.url = 'http://127.0.0.1:%d' % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        self.httpd.shutdown(); self.httpd.server_close()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Stand()
        self.app = V.App(self.tmp.name, ollama=V.Ollama(self.o.url), threaded=False)

    def tearDown(self):
        self.o.stop(); self.app.store.db.close(); self.tmp.cleanup()


class Memory(Base):
    def test_kept_and_found_again(self):
        s = self.app.store
        c = s.new_chat('Hello')
        s.add(c, 'user', 'hi'); s.add(c, 'assistant', 'hello', model='m', seconds=1.5, tokens=9)
        self.assertEqual([m['role'] for m in s.messages(c)], ['user', 'assistant'])
        self.assertEqual(s.chats()[0]['n'], 2)
        self.assertEqual(s.recent()[0]['q'], 'hi')
        s.put('profile', 'I am Digvijay'); self.assertEqual(s.get('profile'), 'I am Digvijay')
        a = s.remember('  my  sister is  Rhea '); b = s.remember('My sister is Rhea')
        self.assertEqual(a, b, 'the same thing is kept once')
        self.assertEqual(s.memories()[0]['text'], 'my sister is Rhea')
        s.forget(a); self.assertEqual(s.memories(), [])
        s.drop_chat(c); self.assertEqual(s.chats(), [])
        again = V.Store(Path(self.tmp.name) / 'data' / 'vithoba.db')           # it is all on disk
        self.assertEqual(again.get('profile'), 'I am Digvijay')


class Brain(Base):
    def test_asks_streams_and_keeps(self):
        b = self.app.brain
        self.app.store.put('profile', 'I run a school group and an art dealership.')
        self.app.store.remember('my favourite raga is Yaman')
        j = b.ask('Who am I?')
        self.assertTrue(j.done); self.assertEqual(j.error, '')
        self.assertEqual(j.say, 'Namaskar, Digvijay. **Ready.**')
        self.assertEqual(j.model, 'qwen4:35b-a3b', 'the first suggested model that is installed')
        self.assertEqual(j.rate, 20.0)
        path, body = self.o.asked[-1]
        self.assertEqual(body['keep_alive'], -1, 'the brain stays loaded')
        self.assertFalse(body['think'])
        sysmsg = body['messages'][0]['content']
        self.assertIn('school group', sysmsg); self.assertIn('raga is Yaman', sysmsg); self.assertIn('no internet', sysmsg)
        msgs = self.app.store.messages(j.chat)
        self.assertEqual([(m['role'], m['text']) for m in msgs], [('user', 'Who am I?'), ('assistant', 'Namaskar, Digvijay. **Ready.**')])
        self.assertEqual(msgs[1]['tokens'], 40)
        # the same conversation goes on, with what was said before
        j2 = b.ask('And again?', chat=j.chat)
        self.assertEqual(j2.chat, j.chat)
        self.assertEqual([m['role'] for m in self.o.asked[-1][1]['messages']], ['system', 'user', 'assistant', 'user'])
        self.assertEqual(self.app.store.chats()[0]['title'], 'Who am I?')

    def test_think_harder(self):
        j = self.app.brain.ask('Hard question', think=True)
        self.assertTrue(self.o.asked[-1][1]['think'])
        self.assertEqual(j.thinking, 'Let me consider.')
        self.assertEqual(self.app.store.messages(j.chat)[1]['thinking'], 'Let me consider.')

    def test_a_model_that_cannot_think_aloud_still_answers(self):
        self.o.no_think = True
        j = self.app.brain.ask('Hard question', think=True)
        self.assertEqual(j.error, ''); self.assertIn('Namaskar', j.say)

    def test_remember_that(self):
        j = self.app.brain.ask('Remember that the Jetson lives on the BenQ.')
        self.assertEqual([m['text'] for m in self.app.store.memories()], ['the Jetson lives on the BenQ'])
        self.assertIsNotNone(j.saved)
        self.app.brain.ask('remember: Airtel is slow')
        self.assertEqual(len(self.app.store.memories()), 2)
        self.app.brain.ask('Do you remember my name?')
        self.assertEqual(len(self.app.store.memories()), 2, 'a question about remembering is not a memory')

    def test_the_model_you_choose(self):
        code, r = self.app.route('POST', '/api/model', {}, {'model': 'qwen3.8:27b'})
        self.assertEqual((code, r['model']), (200, 'qwen3.8:27b'))
        self.assertIn('qwen3.8:27b', self.o.loaded, 'it is loaded straight away')
        self.assertEqual(self.app.brain.ask('hi').model, 'qwen3.8:27b')
        code, r = self.app.route('POST', '/api/model', {}, {'model': 'llama-nothing'})
        self.assertEqual(code, 400)

    def test_phases(self):
        b = self.app.brain
        b.look(force=True); self.assertEqual(b.phase(), 'asleep')
        b.warm(); self.assertEqual(b.phase(), 'idle')
        self.o.models = []
        b.look(force=True); self.assertEqual(b.phase(), 'missing')
        self.o.stop(); self.o = Stand()                              # (a fresh one for tearDown; the brain's is gone)
        b.look(force=True); self.assertEqual(b.phase(), 'down')
        j = b.ask('anyone there?')
        self.assertEqual(j.error, 'Ollama is not running on this Mac')
        self.assertTrue(self.app.store.messages(j.chat)[1]['origin'].startswith('error: '))

    def test_a_model_not_downloaded(self):
        self.app.store.put('model', 'qwen4:35b-a3b')
        self.o.models = ['qwen3.8:27b', 'qwen4:35b-a3b']
        b = self.app.brain
        b.look(force=True)
        self.o.models = ['qwen3.8:27b']                              # deleted meanwhile, before the brain looked again
        b.installed = ['qwen4:35b-a3b', 'qwen3.8:27b']; b.last_look = time.time()
        b.look = lambda force=False: None
        j = b.ask('hello')
        self.assertIn('not on this Mac yet', j.error)

    def test_one_question_at_a_time_and_stop(self):
        self.app.brain.threaded = True
        self.o.delay = 0.2; self.o.reply = ['a'] * 30
        j = self.app.brain.ask('long one')
        time.sleep(0.5)
        with self.assertRaises(RuntimeError):
            self.app.brain.ask('another')
        code, r = self.app.route('POST', '/api/ask', {}, {'text': 'another'})
        self.assertEqual(code, 409)
        self.app.brain.stop()
        for _ in range(50):
            if j.done:
                break
            time.sleep(0.1)
        self.assertTrue(j.done)
        self.assertLess(len(j.say), 30)
        self.assertEqual(self.app.store.messages(j.chat)[-1]['role'], 'assistant')


class Routes(Base):
    def test_everything_the_page_calls(self):
        a = self.app
        code, st = a.route('GET', '/api/state', {}, {})
        self.assertEqual(code, 200)
        self.assertEqual(st['build'], V.BUILD)
        self.assertEqual(st['brain']['installed'], ['qwen4:35b-a3b', 'qwen3.8:27b'])
        self.assertEqual(len(st['house']), len(V.DEFAULT_MACHINES))
        code, r = a.route('POST', '/api/ask', {}, {'text': 'Namaskar', 'from': 'fold'})
        self.assertEqual(code, 200)
        code, j = a.route('GET', '/api/job', {'id': r['job'], 'from': '9', 'tfrom': '0'}, {})
        self.assertEqual(j['text'], ', Digvijay. **Ready.**'[0:] if False else 'Namaskar, Digvijay. **Ready.**'[9:])
        self.assertTrue(j['done'])
        self.assertEqual(a.route('GET', '/api/job', {'id': 'nope'}, {})[0], 404)
        code, c = a.route('GET', '/api/chat', {'id': str(r['chat'])}, {})
        self.assertEqual(c['messages'][1]['origin'], 'fold')
        a.route('POST', '/api/chat/rename', {}, {'id': r['chat'], 'title': 'Greeting'})
        self.assertEqual(a.route('GET', '/api/chats', {}, {})[1]['chats'][0]['title'], 'Greeting')
        self.assertEqual(a.route('POST', '/api/ask', {}, {'text': '   '})[0], 400)
        a.route('POST', '/api/remember', {}, {'text': 'Wari Art is in Pune'})
        a.route('POST', '/api/profile', {}, {'profile': 'Director, collector.'})
        m = a.route('GET', '/api/memory', {}, {})[1]
        self.assertEqual((m['profile'], m['memories'][0]['text']), ('Director, collector.', 'Wari Art is in Pune'))
        a.route('POST', '/api/forget', {}, {'id': m['memories'][0]['id']})
        self.assertEqual(a.route('GET', '/api/memory', {}, {})[1]['memories'], [])
        a.route('POST', '/api/chat/delete', {}, {'id': r['chat']})
        self.assertEqual(a.route('GET', '/api/chats', {}, {})[1]['chats'], [])
        self.assertEqual(a.route('GET', '/api/nothing', {}, {})[0], 404)

    def test_the_house(self):
        import socket
        srv = socket.socket(); srv.bind(('127.0.0.1', 0)); srv.listen(5)
        port = srv.getsockname()[1]
        dead = socket.socket(); dead.bind(('127.0.0.1', 0)); dead_port = dead.getsockname()[1]; dead.close()
        code, r = self.app.route('POST', '/api/machines', {}, {'machines': [
            {'name': 'Here', 'host': '127.0.0.1', 'port': port}, {'name': 'Gone', 'host': '127.0.0.1', 'port': dead_port},
            {'name': 'No address', 'host': '', 'port': 22}, {'name': '', 'host': 'x'}, {'name': 'Bad port', 'host': '', 'port': 'x'}]})
        self.assertEqual([m['name'] for m in r['machines']], ['Here', 'Gone', 'No address', 'Bad port'])
        h = {m['name']: m for m in self.app.house.state()}
        self.assertTrue(h['Here']['ok']); self.assertFalse(h['Gone']['ok']); self.assertTrue(h['No address']['unset'])
        srv.close()

    def test_who_may_open_it(self):
        for ip in ('127.0.0.1', '192.168.1.24', '10.0.0.5', '100.75.93.56', '::1', '::ffff:192.168.1.5', 'fd7a:115c:a1e0::1'):
            self.assertTrue(V.allowed(ip), ip)
        for ip in ('8.8.8.8', '100.128.0.1', '2001:4860::1', 'garbage'):
            self.assertFalse(V.allowed(ip), ip)


class MacApps(Base):
    def test_lists_pins_and_icons(self):
        root = Path(self.tmp.name) / 'apps'
        for d, names in (('A', ['Safari', 'Zed', 'Notes']), ('B', ['Safari', 'Music'])):
            for n in names:
                (root / d / (n + '.app') / 'Contents').mkdir(parents=True)
        (root / 'A' / 'readme.txt').write_text('not an app')
        old = V.APP_DIRS
        V.APP_DIRS = [root / 'A', root / 'B', root / 'missing']
        try:
            a = self.app.apps
            names = [x['name'] for x in a.all()]
            self.assertEqual(names, ['Music', 'Notes', 'Safari', 'Zed'], 'sorted, each once, only .app folders')
            self.assertEqual([Path(p).stem for p in a.pins()], ['Safari', 'Music', 'Notes'], 'the default pins that exist')
            code, got = self.app.route('POST', '/api/pins', {}, {'pins': [str(root / 'A' / 'Zed.app'), 'rm -rf', 7]})
            self.assertEqual(got['pins'], [str(root / 'A' / 'Zed.app')])
            self.assertEqual(self.app.route('GET', '/api/apps', {}, {})[1]['pins'], [str(root / 'A' / 'Zed.app')])
            for bad in ('', 'relative/X.app', '/etc/passwd', str(root / 'A' / 'readme.txt'), str(root / 'A' / '..' / 'A' / 'Zed.app')):
                self.assertIsNone(a.icon(bad), bad)
            a.icon(str(root / 'A' / 'Zed.app'))                        # no icon inside: no picture, and no error
        finally:
            V.APP_DIRS = old


WEATHER = {'current': {'temperature_2m': 27.4, 'relative_humidity_2m': 38, 'apparent_temperature': 26.8, 'precipitation': 0.0,
                       'weather_code': 2, 'cloud_cover': 31, 'wind_speed_10m': 9.4, 'wind_direction_10m': 300},
           'daily': {'temperature_2m_max': [29.6], 'temperature_2m_min': [13.8], 'precipitation_probability_max': [3], 'uv_index_max': [6.1]}}
AIR = {'current': {'us_aqi': 118, 'pm2_5': 42.5, 'pm10': 71.0}}
RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>
<item><title>Road opens &amp;amp; traffic flows</title><link>https://example.com/a</link><pubDate>Fri, 11 Dec 2026 08:00:00 +0530</pubDate></item>
<item><title><![CDATA[<b>Second</b> story]]></title><link>https://example.com/b</link><pubDate>Fri, 11 Dec 2026 09:00:00 +0530</pubDate></item>
<item><title>No link here</title><link>javascript:alert(1)</link></item></channel></rss>"""
ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Atom one</title><link href="https://example.org/1"/><updated>2026-12-11T05:00:00Z</updated></entry></feed>"""


class Outside(unittest.TestCase):
    def test_weather_air_and_news(self):
        w = V.parse_weather(WEATHER)
        self.assertEqual((w['temp'], w['words'], w['wind_from'], w['high'], w['low']), (27.4, 'PARTLY CLOUDY', 'NW', 29.6, 13.8))
        a = V.parse_air(AIR)
        self.assertEqual((a['aqi'], a['words']), (118, 'UNHEALTHY FOR SOME'))
        self.assertEqual(V.parse_air({'current': {'us_aqi': 12}})['words'], 'GOOD')
        self.assertEqual(V.parse_air({})['aqi'], None)
        items = V.parse_feed(RSS, 'PUNE')
        self.assertEqual([i['title'] for i in items], ['Road opens & traffic flows', 'Second story'])   # no javascript: links
        self.assertTrue(all(i['ts'] for i in items))
        self.assertEqual(V.parse_feed(ATOM, 'WORLD')[0]['link'], 'https://example.org/1')

    def test_fetched_kept_and_failures_survived(self):
        with tempfile.TemporaryDirectory() as tmp:
            answers = {'air-quality-api': json.dumps(AIR).encode(), 'api.open-meteo.com': json.dumps(WEATHER).encode()}
            def fetch(url):
                for k, v in answers.items():
                    if k in url:
                        return v
                if 'bbc' in url:
                    raise OSError('no route')                     # one feed down: the rest still come in
                return RSS
            o = V.Outside(tmp, threaded=False, fetch=fetch)
            for what in ('weather', 'air', 'news'):
                o.refresh(what)
            st = o.state()
            self.assertEqual(st['weather']['temp'], 27.4); self.assertEqual(st['air']['aqi'], 118)
            self.assertEqual(len(st['news']), 2); self.assertEqual(st['news'][0]['title'], 'Second story')   # newest first, no repeats
            self.assertEqual(st['errors'], {})
            again = V.Outside(tmp, threaded=False, fetch=lambda u: (_ for _ in ()).throw(OSError('offline')))
            self.assertEqual(again.state()['weather']['temp'], 27.4)       # kept across a restart
            again.refresh('weather')
            self.assertEqual(again.state()['weather']['temp'], 27.4)       # a failed fetch keeps the last good one
            self.assertIn('weather', again.state()['errors'])


import river as RIVER


class Buffer(unittest.TestCase):
    def test_sun_and_moon(self):
        import datetime as dt
        rise, sset = RIVER.sun_times(dt.date(2026, 12, 11), tz=5.5)          # Pune: 06:57 and 18:01 that day
        self.assertAlmostEqual(rise, 6 + 57 / 60, delta=4 / 60); self.assertAlmostEqual(sset, 18 + 1 / 60, delta=4 / 60)
        new = dt.datetime(2024, 4, 8, 18, 21, tzinfo=dt.timezone.utc).timestamp()
        full = dt.datetime(2024, 4, 23, 23, 49, tzinfo=dt.timezone.utc).timestamp()
        self.assertLess(min(RIVER.moon_phase(new), 1 - RIVER.moon_phase(new)), .03)
        self.assertAlmostEqual(RIVER.moon_phase(full), .5, delta=.03)

    @unittest.skipUnless(RIVER.PROBLEM is None, 'numpy is not installed: BUFFER says so on the page')
    def test_the_river_road(self):
        import zlib
        r = RIVER.River()
        m = r.meta(640, 220)
        self.assertEqual(len(m['towns']), 12)                              # the twelve stops of the original road
        self.assertEqual([t['kind'] for t in m['towns']][:4], ['alandi', 'dehu', 'gadhi', 'pandharpur'])
        self.assertEqual(set(m['strips']), {'%s.%s' % (n, k) for n in ('far', 'mid', 'back', 'village', 'fore') for k in ('land',)}
                         | {'%s.river' % n for n in ('far', 'mid', 'back', 'village')})
        sky = r.picture(640, 220).sky()
        for png in (sky, r.strip(640, 220, 'village', 'land')):
            self.assertTrue(png.startswith(b'\x89PNG\r\n\x1a\n'))
            w, h = int.from_bytes(png[16:20], 'big'), int.from_bytes(png[20:24], 'big')
            i = png.index(b'IDAT'); n = int.from_bytes(png[i - 4:i], 'big')
            self.assertEqual(len(zlib.decompress(png[i + 4:i + 4 + n])), h * (w + 1))
        self.assertEqual(int.from_bytes(sky[16:20], 'big'), 640)
        self.assertIsNone(r.strip(640, 220, 'nothing', 'land'))
        with self.assertRaises(ValueError):
            r.picture(99999, 5)


class OverHTTP(Base):
    def test_the_page_and_the_api(self):
        srv = V.Server(('127.0.0.1', 0), V.handler_for(self.app))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = 'http://127.0.0.1:%d' % srv.server_address[1]
        try:
            with urllib.request.urlopen(base + '/') as r:
                page = r.read().decode()
            self.assertIn('VITHOBA', page); self.assertIn('/api/state', page)
            with urllib.request.urlopen(base + '/fonts/PixelifySans-600.ttf') as r:
                self.assertEqual(r.headers['Content-Type'], 'font/ttf')
            for js in ('/look.js', '/sky.js', '/river.js'):                      # the Stone & Inlay ornaments and the real sun and moon
                self.assertIn('src="%s"' % js, page)
                with urllib.request.urlopen(base + js) as r:
                    self.assertIn('javascript', r.headers['Content-Type']); self.assertGreater(len(r.read()), 2000)
            for bad in ('/../vithoba_mini.py', '/%2e%2e/vithoba_mini.py', '/nothing.html'):
                with self.assertRaises(urllib.error.HTTPError):
                    urllib.request.urlopen(base + bad)
            req = urllib.request.Request(base + '/api/ask', data=json.dumps({'text': 'hello'}).encode(), method='POST',
                                         headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req) as r:
                got = json.loads(r.read())
            self.assertIn('job', got)
            with urllib.request.urlopen(base + '/api/outside') as r:
                self.assertIn('place', json.loads(r.read()))
            req = urllib.request.Request(base + '/api/ask', data=b'not json', method='POST')
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(req)
            self.assertEqual(e.exception.code, 400)
        finally:
            srv.shutdown(); srv.server_close()


if __name__ == '__main__':
    unittest.main(verbosity=1)
