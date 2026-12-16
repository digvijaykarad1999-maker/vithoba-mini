#!/usr/bin/env python3
"""Vithoba MM-7 on the Mac mini: 7 TODAY (capture and filing, today's three, focus, the week, the review), the memory, the brain against a stand-in Ollama (streaming, thinking aloud, a missing
model, Ollama off, stopping), remembering, the house, who may open it, BUFFER (the original river engine, if numpy is here) and its weather, air and headlines (from canned answers, no network), and the page
over real HTTP."""
import json
import re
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
        if body.get('stream') is False:                    # one short answer (filing, choosing the three)
            said = S.once(body) if callable(S.once) else S.once
            return self._json(200, {'message': {'role': 'assistant', 'content': said if isinstance(said, str) else json.dumps(said)}, 'done': True})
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
        self.once = {'venture': 'UNSURE'}
        FakeOllama.S = self
        self.httpd = ThreadingHTTPServer(('127.0.0.1', 0), FakeOllama)
        self.url = 'http://127.0.0.1:%d' % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        self.httpd.shutdown(); self.httpd.server_close()


def num(body, text):
    """The number the brain is shown for a plate item."""
    m = re.search(r'^(\d+)\. \[[^\]]*\] ' + re.escape(text), body['messages'][1]['content'], re.M)
    return int(m.group(1)) if m else 0


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.o = Stand()
        self.app = V.App(self.tmp.name, ollama=V.Ollama(self.o.url), threaded=False)

    def tearDown(self):
        self.o.stop(); self.app.store.db.close(); self.tmp.cleanup()


class Today(Base):
    def test_capture_filed_by_words_by_you_and_by_the_brain(self):
        w = self.app.work
        self.assertEqual([v['name'] for v in w.ventures()], ['SDE', 'Vishanti Gurukul', 'flo101', 'Dimiverse'])
        a = w.capture('Call the Dimiverse investors about the deck')
        self.assertEqual((a['venture'], a['filed']), ('dimiverse', 'words'))
        self.assertEqual(w.capture('flo101: fix onboarding copy')['venture'], 'flo101')
        self.assertEqual(w.capture('send fees list to parents #gurukul')['venture'], 'vishanti')
        self.assertEqual(w.capture('flo101 and dimiverse joint call')['venture'], '', 'two ventures named: the brain is asked (and here it is unsure)')
        n = len(self.o.asked)
        self.assertEqual(w.capture('Book the hall', venture='vishanti')['filed'], 'you')
        self.assertEqual(len(self.o.asked), n, 'chosen by him: the brain is not asked')
        self.o.once = {'venture': 'Vishanti Gurukul'}
        b = w.capture('Plan the parents meeting for the new term')
        self.assertEqual((b['venture'], b['filed']), ('vishanti', 'brain'))
        path, body = self.o.asked[-1]
        self.assertFalse(body['stream']); self.assertFalse(body['think'])
        self.assertIn('UNSURE', json.dumps(body['format']), 'it may say it cannot tell')
        self.assertIn('Dimiverse (startup, Delhi)', body['messages'][1]['content'])
        self.o.once = {'venture': 'UNSURE'}
        self.assertEqual(w.capture('buy a new kettle')['venture'], '', 'unsure stays unfiled')
        self.o.once = 'not json at all'
        self.assertEqual(w.capture('something odd')['venture'], '', 'a muddled answer leaves it unfiled')
        self.o.models = []
        self.assertEqual(w.capture('when the brain is away')['filed'], '', 'no brain: unfiled, nothing lost')
        c = w.change(b['id'], venture='flo101')
        self.assertEqual((c['venture'], c['filed']), ('flo101', 'you'))
        self.assertRaises(ValueError, w.capture, '   ')
        self.assertRaises(ValueError, w.change, b['id'], venture='nowhere')

    def test_todays_three(self):
        w = self.app.work
        ids = [w.capture('thing %d sde' % i)['id'] for i in range(5)]
        for i in ids[:3]:
            w.pick(i)
        self.assertRaises(ValueError, w.pick, ids[3])
        self.assertEqual([x['id'] for x in w.three()], ids[:3])
        w.change(ids[0], state='done')
        self.assertEqual(len(w.three()), 3, 'a done one stays in the three for the day')
        self.assertEqual([x['id'] for x in w.done_on(w.today())], [ids[0]])
        w.pick(ids[1], False)
        w.pick(ids[3])
        self.assertEqual([x['id'] for x in w.three()], [ids[0], ids[2], ids[3]])
        w.clock = lambda: time.time() + 86400
        self.assertEqual(w.three(), [], 'a new day starts with none')
        self.assertEqual(len(w.plate()), 4, 'the unfinished ones are still on the plate')

    def test_the_brain_suggests_the_three(self):
        w = self.app.work
        a = w.capture('sde: review the pull requests'); b = w.capture('dimiverse: pitch deck v2')
        c = w.capture('gurukul: timetable'); d = w.capture('flo101: hiring post')
        w.pick(a['id']); w.change(a['id'], state='done'); w.pick(b['id'])
        self.o.once = lambda body: {'picks': [{'n': 999, 'why': 'not a real one'}, {'n': '#%d' % num(body, 'gurukul: timetable'), 'why': 'quiet all week'},
                                              {'n': num(body, 'flo101: hiring post'), 'why': 'waiting on you'},
                                              {'n': num(body, 'dimiverse: pitch deck v2'), 'why': 'extra'}], 'note': 'Start with the timetable.'}
        self.assertTrue(w.suggest())
        th = w.three()
        self.assertEqual([x['id'] for x in th], [a['id'], c['id'], d['id']], 'the done one stays; two free slots filled; unknown ids ignored')
        self.assertEqual(th[1]['why'], 'quiet all week')
        self.assertEqual(w.said, 'Start with the timetable.')
        self.assertIn('Choose 2 thing(s)', self.o.asked[-1][1]['messages'][1]['content'])
        w.pick(c['id'], False); w.pick(d['id'], False)
        e = w.capture('vishanti: fee draft', due=time.strftime('%Y-%m-%d'))
        self.o.once = {'picks': [{'id': 'the timetable'}], 'note': ''}
        w.suggest()
        th = w.three()
        self.assertEqual(len(th), 3, 'an answer it cannot use: Vithoba chooses by rule, so the button always gives three')
        self.assertEqual(th[1]['id'], e['id'], 'what is due today first'); self.assertIn('due', th[1]['why'])
        self.assertIn('Chosen by', w.said)
        self.o.once = ''
        w.pick(th[1]['id'], False); w.pick(th[2]['id'], False)
        w.suggest()
        self.assertEqual(len(w.three()), 3, 'and when the brain says nothing at all')

    def test_focus_and_the_week(self):
        w = self.app.work
        t = [time.time()]
        w.clock = lambda: t[0]
        self.assertRaises(ValueError, w.start, 'nowhere', 25)
        self.assertRaises(ValueError, w.start, 'sde', 2)
        w.start('flo101', 25)
        t[0] += 10 * 60
        self.assertEqual(w.brief()['focus']['name'], 'flo101')
        self.assertEqual(w.brief()['focus']['left'], 15 * 60)
        self.assertIn('focus session on flo101', self.app.brain.system(), 'the brain knows')
        w.start('sde', 50)                                   # switching closes the first one
        t[0] += 60 * 60                                      # and the second runs out by itself
        self.assertIsNone(w.running())
        self.assertEqual(w.brief()['finished']['minutes'], 50)
        wk = {r['id']: r for r in w.week()['ventures']}
        self.assertEqual((wk['flo101']['minutes'], wk['sde']['minutes'], wk['dimiverse']['minutes']), (10, 50, 0))
        self.assertIn(w.week()['quiet'], ('vishanti', 'dimiverse'))
        w.start('vishanti', 25); t[0] += 5 * 60; w.stop()
        self.assertEqual({r['id']: r['minutes'] for r in w.week()['ventures']}['vishanti'], 5)
        self.assertEqual(w.week()['quiet'], 'dimiverse')
        t[0] += 8 * 86400
        self.assertEqual(w.week()['total'], 0, 'a week later, a fresh week')

    def test_ventures_change_and_the_review(self):
        w = self.app.work
        x = w.capture('dimiverse: cap table')
        vs = w.ventures()
        vs[0]['name'] = 'SDE (day job)'; vs = [v for v in vs if v['id'] != 'dimiverse'] + [{'name': 'Odysseus', 'words': 'odysseus, ody'}]
        out = w.set_ventures(vs)
        self.assertEqual([v['id'] for v in out], ['sde', 'vishanti', 'flo101', 'odysseus'])
        self.assertEqual(out[3]['words'], ['odysseus', 'ody'])
        self.assertEqual(w.item(x['id'])['venture'], '', 'a venture taken away leaves its things unfiled, not lost')
        self.assertEqual(w.capture('ody: new map')['venture'], 'odysseus')
        w.capture('flo101: fix the signup'); w.start('flo101', 25)
        j = w.review()
        self.assertTrue(j.done)
        sysmsg = self.o.asked[-1][1]['messages'][0]['content']
        self.assertIn('EVENING REVIEW', sysmsg); self.assertIn('flo101', sysmsg); self.assertIn('STILL ON HIS PLATE', sysmsg)
        r = w.last_review()
        self.assertEqual(r['text'], 'Namaskar, Digvijay. **Ready.**')
        self.assertTrue(self.app.store.chat(r['chat'])['title'].startswith('Evening review'), 'kept in ASK')

    def test_the_page_calls(self):
        a = self.app
        code, st = a.route('POST', '/api/work/capture', {}, {'text': 'flo101 investor update', 'today': True})
        self.assertEqual(code, 200); self.assertEqual(st['captured']['venture'], 'flo101'); self.assertEqual(len(st['three']), 1)
        iid = st['captured']['id']
        self.assertEqual(a.route('POST', '/api/work/item', {}, {'id': iid, 'state': 'done'})[1]['three'][0]['state'], 'done')
        self.assertEqual(a.route('POST', '/api/work/item', {}, {'id': 12345, 'state': 'done'})[0], 404)
        self.assertEqual(a.route('POST', '/api/work/focus', {}, {'venture': 'sde', 'minutes': 50})[1]['focus']['name'], 'SDE')
        self.assertEqual(a.route('GET', '/api/state', {}, {})[1]['work']['focus']['planned'], 50)
        self.assertIsNone(a.route('POST', '/api/work/stop', {}, {})[1]['focus'])
        self.assertEqual(a.route('POST', '/api/work/focus', {}, {'venture': 'sde', 'minutes': 'x'})[0], 400)
        self.assertEqual(a.route('POST', '/api/work/pick', {}, {'id': iid, 'on': False})[1]['three'], [])
        self.assertEqual(a.route('POST', '/api/work/review', {}, {})[0], 200)
        self.assertEqual(a.route('POST', '/api/work/nothing', {}, {})[0], 404)
        g = a.route('GET', '/api/work', {}, {})[1]
        for k in ('ventures', 'three', 'plate', 'done', 'week', 'review', 'lengths', 'suggesting'):
            self.assertIn(k, g)


class Acting(Base):
    """MM-10: the docket, suggestions, and doing what he says; mail only ever sent from SEND NOW."""
    def setUp(self):
        super().setUp()
        self.sent = []
        self.app.act.sender = lambda **k: self.sent.append(k)
        self.app.act._accounts = lambda: [{'name': 'Google', 'addresses': ['me@gmail.com']}]
        st = self.app.store
        st._w("INSERT INTO mail(mid, sender, subject, at, kind, state, account) VALUES('<v1>', 'vinayak kshirsagar <vinayak.k@mitskillsindia.edu.in>', 'Re: Offer', ?, 'task', 'sorted', 'Google')", (time.time() - 3600,))
        st._w("INSERT INTO mail(mid, sender, subject, at, kind, state) VALUES('<s1>', 'Shop <deals@e.shop.com>', 'Sale', ?, 'ignore', 'sorted')", (time.time(),))

    def test_the_docket_reaches_the_brain_and_a_seed_is_read_once(self):
        import act as A
        st = self.app.store
        self.app.act.set_docket('SDE is the School of Distance Education. Avneer: avneer@flo101.in')
        self.assertIn('School of Distance Education', self.app.brain.system())
        self.assertNotIn('School of Distance Education', self.app.brain.system(work=False))
        st.put('docket', None)
        (Path(self.tmp.name) / 'data').mkdir(exist_ok=True)
        (Path(self.tmp.name) / 'data' / 'docket.seed.md').write_text('# DOCKET from Claude')
        a = A.Act(st, self.app.work, self.app.mail, self.app.brain, self.tmp.name, threaded=False)
        self.assertEqual(a.docket(), '# DOCKET from Claude')
        (Path(self.tmp.name) / 'data' / 'docket.seed.md').write_text('# DOCKET, Claude adds Slack')
        A.Act(st, self.app.work, self.app.mail, self.app.brain, self.tmp.name, threaded=False)
        self.assertEqual(st.get('docket'), '# DOCKET, Claude adds Slack', 'a newer docket from Claude replaces an unchanged one')
        a.set_docket('his own edit')
        (Path(self.tmp.name) / 'data' / 'docket.seed.md').write_text('# DOCKET, third')
        A.Act(st, self.app.work, self.app.mail, self.app.brain, self.tmp.name, threaded=False)
        self.assertEqual(st.get('docket'), 'his own edit', 'never written over once he has edited it')
        self.assertIn('mitindia.com', self.app.mail.circle())

    def test_a_mail_is_a_draft_until_send_now(self):
        a = self.app.act
        self.o.once = lambda body: {'kind': 'mail', 'answer': '', 'task': '', 'venture': 'SDE', 'to_name': 'Vinayak Kshirsagar',
                                    'to': 'vinayak@madeup.com', 'cc': ['someone@nowhere.org'], 'subject': 'Shankar joining',
                                    'body': 'Dear Vinayak, ... Digvijay'}
        a.order('mail Vinayak to confirm Shankar joins on 5 January')
        asked = self.o.asked[-1][1]['messages'][1]['content']
        self.assertIn('vinayak.k@mitskillsindia.edu.in', asked); self.assertNotIn('deals@e.shop.com', asked, 'machine mail is not offered as a person')
        o = a.state()['order']
        self.assertEqual(o['kind'], 'mail'); self.assertIn('Nothing is sent', o['answer'])
        d = a.draft(o['draft'])
        self.assertEqual(d['to_addr'], 'vinayak.k@mitskillsindia.edu.in', 'a made-up address is replaced by the one he has mail from')
        self.assertEqual(d['cc'], '', 'an unknown cc is dropped'); self.assertEqual(d['sender'], 'me@gmail.com')
        self.assertEqual(self.sent, [])
        code, _ = self.app.route('POST', '/api/work/send', {}, {'id': d['id']})
        self.assertEqual(code, 403); self.assertEqual(self.sent, [], 'SEND alone sends nothing')
        self.app.route('POST', '/api/work/draft', {}, {'id': d['id'], 'subject': 'Shankar · joining date'})
        code, st = self.app.route('POST', '/api/work/send', {}, {'id': d['id'], 'really': True})
        self.assertEqual(code, 200)
        self.assertEqual(self.sent, [{'to': ['vinayak.k@mitskillsindia.edu.in'], 'cc': [], 'subject': 'Shankar · joining date',
                                      'body': 'Dear Vinayak, ... Digvijay', 'sender': 'me@gmail.com', 'send': True}])
        self.assertEqual(a.draft(d['id'])['state'], 'sent')
        self.assertEqual(self.app.route('POST', '/api/work/send', {}, {'id': d['id'], 'really': True})[0], 400, 'never twice')

    def test_mail_myself_goes_only_to_his_own_address(self):
        a = self.app.act
        a.set_docket('Not his: digvijay.karad@mitindia.com (made for him, unused).')
        self.o.once = {'kind': 'mail', 'answer': '', 'task': '', 'venture': 'NONE', 'to_name': 'me',
                       'to': 'digvijay.karad@mitindia.com', 'cc': [], 'subject': 'Hi', 'body': 'Just saying hi.'}
        a.order('mail myself saying hi')
        asked = self.o.asked[-1][1]['messages'][1]['content']
        self.assertIn('HIS OWN ADDRESSES (only these are his): me@gmail.com', asked)
        self.assertNotIn('digvijay.karad@mitindia.com', a.known())
        self.assertEqual(a.draft(a.state()['order']['draft'])['to_addr'], 'me@gmail.com')
        self.o.once = dict(self.o.once, to_name='Digvijay Karad', to='digvijay@wariart.com')
        a.order('mail me at Wari Art')
        self.assertEqual(a.draft(a.state()['order']['draft'])['to_addr'], 'digvijay@wariart.com')
        self.o.once = dict(self.o.once, to_name='', to='digvijay.karad@mitindia.com')
        a.order('mail that mitindia address')
        self.assertEqual(a.draft(a.state()['order']['draft'])['to_addr'], '', 'never the address that is not his')

    def test_a_slow_brain_never_leaves_him_waiting_forever(self):
        import act as A
        a = self.app.act
        a._accounts = lambda: (_ for _ in ()).throw(TimeoutError('Mail is busy'))
        a.accts, a.accts_at = [], 0
        def slow(*x, **k):
            raise TimeoutError('timed out')
        a._ask = slow
        a.order('mail myself saying hi')
        o = a.state()['order']
        self.assertFalse(o['busy']); self.assertIn('took longer than %d s' % A.ORDER_WAIT, o['answer'])
        self.assertFalse(a.state()['doing'])
        a.doing, a.turn = True, 7                                # he stops waiting: the bar is his again at once
        self.app.route('POST', '/api/work/stopwait', {}, {})
        self.assertFalse(a.doing); self.assertIn('Stopped waiting', a.state()['order']['answer'])
        s = self.app.brain.system()
        self.assertTrue(s.rstrip().split('\n')[-1].startswith('It is now'), 'the time comes last so the rest stays cached')
        self.assertLess(s.find('THE DOCKET'), max(s.find('HIS WORK'), len(s)))

    def test_one_place_to_ask_sees_mail_and_slack_and_drafts(self):
        a, b, st = self.app.act, self.app.brain, self.app.store
        st._w("INSERT INTO archive(mid, sender, subject, at, body) VALUES('<a1>', 'Suhrud <suhrud@mitsde.com>', 'LSC onboarding SOP v1.1', ?, 'The partner signs the MOU before ERP access.')", (time.time() - 86400,))
        calls, t = [], time.time()
        said = {'D1': [{'ts': '%.6f' % (t - 600), 'user': 'UV', 'text': 'Need your nod on the Gurukul franchise MOU today'}],
                'C1': [{'ts': '%.6f' % (t - 900), 'user': 'UV', 'text': '<@UME> GEMS benchmark deck is up &amp; ready'},
                       {'ts': '%.6f' % (t - 800), 'subtype': 'channel_join', 'user': 'UV', 'text': 'joined'}]}
        def fake(method, params, token):
            calls.append(method)
            if method == 'auth.test':
                return {'ok': True, 'user_id': 'UME', 'team': 'MIT'}
            if method == 'users.list':
                return {'ok': True, 'members': [{'id': 'UV', 'profile': {'real_name': 'Vinayak Kshirsagar'}}, {'id': 'UME', 'name': 'digvijay'}]}
            if method == 'users.conversations':
                return {'ok': True, 'channels': [{'id': 'D1', 'is_im': True, 'user': 'UV'}, {'id': 'C1', 'name': 'vgws-franchise'}]}
            if method == 'conversations.history':
                ms = said[params['channel']]
                return {'ok': True, 'messages': [m for m in ms if float(m['ts']) > float(params['oldest'])]}
            raise AssertionError(method)
        sl = self.app.slack
        sl.fetch, sl.gap = fake, 0
        with self.assertRaises(ValueError):
            sl.set_token('my password')
        with self.assertRaises(ValueError):
            sl.set_token('AbCdEfGh1234567890XyZ')            # the verification token, not the user key
        sl.set_token(' "xoxp-123-abc"\n')
        self.assertEqual(sl.token(), 'xoxp-123-abc')
        self.assertEqual(sl.state()['count'], 2); self.assertEqual(sl.state()['team'], 'MIT')
        self.assertTrue(set(calls) <= {'auth.test', 'users.list', 'users.conversations', 'conversations.history'})
        import slack as SL
        with self.assertRaises(SL.NotAllowed):
            SL._fetch('chat.postMessage', {}, 'xoxp-1')
        self.assertEqual(sl.look(), 0, 'nothing twice')
        self.assertIn('@digvijay GEMS benchmark deck is up & ready', [r['text'] for r in sl.to_him()])
        # a question: the brain gets the mail, past mail and Slack that bear on it
        self.o.reply = ['Suhrud sent v1.1.']
        j = b.ask('what did Suhrud say about the LSC onboarding?')
        content = self.o.asked[-1][1]['messages'][-1]['content']
        self.assertIn('LSC onboarding SOP v1.1', content); self.assertIn('SLACK TO HIM', content)
        self.assertEqual(b.s.messages(j.chat, 10)[0]['text'], 'what did Suhrud say about the LSC onboarding?', 'what is kept is only his words')
        # hundreds of conversations: the first round reads them all; later rounds the lively ones and the longest unread
        many = [{'id': 'G%d' % i, 'is_mpim': True, 'name': 'mpdm-anju.hiranwar--avneer.bhadauria--digvijaykarad1999-%d' % i} for i in range(300)]
        said.update({c['id']: [] for c in many}); said['G299'] = [{'ts': '%.6f' % (t - 300), 'user': 'UV', 'text': 'flo101 payroll is due Friday'}]
        sl.fetch = lambda m, p, tk: {'ok': True, 'channels': many} if m == 'users.conversations' else fake(m, p, tk)
        calls.clear(); sl.s.put('slack_checked', None); sl.look()
        self.assertEqual(calls.count('conversations.history'), 300)
        self.assertIn('group · anju.hiranwar, avneer.bhadauria', [r['chname'] for r in sl.search(['payroll'])])
        calls.clear(); sl.look()
        self.assertEqual(calls.count('conversations.history'), SL.PER_ROUND, 'later rounds: the lively one and the longest unread')
        b.ask('anything on the franchise?', chat=j.chat)
        self.assertIn('Need your nod on the Gurukul franchise MOU', self.o.asked[-1][1]['messages'][-1]['content'])
        # an order: a draft, shown in the conversation; nothing sent
        self.o.once = {'kind': 'mail', 'answer': '', 'task': '', 'venture': 'NONE', 'to_name': 'Vinayak Kshirsagar', 'to': '',
                       'cc': [], 'subject': 'Franchise MOU', 'body': 'Go ahead. Digvijay'}
        j2 = b.ask('mail Vinayak that the franchise MOU is a go')
        last = b.s.messages(j2.chat, 10)[-1]
        self.assertTrue(last['origin'].startswith('act:draft:')); self.assertIn('Nothing is sent', last['text'])
        self.assertEqual(a.draft(int(last['origin'][10:]))['to_addr'], 'vinayak.k@mitskillsindia.edu.in')
        self.assertEqual(self.sent, [])

    def test_one_press_one_mail_even_when_mail_is_slow(self):
        a = self.app.act
        did = a.s._w("INSERT INTO drafts(to_addr, subject, body, created) VALUES('a@b.com', 'Hi', 'Hi', ?)", (time.time(),))
        inner = []
        def slow(**k):                                   # a second press arrives while Mail is still busy with the first
            try:
                a.send(did, window=True)
                inner.append('sent twice')
            except ValueError as e:
                inner.append(str(e))
            self.sent.append(k)
        a.sender = slow
        a.send(did, really=True)
        self.assertEqual(len(self.sent), 1); self.assertIn('already on its way', inner[0])
        self.assertEqual(a.draft(did)['state'], 'sent')
        did2 = a.s._w("INSERT INTO drafts(to_addr, subject, body, created) VALUES('a@b.com', 'Hi', 'Hi', ?)", (time.time(),))
        a.sender = lambda **k: (_ for _ in ()).throw(RuntimeError('Mail is not answering'))
        with self.assertRaises(RuntimeError):
            a.send(did2, really=True)
        self.assertEqual(a.draft(did2)['state'], 'draft', 'a failed send can be tried again')

    def test_unknown_people_open_in_mail_and_discard(self):
        a = self.app.act
        self.o.once = {'kind': 'mail', 'answer': '', 'task': '', 'venture': 'NONE', 'to_name': 'Ramesh', 'to': 'ramesh@x.com', 'cc': [],
                       'subject': 'Hello', 'body': 'Hi'}
        a.order('write to Ramesh')
        d = a.draft(a.state()['order']['draft'])
        self.assertEqual(d['to_addr'], ''); self.assertIn('type it in TO', d['note'])
        self.assertEqual(self.app.route('POST', '/api/work/send', {}, {'id': d['id'], 'really': True})[0], 400)
        self.app.route('POST', '/api/work/send', {}, {'id': d['id'], 'window': True})
        self.assertFalse(self.sent[-1]['send'], 'OPEN IN MAIL only shows it there')
        self.o.once = {'kind': 'mail', 'answer': '', 'task': '', 'venture': 'NONE', 'to_name': 'Vinayak', 'to': '', 'cc': [], 'subject': 'x', 'body': 'y'}
        a.order('mail vinayak')
        d2 = a.state()['order']['draft']
        self.assertEqual(a.draft(d2)['to_addr'], 'vinayak.k@mitskillsindia.edu.in', 'a first name alone, when only one fits')
        self.app.route('POST', '/api/work/discard', {}, {'id': d2})
        self.assertEqual([x['id'] for x in a.drafts()], [])

    def test_tasks_answers_and_suggestions(self):
        a, w = self.app.act, self.app.work
        self.o.once = {'kind': 'task', 'answer': '', 'task': 'Call Avneer about the cap table', 'venture': 'flo101', 'to_name': '', 'to': '', 'cc': [], 'subject': '', 'body': ''}
        a.order('remind me to call avneer about the cap table')
        self.assertEqual(w.plate()[0]['text'], 'Call Avneer about the cap table'); self.assertEqual(w.plate()[0]['venture'], 'flo101')
        self.o.once = {'kind': 'answer', 'answer': 'Two things are due this week.', 'task': '', 'venture': 'NONE', 'to_name': '', 'to': '', 'cc': [], 'subject': '', 'body': ''}
        a.order("what's due this week?")
        self.assertEqual(a.state()['order']['answer'], 'Two things are due this week.')
        self.o.once = {'ideas': [{'text': 'Reply to Vinayak about the joining date', 'why': 'he is waiting', 'venture': 'SDE', 'mail': True},
                                 {'text': 'Book an hour on the Dimiverse deck', 'why': 'quiet all week', 'venture': 'Dimiverse', 'mail': False},
                                 {'text': '', 'why': '', 'venture': 'NONE', 'mail': False}], 'note': 'Vinayak first.'}
        self.app.route('POST', '/api/work/advise', {}, {})
        ad = a.advice()
        self.assertEqual([i['n'] for i in ad['ideas']], [1, 2]); self.assertEqual(ad['note'], 'Vinayak first.')
        self.assertIn('HIS PLATE', self.o.asked[-1][1]['messages'][1]['content'])
        self.app.route('POST', '/api/work/take', {}, {'n': 2, 'how': 'plate'})
        self.assertIn('Book an hour on the Dimiverse deck', [i['text'] for i in w.plate()])
        self.o.once = {'kind': 'mail', 'answer': '', 'task': '', 'venture': 'SDE', 'to_name': 'Vinayak', 'to': '', 'cc': [], 'subject': 'Joining', 'body': 'Dear Vinayak'}
        self.app.route('POST', '/api/work/take', {}, {'n': 1, 'how': 'do'})
        self.assertEqual(len(a.drafts()), 1); self.assertEqual(a.advice()['ideas'], [])
        self.assertEqual(self.sent, [])
        code, st = self.app.route('GET', '/api/work', {}, None)
        self.assertIn('act', st); self.assertEqual(len(st['act']['drafts']), 1)

    def test_the_mail_of_past_months(self):
        a = self.app.act
        now = time.time()
        found = [{'mid': '<h1>', 'sender': 'Nitish <n@dimiverse.com>', 'subject': 'Q4 plan', 'at': now - 40 * 86400, 'account': 'Google', 'body': 'Plan attached', 'files': ['q4.pdf']},
                 {'mid': '<h2>', 'sender': 'Shop <x@e.shop.com>', 'subject': 'Sale', 'at': now - 30 * 86400, 'account': 'Google', 'body': ''}]
        self.assertEqual(a.history(90, reader=lambda: found, say=lambda *x: None), 2)
        self.assertEqual(a.history(90, reader=lambda: found, say=lambda *x: None), 0, 'never twice')
        self.assertEqual(self.app.work.plate(), [], 'history goes on no plate')
        self.assertIn('n@dimiverse.com', a.known())


class MailIn(Base):
    def setUp(self):
        super().setUp()
        self.box = []
        self.calls = []
        def reader(since):
            self.calls.append(since)
            if isinstance(self.box, Exception):
                raise self.box
            return list(self.box)
        self.app.mail.reader = reader

    def test_read_sorted_and_put_on_the_plate(self):
        m, w = self.app.mail, self.app.work
        self.box = [{'mid': '<a1@x>', 'sender': 'Avneer Shah <avneer@flo101.in>', 'subject': 'Benchmark report', 'at': time.time() - 60,
                     'account': 'flo101', 'files': ['bench_v3.xlsx'], 'body': 'Numbers attached, need your call by Friday.'},
                    {'mid': '<n1@x>', 'sender': 'News <news@shop.com>', 'subject': 'Sale!', 'at': time.time() - 30, 'account': 'Gmail',
                     'files': [], 'body': 'Fifty percent off.'}]
        answers = ([{'kind': 'task', 'venture': 'flo101', 'summary': 'Avneer sent benchmarks; needs a decision by Friday.',
                         'tasks': ['Go through bench_v3.xlsx', 'Reply to Avneer with a decision'], 'look': ['bench_v3.xlsx']},
                        {'kind': 'ignore', 'venture': 'NONE', 'summary': 'A sale.', 'tasks': ['buy things'], 'look': []}])
        self.o.once = lambda body: answers[0 if 'Benchmark' in body['messages'][1]['content'] else 1]
        self.assertEqual(m.look(), 2)
        plate = w.plate()
        self.assertEqual(sorted(i['text'] for i in plate), ['Go through bench_v3.xlsx', 'Reply to Avneer with a decision'])
        self.assertTrue(all(i['venture'] == 'flo101' and i['filed'] == 'brain' and i['origin'] == 'mail' for i in plate))
        self.assertEqual(plate[0]['ref'], 'MAIL · Avneer Shah · Benchmark report')
        st = m.state()
        self.assertEqual([r['subject'] for r in st['recent']], ['Benchmark report'], 'the ignored one is kept out of sight')
        self.assertEqual(st['recent'][0]['look'], ['bench_v3.xlsx']); self.assertEqual(st['recent'][0]['account'], 'flo101'); self.assertEqual(st['recent'][0]['who'], 'Avneer Shah')
        asked = [b for p, b in self.o.asked if 'Benchmark' in json.dumps(b)][-1]['messages'][1]['content']
        self.assertIn('ATTACHMENTS: bench_v3.xlsx', asked); self.assertIn('Benchmark report', asked)
        self.assertEqual(m.look(), 0, 'what was read before is not read again')
        self.assertEqual(len(w.plate()), 2)
        self.assertLess(self.calls[0], time.time() - 23 * 3600, 'the first time it looks a day back')
        self.assertGreater(self.calls[1], time.time() - 400, 'after that, from the last look')

    def test_a_read_without_tasks_and_a_brain_that_is_away(self):
        m, w = self.app.mail, self.app.work
        self.box = [{'mid': '<r1>', 'sender': 'PA <pa@x.in>', 'subject': 'Gurukul fee structure draft', 'at': time.time(),
                     'files': ['fees.pdf'], 'body': 'Please see.'}]
        self.o.models = []                              # the brain cannot answer
        self.assertEqual(m.look(), 1)
        self.assertEqual(w.plate(), [], 'not sorted yet, nothing invented')
        self.assertEqual(m.state()['waiting'], 1)
        self.o.models = ['qwen4:35b-a3b']
        self.o.once = {'kind': 'read', 'venture': 'Vishanti Gurukul', 'summary': 'Fee draft to review.', 'tasks': [], 'look': ['fees.pdf']}
        m.retry()
        self.assertEqual([(i['text'], i['venture']) for i in w.plate()], [('Go through fees.pdf', 'vishanti')])
        self.assertEqual(m.state()['waiting'], 0)

    def test_people_who_matter(self):
        m, w = self.app.mail, self.app.work
        vs = w.ventures()
        for v in vs:
            if v['id'] == 'dimiverse':
                v['people'] = 'Nitish, ca@sharma-associates.in'
        w.set_ventures(vs)
        self.assertEqual(w.ventures()[3]['people'], ['Nitish', 'ca@sharma-associates.in'])
        self.box = [{'mid': '<p1>', 'sender': 'R. Sharma <ca@sharma-associates.in>', 'subject': 'GST filing', 'at': time.time(), 'files': [], 'body': 'Reminder.'}]
        self.o.once = {'kind': 'ignore', 'venture': 'NONE', 'summary': 'A reminder.', 'tasks': [], 'look': []}
        m.look()
        r = m.state()['recent'][0]
        self.assertEqual((r['kind'], r['venture'], r['matters']), ('fyi', 'dimiverse', True), 'never ignored, filed under his venture')
        self.assertIn('SOMEONE WHO MATTERS', self.o.asked[-1][1]['messages'][1]['content'])
        self.assertIn('Dr. Malhar Pangrikar', w.people(), 'his list is there from the start')
        self.assertEqual(w.by_person('Malhar Pangrikar <m.p@hospital.org>'), ('', 'Dr. Malhar Pangrikar'))
        self.assertEqual(w.by_person('"Dr. Sunil Karad" <sk@mitwpu.edu.in>')[1], 'Dr. Sunil Karad')
        self.assertEqual(w.by_person('Sunil Kumar <x@y.in>'), (None, None), 'every part of the name must be there')
        self.box = [{'mid': '<p2>', 'sender': 'Karan Yengul <karan@x.in>', 'subject': 'Saturday', 'at': time.time(), 'files': [], 'body': 'hi'}]
        self.o.once = {'kind': 'ignore', 'venture': 'flo101', 'summary': 'Plans.', 'tasks': [], 'look': []}
        m.look()
        r = [x for x in m.state()['recent'] if x['subject'] == 'Saturday'][0]
        self.assertEqual((r['kind'], r['venture'], r['matters']), ('fyi', 'flo101', True), 'no venture of his own: the brain files it, but never hides it')
        self.app.route('POST', '/api/work/ventures', {}, {'ventures': w.ventures(), 'people': 'Karan Yengul, Vinay Patil'})
        self.assertEqual(w.people(), ['Karan Yengul', 'Vinay Patil'])

    def test_noise_dates_and_muting(self):
        m, w = self.app.mail, self.app.work
        now = time.time()
        self.box = [{'mid': '<j1>', 'sender': 'WorkIndia <alerts@workindia.in>', 'subject': '50 new jobs near you', 'at': now - 100},
                    {'mid': '<o1>', 'sender': 'Old Friend <of@x.in>', 'subject': 'Catching up', 'at': now - 9 * 86400},
                    {'mid': '<d1>', 'sender': 'Times Pro <care@timespro.com>', 'subject': 'Recovery request', 'at': now - 200}]
        def answer(body):
            c = body['messages'][1]['content']
            if c.startswith('File this note'):
                return {'venture': 'UNSURE'}
            self.assertNotIn('WorkIndia', c, 'a never-show sender is not even shown to the brain')
            self.assertIn('Today is', c)
            if 'Catching up' in c:
                return {'kind': 'task', 'venture': 'NONE', 'summary': 'Old.', 'tasks': ['Reply to an old mail'], 'look': [], 'due': ''}
            return {'kind': 'task', 'venture': 'NONE', 'summary': 'Confirm or close by Friday.', 'tasks': ['Confirm or close the Times Pro request'],
                    'look': [], 'due': time.strftime('%Y-%m-%d', time.localtime(now + 2 * 86400))}
        self.o.once = answer
        m.look()
        kinds = {r['mid']: (r['kind'], r['due']) for r in self.app.store._q('SELECT mid, kind, due FROM mail')}
        self.assertEqual(kinds['<j1>'][0], 'ignore')
        self.assertEqual(kinds['<o1>'][0], 'fyi', 'nine days old with nothing ahead: not a task')
        self.assertEqual(kinds['<d1>'][0], 'task'); self.assertTrue(kinds['<d1>'][1])
        early = w.capture('something without a date')
        self.assertEqual([i['text'] for i in w.plate()][0], 'Confirm or close the Times Pro request', 'what is due comes first')
        self.assertTrue(w.plate()[0]['due'])
        dm = self.app.store._q("SELECT id FROM mail WHERE mid='<d1>'", one=True)['id']
        self.app.route('POST', '/api/work/mute', {}, {'id': dm})
        self.assertIn('care@timespro.com', m.muted())
        self.assertEqual([i['text'] for i in w.plate()], ['something without a date'], 'its tasks are taken off the plate')
        self.assertNotIn('Recovery request', [r['subject'] for r in m.state()['recent']])

    def test_a_real_day_sieved_before_the_brain(self):
        """MM-8.4: the shapes of a real day's inbox. Machine mail is put away without the brain; his institutions and his
        people always reach it; nothing is skipped for being one too many."""
        import mail as M
        bulk = ['Shop <mail@e.shop-hotels.net>', '"Campaign Team" <campaign@campaigns.org>', 'Boss <boss@news-hb.brand.com>',
                'Brand <newsletter@mktmc.brand.com>', 'Pins <recommendations@discover.pins.com>', 'Lego <Noreply@e.crm.toys.com>',
                'Bank <information@mailers.bank.com>', 'Learn <notifications@account.learn.com>', 'Hotel <noreply@h5.hotel.com>',
                'Remit <service@info.remit.com>', 'Clothes <care@updates.clothes.com>', 'Paper <editor@email.paper.co.uk>',
                'Google <no-reply@accounts.google.com>', 'Google <noreply-accounts@google.com>', 'Bank InstaAlerts <alerts@hdfcbank.bank.in>']
        for b in bulk:
            self.assertTrue(M.bulk(b, 'Hello'), b)
        self.assertTrue(M.bulk('Food <noreply@food.in>', 'Your order was delivered superfast'))
        self.assertTrue(M.bulk('Stream <info@account.stream.com>', 'Your temporary access code'))
        for real in ['"Ms. Anju" <anju.h@mitpune.edu.in>', 'GoDaddy Renewals <renewals@godaddy.com>', 'Revolut <no-reply@revolut.com>',
                     'HR <no-reply@company.in>', 'Vinay <vinay.p@gmail.com>', 'Avneer <avneer@flo101.in>']:
            self.assertIsNone(M.bulk(real, 'Offer letter and onboarding'), real)
        m, w = self.app.mail, self.app.work
        w.set_ventures([{'id': 'sde', 'name': 'SDE', 'note': 'School of Distance Education', 'words': 'sde', 'people': 'Dr Malhar Pangrikar'},
                        {'id': 'vishanti', 'name': 'Vishanti Gurukul', 'words': 'vishanti, gurukul', 'people': 'Vinayak Kshrisagar'}])
        self.assertEqual(w.by_person('vinayak kshirsagar <vk@mitskillsindia.edu.in>')[0], 'vishanti', 'a slip in a typed name still counts')
        self.assertEqual(w.by_person('Vinay Patil <vp@x.in>'), (None, None) if 'Vinay Patil' not in w.people() else ('', 'Vinay Patil'))
        now = time.time()
        self.box = [{'mid': '<b%d>' % i, 'sender': b, 'subject': 'Sale %d' % i, 'at': now - 100 - i} for i, b in enumerate(bulk)]
        self.box += [{'mid': '<x%d>' % i, 'sender': 'Someone %d <p%d@somewhere.org>' % (i, i), 'subject': 'Note %d' % i, 'at': now - 500 - i}
                     for i in range(M.MOST + 5)]
        self.box += [{'mid': '<inv>', 'sender': '"Ms. Anju" <anju.h@mitpune.edu.in>', 'subject': 'Invitation: SDE In-Person Meeting',
                      'at': now - 9000, 'body': 'Meeting on Thursday.'},
                     {'mid': '<vk>', 'sender': 'vinayak kshirsagar <vk@mitskillsindia.edu.in>', 'subject': 'Re: Offer - MIT SDE',
                      'at': now - 9500, 'body': 'Please expedite the SDE joining formalities.'}]
        seen = []
        def answer(body):
            c = body['messages'][1]['content']
            if c.startswith('File this note'):
                return {'venture': 'UNSURE'}
            seen.append(c)
            if 'Invitation' in c:
                self.assertIn('HIS OWN INSTITUTION', c)
                return {'kind': 'ignore', 'venture': 'NONE', 'summary': 'A meeting.', 'tasks': ['Reply to Anju'], 'look': [], 'due': ''}
            if 'Offer' in c:
                return {'kind': 'task', 'venture': 'Vishanti Gurukul', 'summary': 'Joining.', 'tasks': ['Reply to Vinayak'], 'look': [], 'due': ''}
            return {'kind': 'fyi', 'venture': 'NONE', 'summary': 'A note.', 'tasks': [], 'look': [], 'due': ''}
        self.o.once = answer
        m.look()
        self.assertFalse([c for c in seen if 'Sale ' in c], 'bulk mail never reaches the brain')
        self.assertIn('Offer', seen[0]); self.assertIn('Invitation', seen[1]), 'his people first, then his institutions'
        rows = {r['mid']: r for r in self.app.store._q('SELECT mid, kind, venture, state FROM mail')}
        self.assertTrue(all(rows['<b%d>' % i]['kind'] == 'ignore' for i in range(len(bulk))))
        self.assertEqual(rows['<inv>']['kind'], 'fyi', 'from his institution: never ignored')
        self.assertEqual(rows['<inv>']['venture'], 'sde', 'the mail names SDE')
        self.assertEqual(rows['<vk>']['venture'], 'sde', 'about SDE, though Vinayak is under Vishanti')
        self.assertEqual(sum(1 for r in rows.values() if r['state'] == 'new'), 7, 'one round sorts at most MOST; the rest wait, not skipped')
        self.assertIn('mitskillsindia.edu.in', m.circle())
        m.retry()
        self.assertEqual(sum(1 for r in self.app.store._q("SELECT state FROM mail") if r['state'] == 'new'), 0)
        self.app.route('POST', '/api/work/ventures', {}, {'ventures': w.ventures(), 'circle': 'mitpune.edu.in, @newplace.org'})
        self.assertEqual(m.circle(), ['mitpune.edu.in', 'newplace.org'])

    def test_the_tidy_once_on_upgrade(self):
        import mail as M
        st, now = self.app.store, time.time()
        st._w("INSERT INTO mail(mid, sender, subject, at, kind, state, summary) VALUES('<u1>', 'Anju <a@mitpune.edu.in>', 'Invitation', ?, 'fyi', 'old', '(too many at once; not sorted)')", (now - 3600,))
        j = st._w("INSERT INTO mail(mid, sender, subject, at, kind, state) VALUES('<u2>', 'Mansi via WorkIndia <support@workindia.in>', 'Interview', ?, 'task', 'sorted')", (now - 3600,))
        w = self.app.work
        it = w.capture('Reply to Mansi', mail=j)
        st.put('mm84_tidy', False)
        M.Mail(st, w, self.app.brain, self.tmp.name, threaded=False, reader=lambda s: [])
        self.assertEqual(st._q("SELECT state FROM mail WHERE mid='<u1>'", one=True)['state'], 'new', 'skipped mail goes back to be sorted')
        self.assertEqual(st._q("SELECT kind FROM mail WHERE mid='<u2>'", one=True)['kind'], 'ignore')
        self.assertEqual(w.item(it["id"])["state"], "dropped")
        self.assertTrue(st.get('mm84_tidy'))

    def test_mail_not_allowed_or_closed(self):
        import mail as M
        self.box = M.NotAllowed('execution error: Not authorized to send Apple events to Mail. (-1743)')
        self.app.mail.look()
        self.assertEqual(self.app.mail.state()['status'], 'not allowed')
        self.box = M.NotRunning()
        self.app.mail.look()
        self.assertEqual(self.app.mail.state()['status'], 'mail closed')
        self.app.route('POST', '/api/work/mailon', {}, {'on': False})
        self.assertEqual(self.app.mail.state()['status'], 'off')

    def test_what_the_script_prints(self):
        import mail as M
        out = M.US.join(['<id1>', 'Nitish <n@d.in>', 'Deck', '120', 'Work', '7']) + M.RS + 'junk' + M.RS
        got = M.parse(out, 1000.0)
        self.assertEqual(len(got), 1)
        self.assertEqual((got[0]['at'], got[0]['account'], got[0]['index']), (1120.0, 'Work', 7))
        b = M.parse_bodies(M.US.join(['<id1>', 'a.pdf|b.key|', 'Hi,\nsee attached']) + M.RS)
        self.assertEqual(b['<id1>'], {'files': ['a.pdf', 'b.key'], 'body': 'Hi,\nsee attached'})
        self.assertIn('every account whose enabled is true', M.HEADS)
        self.assertIn('message id of messages a thru b of mb', M.HEADS, 'headers in one go, not one message at a time')
        self.assertNotIn('content', M.HEADS)

    def test_shared_from_the_phone(self):
        self.o.once = {'kind': 'task', 'venture': 'Dimiverse', 'summary': 'PA: investor call moved.', 'tasks': ['Confirm the investor call for 4 pm Thursday'], 'look': []}
        code, r = self.app.route('POST', '/api/work/share', {}, {'text': 'PA: The Delhi investor call moved to Thursday 4 pm, please confirm', 'from': 'iphone'})
        self.assertEqual(code, 200)
        it = self.app.work.plate()[0]
        self.assertEqual((it['text'], it['venture'], it['origin']), ('Confirm the investor call for 4 pm Thursday', 'dimiverse', 'iphone'))
        self.assertTrue(it['ref'].startswith('SHARED · PA: The Delhi investor call'))
        self.assertEqual(self.app.route('POST', '/api/work/share', {}, {'text': '  '})[0], 400)

    def test_the_three_chosen_each_morning(self):
        w = self.app.work
        a = w.capture('sde: review PRs'); b = w.capture('flo101: reply to Avneer')
        self.o.once = lambda body: {'picks': [{'n': num(body, 'flo101: reply to Avneer'), 'why': 'Avneer is waiting'},
                                              {'n': num(body, 'sde: review PRs'), 'why': 'quick'}], 'note': 'Reply first.'}
        lt = time.localtime()
        six = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 6, 0, 0, 0, 0, -1))
        w.clock = lambda: six
        self.assertFalse(w.auto_three(), 'not before seven')
        w.clock = lambda: six + 3 * 3600
        self.assertTrue(w.auto_three())
        self.assertEqual([x['id'] for x in w.three()], [b['id'], a['id']])
        w.pick(a['id'], False); w.pick(b['id'], False)
        self.assertFalse(w.auto_three(), 'once a day: what he takes off stays off')
        self.assertIn('his PA', self.o.asked[-1][1]['messages'][1]['content'])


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
        for ip in ('127.0.0.1', '100.75.93.56', '::1', '::ffff:127.0.0.1', 'fd7a:115c:a1e0::1'):
            self.assertTrue(V.allowed(ip), ip)
        for ip in ('8.8.8.8', '100.128.0.1', '2001:4860::1', 'garbage', '192.168.1.24', '10.0.0.5', '::ffff:192.168.1.5'):
            self.assertFalse(V.allowed(ip), ip)
        for h in ('127.0.0.1:7700', 'localhost:7700', 'vithoba-mini:7700', 'vithoba-mini.tail1234.ts.net:7700', '100.75.93.56:7700', '[::1]:7700'):
            self.assertTrue(V.host_ok(h), h)
        for h in ('evil.example.com:7700', 'mail.attacker.net', '', None):
            self.assertFalse(V.host_ok(h), h)
        self.assertTrue(V.origin_ok('', '127.0.0.1:7700')); self.assertTrue(V.origin_ok('http://127.0.0.1:7700', '127.0.0.1:7700'))
        self.assertFalse(V.origin_ok('https://evil.example.com', '127.0.0.1:7700'))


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
            req = urllib.request.Request(base + '/api/ask', data=b'not json', method='POST', headers={'Content-Type': 'application/json'})
            with self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(req)
            self.assertEqual(e.exception.code, 400)
            for headers in ({'Content-Type': 'text/plain'}, {'Content-Type': 'application/json', 'Origin': 'https://evil.example.com'},
                            {'Content-Type': 'application/json', 'Host': 'evil.example.com:7700'}):
                req = urllib.request.Request(base + '/api/work/order', data=json.dumps({'text': 'mail Vinayak hi'}).encode(), method='POST', headers=headers)
                with self.assertRaises(urllib.error.HTTPError) as e:
                    urllib.request.urlopen(req)
                self.assertEqual(e.exception.code, 403, headers)
        finally:
            srv.shutdown(); srv.server_close()


if __name__ == '__main__':
    unittest.main(verbosity=1)
