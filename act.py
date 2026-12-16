"""VITHOBA MM-10 · the docket, Vithoba's suggestions, and doing what he tells it (drafting mail he sends himself).

The docket: what Vithoba knows about his work (ventures, people, what is going on), in his words and Claude's; kept
in the house's own database, editable on page 7 · DOCKET, and told to the brain before every question about his work.

Suggestions: the brain reads the docket, the plate, today's three and the mail that needs him, and says what he could
do next, each with a reason. Each can go on the plate, or be done ("DO IT"), which is the same as telling it.

Telling it: "mail Vinayak to confirm Shankar joins on 5 January", "remind me to call Avneer", "what's due this week?".
The brain answers, puts a task on the plate, or writes a mail. A mail is only ever a DRAFT: it is shown to him, he can
change anything, and it is sent only when he presses SEND (then SEND NOW) or opens it in Mail and sends it there.
Addresses come only from his own mail, his people and the docket; an address the brain makes up is never used.
Standard library only, Python 3.9.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from pathlib import Path

import mail as MAIL

OWN = ['digvijaykarad1999@gmail.com', 'digvijay@wariart.com']            # his only two addresses (he said, 16 Dec)
NOT_HIS = {'digvijay.karad@mitindia.com'}                                 # made for him but not his: never write to it
SELF = {'me', 'myself', 'self', 'digvijay', 'digvijay karad'}
ORDER_WAIT = 150                     # seconds he waits at most for TELL VITHOBA
DOCKET_MAX = 20000                   # characters of the docket told to the brain
ADDR = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
KINDS = ('mail', 'task', 'answer')
ORDER = re.compile(r"^\s*(please\s+|can you\s+|could you\s+)?(mail|e-?mail|write (a )?(mail|note|email|message) to|write to|reply to|"
                   r"draft|send (a )?(mail|email|note)|remind me|add|put|note down|make a task|plate)\b", re.I)
STOP = set('about after again also and any are ask but can could did does for from get give had has have her him his how into '
           'its just let like make many more most much need not now off one our out over please said say see she should some '
           'than that the their them then there these they this those tell than was were what when where which while who why '
           'will with would you your mail email today week what\'s whats there\'s'.split())
CIRCLE = ['mitindia.com', 'mitacsc.ac.in', 'mitpune.com', 'mitaoe.ac.in', 'mitu.edu.in', 'mitgurukul.com', 'mitid.edu.in',
          'mitsde.com', 'avantika.edu.in', 'paashh.com', 'dimiverse.com']

SEND = '''on splitText(t)
  set AppleScript's text item delimiters to ","
  set xs to text items of t
  set AppleScript's text item delimiters to ""
  return xs
end splitText

on run argv
  set toList to item 1 of argv
  set ccList to item 2 of argv
  set subj to item 3 of argv
  set bod to item 4 of argv
  set fromAddr to item 5 of argv
  set doSend to item 6 of argv
  tell application "Mail"
    set m to make new outgoing message with properties {subject:subj, content:bod, visible:(doSend is not "yes")}
    tell m
      repeat with a in my splitText(toList)
        if (a as text) is not "" then make new to recipient at end of to recipients with properties {address:(a as text)}
      end repeat
      repeat with a in my splitText(ccList)
        if (a as text) is not "" then make new cc recipient at end of cc recipients with properties {address:(a as text)}
      end repeat
      if fromAddr is not "" then set sender to fromAddr
    end tell
    if doSend is "yes" then
      send m
    else
      activate
    end if
  end tell
  return "OK"
end run
'''

ACCOUNTS = '''on run argv
  set RS to (ASCII character 30)
  set US to (ASCII character 31)
  set out to ""
  tell application "Mail"
    repeat with a in (every account whose enabled is true)
      try
        set nm to name of a
        set ads to email addresses of a
        set AppleScript's text item delimiters to ","
        set out to out & nm & US & (ads as text) & RS
        set AppleScript's text item delimiters to ""
      end try
    end repeat
  end tell
  return out
end run
'''


def _send_mail_app(home, to, cc, subject, body, sender, send):
    """Through the Mail app: send, or open as a window for him to send himself."""
    out = MAIL._osascript(home, 'mail_send.applescript', SEND,
                          [','.join(to), ','.join(cc), subject, body, sender or '', 'yes' if send else 'no'], 120)
    if 'OK' not in out:
        raise RuntimeError(out.strip()[:200] or 'Mail did not say it was done')


def _accounts_mail_app(home):
    out = MAIL._osascript(home, 'mail_accounts.applescript', ACCOUNTS, [], 60)
    found = []
    for rec in out.split(MAIL.RS):
        f = rec.split(MAIL.US)
        if len(f) >= 2 and f[0].strip():
            found.append({'name': f[0].strip(), 'addresses': [a.strip() for a in f[1].split(',') if a.strip()]})
    return found


class Act:
    def __init__(self, store, work, mail, brain, home, threaded=True, clock=time.time, sender=None, accounts=None):
        self.s, self.w, self.m, self.b, self.home, self.clock = store, work, mail, brain, Path(home), clock
        self.threaded = threaded
        self.sender = sender or (lambda **k: _send_mail_app(self.home, **k))
        self._accounts = accounts or (lambda: _accounts_mail_app(self.home))
        self.accts, self.accts_at = [], 0.0
        self.alock, self.olock = threading.Lock(), threading.Lock()
        self.advising, self.doing, self.said = False, False, ''
        self.turn, self.stage = 0, ''
        self.slack = None                                   # MM-11: set by the app
        with store.lock, store.db:
            store.db.executescript('''
                CREATE TABLE IF NOT EXISTS drafts (id INTEGER PRIMARY KEY, asked TEXT DEFAULT '', to_addr TEXT DEFAULT '',
                    cc TEXT DEFAULT '', subject TEXT DEFAULT '', body TEXT DEFAULT '', sender TEXT DEFAULT '', venture TEXT DEFAULT '',
                    note TEXT DEFAULT '', state TEXT DEFAULT 'draft', created REAL, sent REAL DEFAULT 0, why TEXT DEFAULT '');
                CREATE TABLE IF NOT EXISTS archive (id INTEGER PRIMARY KEY, mid TEXT UNIQUE, account TEXT DEFAULT '',
                    sender TEXT DEFAULT '', subject TEXT DEFAULT '', at REAL, body TEXT DEFAULT '', files TEXT DEFAULT '[]');
            ''')
        self._seed()
        store._w("UPDATE drafts SET state='draft', why=? WHERE state='sending'",       # Vithoba stopped mid-send: let him look first
                 ('Vithoba stopped while handing this to Mail. Look in Mail\'s Sent box before sending it again.',))
        if mail is not None:                                   # his group's addresses, seen in his mail and Slack (16 Dec)
            have = mail.circle()
            add = [d for d in CIRCLE if d not in have and d not in (store.get('circle_offered') or [])]
            if add:
                mail.set_circle(have + add)
                store.put('circle_offered', (store.get('circle_offered') or []) + add)   # what he takes off stays off
        work.act = self
        brain.hooks.insert(0, self.context)              # first: the docket rarely changes, so the brain keeps it read (prompt cache)

    # ------------------------------------------------------------ the docket
    def _seed(self):
        """The docket Claude wrote, left by the installer: taken in when there is none yet, or when he has not
        changed the last one Claude wrote. His own edits are never written over."""
        seed = self.home / 'data' / 'docket.seed.md'
        if not seed.exists():
            return
        try:
            text = seed.read_text(encoding='utf-8')[:60000]
        except Exception as e:
            logging.warning('docket seed: %s', e)
            return
        h = hashlib.sha1(text.encode()).hexdigest()
        cur = self.s.get('docket')
        last = self.s.get('docket_seed')
        if h == last:
            return
        if cur is None or (last and hashlib.sha1(cur.encode()).hexdigest() == last):
            self.s.put('docket', text)
            self.s.put('docket_seed', h)
        else:
            self.s.put('docket_newer', True)                  # he has his own edits: Claude's newer notes wait in the seed file

    def docket(self):
        return self.s.get('docket') or ''

    def set_docket(self, text):
        text = str(text or '')[:60000]
        self.s.put('docket', text)
        return text

    def context(self):
        d = self.docket().strip()
        return ('THE DOCKET (what you know about his work, written by him and by Claude; trust it over guesses):\n' + d[:DOCKET_MAX]) if d else ''

    # ------------------------------------------------------------ who can be written to
    def known(self):
        """Every address he has had mail from, or that his people and the docket name: {address: name}."""
        out = {}
        def add(addr, name=''):
            addr = addr.lower().strip('.')
            if addr and addr not in out or (name and not out.get(addr)):
                out[addr] = name
        for t in ('mail', 'archive'):
            for r in self.s._q('SELECT sender FROM %s' % t):
                for a in ADDR.findall(r['sender'] or ''):
                    add(a, MAIL._sender_name(r['sender']) if '<' in (r['sender'] or '') else '')
        for a in ADDR.findall(self.docket()):
            add(a)
        for a in NOT_HIS:
            out.pop(a, None)
        for p in self.w.people() + [p for v in self.w.ventures() for p in (v.get('people') or [])]:
            for a in ADDR.findall(p):
                add(a)
        for acc in self.accts:
            for a in acc['addresses']:
                add(a, 'you')
        return out

    def mine(self):
        """His own addresses: the Mail app's accounts first, then his two (Gmail and Wari Art) as the docket names them."""
        out = [a.lower() for acc in self.accts for a in acc['addresses']]
        for a in OWN:
            if a not in out:
                out.append(a)
        return out

    def resolve(self, name, addr):
        """An address for whom the brain meant, only from what he knows; '' if none is sure."""
        k = self.known()
        addr = (addr or '').lower().strip()
        if (name or '').lower().strip(' .') in SELF:
            return addr if addr in self.mine() else (self.mine() or [''])[0]
        if addr in NOT_HIS:
            addr = ''
        if addr in k:
            return addr
        words = [w for w in re.sub(r'[^a-z0-9 ]+', ' ', (name or '').lower()).split() if w not in ('dr', 'mr', 'mrs', 'ms', 'prof', 'sir')]
        if not words:
            return ''
        hits = []
        for a, n in k.items():
            hay = (n + ' ' + a.split('@')[0].replace('.', ' ').replace('_', ' ')).lower()
            if all(w in hay for w in words):
                hits.append(a)
        if not hits and len(words) == 1:                       # "Vinayak": a first name alone
            hits = [a for a, n in k.items() if words[0] in (n + ' ' + a.split('@')[0]).lower()]
        hits = [a for a in hits if not MAIL.bulk(a)]
        return hits[0] if len(set(hits)) == 1 else ''

    def accounts(self, fresh=False):
        """The Mail app's accounts, looked up at most once an hour (after a failure, again in ten minutes), one look at a time."""
        if not (fresh or not self.accts_at or self.clock() - self.accts_at > (3600 if self.accts else 600)):
            return self.accts
        if not self.alock.acquire(blocking=False):
            return self.accts
        try:
            self.accts = self._accounts() or self.accts
        except Exception as e:
            logging.info('mail accounts: %s', e)
        finally:
            self.accts_at = self.clock()
            self.alock.release()
        return self.accts

    # ------------------------------------------------------------ what the brain knows, for both
    def _picture(self):
        vs = {v['id']: v['name'] for v in self.w.ventures()}
        plate = self.w.plate()[:40]
        th = self.w.three()
        mails = self.s._q("SELECT sender, subject, summary, due, kind FROM mail WHERE kind IN ('task','read') AND at>? ORDER BY at DESC LIMIT 15",
                          (self.clock() - 7 * 86400,))
        sl = self.slack.to_him() if self.slack is not None else []
        slack = ('\nSLACK TO HIM (last two days):\n' + '\n'.join('- %s · %s: %s' % (r['chname'], r['who'], ' '.join(r['text'].split())[:200])
                                                               for r in sl)) if sl else ''
        return ('TODAY: %s\nTODAY\'S THREE:\n%s\nHIS PLATE:\n%s\nMAIL THAT NEEDS HIM (last week):\n%s' % (
            time.strftime('%A %d %B %Y, %H:%M', time.localtime(self.clock())),
            '\n'.join('- %s [%s]%s' % (x['text'], vs.get(x['venture'], 'unfiled'), ' (done)' if x['state'] == 'done' else '') for x in th) or '- none chosen',
            '\n'.join('- %s [%s]%s' % (i['text'], vs.get(i['venture'], 'unfiled'), ', DUE ' + i['due'] if i.get('due') else '') for i in plate) or '- empty',
            '\n'.join('- %s: %s (%s)%s' % (MAIL._sender_name(r['sender']), r['subject'][:90], r['summary'][:120], ', DUE ' + r['due'] if r['due'] else '')
                      for r in mails) or '- none')) + slack

    def _ask(self, ask, schema, timeout=300):
        return self.b.o.once(self.b.model(), [{'role': 'system', 'content': self.b.system(work=True)}, {'role': 'user', 'content': ask}],
                             schema, timeout=timeout)

    # ------------------------------------------------------------ suggestions
    def advise(self):
        if self.advising:
            return False
        self.advising = True
        (threading.Thread(target=self._advise, daemon=True).start() if self.threaded else self._advise())
        return True

    def _advise(self):
        try:
            ask = ('Look at his whole working life as the docket describes it, and at what is in front of him below. Suggest up to five '
                   'things he could do next that would move his ventures forward: replies people are waiting for, decisions only he '
                   'can make, people worth a call or a mail, something a quiet venture needs, preparation for meetings coming up. '
                   'Not what is already in today\'s three. Each: one line starting with a verb, naming who or what, under sixteen words; '
                   'a reason under fourteen words; the venture it belongs to, or NONE; and whether doing it means writing a mail '
                   '(mail true or false). Then one short sentence for him about the day. Answer only with JSON.\n\n' + self._picture())
            names = [v['name'] for v in self.w.ventures()]
            schema = {'type': 'object', 'required': ['ideas', 'note'], 'properties': {
                'ideas': {'type': 'array', 'items': {'type': 'object', 'required': ['text', 'why', 'venture', 'mail'], 'properties': {
                    'text': {'type': 'string'}, 'why': {'type': 'string'}, 'venture': {'type': 'string', 'enum': names + ['NONE']},
                    'mail': {'type': 'boolean'}}}},
                'note': {'type': 'string'}}}
            out = self._ask(ask, schema)
            out = out if isinstance(out, dict) else {}
            ideas = []
            for i in (out.get('ideas') or [])[:5]:
                if not isinstance(i, dict) or not str(i.get('text', '')).strip():
                    continue
                vid = next((v['id'] for v in self.w.ventures() if v['name'].lower() == str(i.get('venture', '')).lower()), '')
                ideas.append({'n': len(ideas) + 1, 'text': ' '.join(str(i['text']).split())[:200], 'why': str(i.get('why', ''))[:160],
                              'venture': vid, 'mail': bool(i.get('mail'))})
            if not ideas:
                self.said = 'The brain had no suggestions it could give just now. Try again in a minute.'
                return
            self.s.put('advice', {'at': self.clock(), 'ideas': ideas, 'note': str(out.get('note', ''))[:300]})
            self.said = ''
        except Exception as e:
            logging.warning('suggesting: %s', e)
            self.said = 'The brain could not suggest just now (%s).' % str(e)[:120]
        finally:
            self.advising = False

    def advice(self):
        return self.s.get('advice') or {'at': 0, 'ideas': [], 'note': ''}

    def take(self, n, how='plate'):
        """An idea onto the plate, or done (told to Vithoba as an order)."""
        a = self.advice()
        idea = next((i for i in a['ideas'] if i['n'] == n), None)
        if not idea:
            raise KeyError('no such suggestion')
        a['ideas'] = [i for i in a['ideas'] if i['n'] != n]
        self.s.put('advice', a)
        if how == 'plate':
            return {'captured': self.w.capture(idea['text'], venture=idea['venture'] or None, origin='vithoba', filed_by='brain' if idea['venture'] else None)}
        return self.order(idea['text'])

    def auto_advise(self):
        """Once a day, after seven: fresh suggestions for the morning."""
        if time.localtime(self.clock()).tm_hour < 7 or self.s.get('advise_day') == self.w.today():
            return False
        self.s.put('advise_day', self.w.today())
        return self.advise()

    # ------------------------------------------------------------ doing what he says
    def order(self, text):
        text = ' '.join(str(text or '').split())
        if not text:
            raise ValueError('nothing to do')
        with self.olock:
            if self.doing:
                raise RuntimeError('still on the last one')
            self.doing, self.said = True, ''
            self.turn += 1
        self.stage = 'reading what you said'
        self.s.put('order', {'text': text, 'at': self.clock(), 'answer': '', 'kind': '', 'draft': 0, 'item': 0, 'busy': True})
        (threading.Thread(target=self._order, args=(text, self.turn), daemon=True).start() if self.threaded else self._order(text, self.turn))
        return self.s.get('order')

    def stop_waiting(self):
        """He gave up waiting: free the bar now; whatever the brain says later is let go."""
        if self.doing:
            self.turn += 1
            self.doing, self.stage = False, ''
            o = self.s.get('order') or {}
            o.update(busy=False, answer='Stopped waiting. Ask again when you like.')
            self.s.put('order', o)

    def _accounts_soon(self):
        """The Mail app's accounts, without ever making him wait: what is known now; a fresh look in the background."""
        if not self.accts_at or self.clock() - self.accts_at > (3600 if self.accts else 600):
            if self.threaded:
                threading.Thread(target=self.accounts, daemon=True).start()
            else:
                self.accounts()

    def _order(self, text, turn=0):
        res = {'text': text, 'at': self.clock(), 'answer': '', 'kind': '', 'draft': 0, 'item': 0, 'busy': False}
        t0 = time.time()
        try:
            self._accounts_soon()
            names = [v['name'] for v in self.w.ventures()]
            people = sorted({(n or a) + ' <' + a + '>' for a, n in self.known().items() if n != 'you' and not MAIL.bulk(a)
                             and (n or self.m is None or self.m.in_circle(a) or self.w.by_person(a)[1])})[:120]
            ask = ('He told you: "%s"\n\nDecide what he wants. kind "mail" if he wants a mail written to someone (write it for him to '
                   'send: to_name, to (the address only if you see it below or in the docket, else ""), cc, subject, body in his voice: '
                   'short, warm, direct, signed "Digvijay"); kind "task" if he wants something remembered or put on his list (task: one '
                   'line starting with a verb; venture); kind "answer" for a question or anything else (answer: a few plain sentences). '
                   'Never claim to have sent anything. If he means himself ("me", "myself"), to_name is "me". Answer only with JSON.\n\n'
                   'HIS OWN ADDRESSES (only these are his): %s\n\nPEOPLE AND ADDRESSES HE HAS MAIL WITH:\n%s\n\n%s'
                   % (text, ', '.join(self.mine()), '\n'.join(people) or '- none known yet', self.lookup(text)))
            schema = {'type': 'object', 'required': ['kind', 'answer', 'task', 'venture', 'to_name', 'to', 'cc', 'subject', 'body'], 'properties': {
                'kind': {'type': 'string', 'enum': list(KINDS)}, 'answer': {'type': 'string'}, 'task': {'type': 'string'},
                'venture': {'type': 'string', 'enum': names + ['NONE']}, 'to_name': {'type': 'string'}, 'to': {'type': 'string'},
                'cc': {'type': 'array', 'items': {'type': 'string'}}, 'subject': {'type': 'string'}, 'body': {'type': 'string'}}}
            self.stage = 'the brain is writing'
            out = self._ask(ask, schema, timeout=ORDER_WAIT)
            out = out if isinstance(out, dict) else {}
            kind = out.get('kind') if out.get('kind') in KINDS else 'answer'
            vid = next((v['id'] for v in self.w.ventures() if v['name'].lower() == str(out.get('venture', '')).lower()), '')
            res['kind'] = kind
            if kind == 'mail' and str(out.get('body', '')).strip():
                to = self.resolve(out.get('to_name', ''), out.get('to', ''))
                cc = [a for a in (self.resolve('', c) for c in (out.get('cc') or [])[:5]) if a]
                note = '' if to else ('Vithoba does not know an address for %s yet: type it in TO.' % (out.get('to_name') or 'them'))
                did = self.s._w('INSERT INTO drafts(asked, to_addr, cc, subject, body, sender, venture, note, created) VALUES(?,?,?,?,?,?,?,?,?)',
                                (text[:500], to, ','.join(cc), str(out.get('subject', ''))[:200], str(out.get('body', ''))[:8000],
                                 self._from_for(to), vid, note, self.clock()))
                res['draft'] = did
                res['answer'] = 'A draft to %s is ready for you to read. Nothing is sent until you press SEND.' % (out.get('to_name') or to or 'them')
            elif kind == 'task' and str(out.get('task', '')).strip():
                it = self.w.capture(str(out['task'])[:300], venture=vid or None, origin='vithoba', filed_by='brain' if vid else None)
                res['item'] = it['id']
                res['answer'] = 'On your plate: ' + it['text']
            else:
                res['kind'] = 'answer'
                res['answer'] = str(out.get('answer') or '').strip()[:3000] or 'The brain had nothing to say to that. Try putting it another way.'
        except Exception as e:
            logging.warning('doing what he said: %s', e)
            if 'timed out' in str(e).lower():
                res['answer'] = ('The brain took longer than %d s, so Vithoba stopped waiting. It may be busy sorting mail; '
                                 'try again in a minute.' % ORDER_WAIT)
            else:
                res['answer'] = 'The brain could not do that just now (%s).' % str(e)[:120]
        finally:
            logging.info('doing what he said: %.0f s', time.time() - t0)
            if turn == self.turn:                                 # not if he stopped waiting meanwhile
                self.s.put('order', res)
                self.doing, self.stage = False, ''

    def _from_for(self, to):
        """Send from the account he has had mail from them in, if one stands out."""
        if not to:
            return ''
        r = self.s._q("SELECT account FROM mail WHERE lower(sender) LIKE ? ORDER BY at DESC", ('%' + to.lower() + '%',), one=True)
        acct = r['account'] if r else ''
        for a in self.accts:
            if a['name'] == acct and a['addresses']:
                return a['addresses'][0]
        return ''

    # ------------------------------------------------------------ MM-11: one place to ask
    def is_order(self, text):
        return bool(ORDER.match(text or ''))

    def do_now(self, text):
        """TELL VITHOBA from the main ASK: the same, but he waits in the conversation instead."""
        text = ' '.join(str(text or '').split())
        with self.olock:
            if self.doing:
                return {'answer': 'Vithoba is still on the last thing you told it. Ask again in a moment.', 'draft': 0, 'kind': 'answer'}
            self.doing, self.said = True, ''
            self.turn += 1
        self.stage = 'the brain is writing'
        self.s.put('order', {'text': text, 'at': self.clock(), 'answer': '', 'kind': '', 'draft': 0, 'item': 0, 'busy': True})
        self._order(text, self.turn)
        return self.s.get('order') or {}

    def lookup(self, text):
        """What the house knows that bears on a question: the mail, past mail, Slack and the plate, found by its words.
        Told to the brain with the question only (not kept), so the conversation stays short."""
        words = [w for w in re.findall(r"[a-z0-9@.]{3,}", (text or '').lower()) if w not in STOP and len(w.strip('.')) >= 3]
        words = list(dict.fromkeys(w.strip('.') for w in words))[:12]
        parts = []
        try:
            if words:
                rows = self.s._q('SELECT sender, subject, at, summary, body FROM mail WHERE kind!=? ORDER BY at DESC LIMIT 1500', ('ignore',))
                rows += self.s._q('SELECT sender, subject, at, "" AS summary, body FROM archive ORDER BY at DESC LIMIT 3000')
                scored = []
                for r in rows:
                    hay = ' '.join(str(r[k] or '') for k in ('sender', 'subject', 'summary', 'body')).lower()
                    k = sum(1 for w in words if w in hay)
                    if k:
                        scored.append((k, r['at'] or 0, r))
                scored.sort(key=lambda x: (-x[0], -x[1]))
                seen, found = set(), []
                for _, _, r in scored:
                    key = (r['sender'], r['subject'])
                    if key in seen:
                        continue
                    seen.add(key)
                    found.append('- %s · %s · %s: %s' % (time.strftime('%d %b', time.localtime(r['at'] or 0)), MAIL._sender_name(r['sender']),
                                                         r['subject'][:100], (r['summary'] or ' '.join((r['body'] or '').split()))[:400]))
                    if len(found) >= 8:
                        break
                if found:
                    parts.append('MAIL THAT MENTIONS THIS (newest and closest first):\n' + '\n'.join(found))
                if self.slack is not None:
                    sl = self.slack.search(words)
                    if sl:
                        parts.append('SLACK THAT MENTIONS THIS:\n' + '\n'.join('- %s · %s · %s: %s' % (
                            time.strftime('%d %b', time.localtime(r['at'])), r['chname'], r['who'], ' '.join(r['text'].split())[:400]) for r in sl))
            parts.append(self._picture())
        except Exception as e:
            logging.warning('looking it up: %s', e)
        return '\n\n'.join(parts)

    # ------------------------------------------------------------ drafts
    def drafts(self, every=False):
        return self.s._q("SELECT * FROM drafts %s ORDER BY id DESC LIMIT 20" % ('' if every else "WHERE state='draft'"))

    def draft(self, did):
        d = self.s._q('SELECT * FROM drafts WHERE id=?', (did,), one=True)
        if not d:
            raise KeyError('no such draft')
        return d

    def edit(self, did, **kw):
        d = self.draft(did)
        if d['state'] != 'draft':
            raise ValueError('that one is already ' + d['state'])
        for k in ('to_addr', 'cc', 'subject', 'body', 'sender'):
            if k in kw:
                self.s._w('UPDATE drafts SET %s=? WHERE id=?' % k, (str(kw[k] or '')[:8000], did))
        return self.draft(did)

    def send(self, did, really=False, window=False):
        """Only when he pressed SEND and then SEND NOW (really), or OPEN IN MAIL (window: Mail shows it; he sends it there)."""
        d = self.draft(did)
        if d['state'] != 'draft':
            raise ValueError('that one is already on its way' if d['state'] == 'sending' else 'that one is already ' + d['state'])
        to = [a for a in ADDR.findall(d['to_addr'] or '')]
        cc = [a for a in ADDR.findall(d['cc'] or '')]
        if not window and not really:
            raise PermissionError('not sent: press SEND NOW to send it')
        if not to and not window:
            raise ValueError('there is no address in TO')
        with self.s.lock, self.s.db:                          # MM-11.1: one press wins; a second, while Mail is slow, does nothing
            claimed = self.s.db.execute("UPDATE drafts SET state='sending' WHERE id=? AND state='draft'", (did,)).rowcount
        if not claimed:
            raise ValueError('that one is already on its way')
        try:
            self.sender(to=to, cc=cc, subject=d['subject'], body=d['body'], sender=d['sender'], send=not window)
        except MAIL.NotAllowed:
            self.s._w("UPDATE drafts SET why=?, state='draft' WHERE id=?", ('macOS has not let Vithoba use Mail for this', did))
            raise
        except Exception as e:
            self.s._w("UPDATE drafts SET why=?, state='draft' WHERE id=?", (str(e)[:200], did))
            raise
        self.s._w("UPDATE drafts SET state=?, sent=?, why='' WHERE id=?", ('in mail' if window else 'sent', self.clock(), did))
        logging.info('draft %d %s', did, 'opened in Mail' if window else 'sent, as he asked')
        return self.draft(did)

    def discard(self, did):
        self.draft(did)
        self.s._w("UPDATE drafts SET state='discarded' WHERE id=? AND state='draft'", (did,))

    # ------------------------------------------------------------ the mail of the past months, for the docket
    def history(self, days=90, most=600, reader=None, say=print):
        """Read the last months of every inbox into the archive (nothing goes on the plate). Machine mail keeps only its heading."""
        since = self.clock() - days * 86400
        keep = lambda m: not MAIL.bulk(m['sender'], m['subject']) and not (self.m and self.m.is_muted(m['sender'], m['subject']))
        known = lambda mid: bool(self.s._q('SELECT id FROM archive WHERE mid=?', (mid,), one=True))
        found = (reader or (lambda: MAIL.read_mail_app(since, self.home, known=known, bodies=True, most=most, keep=keep)))()
        n = 0
        for m in found:
            if not m.get('mid') or known(m['mid']):
                continue
            self.s._w('INSERT INTO archive(mid, account, sender, subject, at, body, files) VALUES(?,?,?,?,?,?,?)',
                      (m['mid'], m.get('account', '')[:80], m.get('sender', '')[:200], m.get('subject', '')[:300], m.get('at') or 0,
                       (m.get('body') or '')[:4000], json.dumps(m.get('files') or [])))
            n += 1
        say('  kept %d message(s); %d with their text' % (n, sum(1 for m in found if m.get('body'))))
        return n

    def state(self):
        o = self.s.get('order') or {}
        return {'docket': self.docket(), 'advice': self.advice(), 'advising': self.advising, 'doing': self.doing, 'said': self.said,
                'stage': self.stage if self.doing else '',
                'order': o, 'drafts': self.drafts(), 'accounts': self.accts,
                'slack': self.slack.state() if self.slack is not None else None}
