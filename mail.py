"""VITHOBA MM-8 · the mail: what comes in by mail, and what he or his PA sends to Vithoba, sorted by the brain.

Every few minutes it asks the Mac's own Mail app (through AppleScript, so Vithoba never holds a password) for what
arrived in the inbox since it last looked. Each new message is read by the brain on this Mac and sorted:
  task    there is work for him: one to three short tasks go on the plate, under the right venture;
  read    something he has to open or go through (an attachment, a document): it goes on the plate as such;
  fyi     worth knowing, nothing to do: kept on the list, nothing on the plate;
  ignore  newsletters, receipts, notifications: kept out of the way.
Things shared from the iPhone ("Send to Vithoba": a WhatsApp from his PA, a text, a page) go the same way.
Nothing is sent anywhere: the mail is read on the Mac mini and stays in ~/Vithoba/data/vithoba.db.
Standard library only, Python 3.9.
"""
from __future__ import annotations

import json
import logging
import re
import subprocess
import threading
import time
from pathlib import Path

EVERY = 300                    # seconds between looks at Mail
FIRST_HOURS = 24               # the first time, look this far back
MOST = 30                      # at most this many new messages sorted in one go (the rest are kept, marked old)
KINDS = ('task', 'read', 'fyi', 'ignore')
RS, US = '\x1e', '\x1f'

HEADS = '''on run argv
  set secsBack to (item 1 of argv) as integer
  set sinceDate to (current date) - secsBack
  set RS to (ASCII character 30)
  set US to (ASCII character 31)
  if application "Mail" is not running then return "NOT RUNNING"
  set out to ""
  tell application "Mail"
    repeat with acct in (every account whose enabled is true)
      set acctName to ""
      try
        set acctName to name of acct
      end try
      set mb to missing value
      repeat with nm in {"INBOX", "Inbox"}
        try
          set mb to mailbox (nm as text) of acct
          exit repeat
        end try
      end repeat
      if mb is not missing value then
        try
          set n to count of messages of mb
          if n > 0 then
            set k to 60
            if n < k then set k to n
            if (date received of message 1 of mb) is greater than or equal to (date received of message n of mb) then
              set a to 1
              set b to k
            else
              set a to n - k + 1
              set b to n
            end if
            set ids to message id of messages a thru b of mb
            set snd to sender of messages a thru b of mb
            set sbj to subject of messages a thru b of mb
            set dts to date received of messages a thru b of mb
            repeat with j from 1 to (count of ids)
              set d to item j of dts
              if d > sinceDate then
                set out to out & (item j of ids) & US & (item j of snd) & US & (item j of sbj) & US & ((d - sinceDate) as integer) & US & acctName & US & ((a + j - 1) as text) & RS
              end if
            end repeat
          end if
        end try
      end if
    end repeat
  end tell
  return out
end run
'''

BODIES = '''on run argv
  set RS to (ASCII character 30)
  set US to (ASCII character 31)
  set out to ""
  tell application "Mail"
    repeat with x in argv
      try
        set AppleScript's text item delimiters to US
        set parts to text items of (x as text)
        set AppleScript's text item delimiters to ""
        set acct to account (item 1 of parts)
        set mb to missing value
        repeat with nm in {"INBOX", "Inbox"}
          try
            set mb to mailbox (nm as text) of acct
            exit repeat
          end try
        end repeat
        set m to message ((item 2 of parts) as integer) of mb
        if (message id of m) is (item 3 of parts) then
          set c to ""
          try
            set c to content of m
            if length of c > 4000 then set c to text 1 thru 4000 of c
          end try
          set att to ""
          try
            repeat with t in (mail attachments of m)
              set att to att & (name of t) & "|"
            end repeat
          end try
          set out to out & (item 3 of parts) & US & att & US & c & RS
        end if
      end try
    end repeat
  end tell
  return out
end run
'''
SCRIPT = HEADS + BODIES                # (both, for the tests to look at)


class NotAllowed(Exception):
    pass


class NotRunning(Exception):
    pass


def parse(out, since):
    """What the heads script printed -> [{mid, sender, subject, at, account, index}]."""
    found = []
    for rec in out.split(RS):
        f = rec.split(US)
        if len(f) < 6 or not f[0].strip():
            continue
        try:
            at = since + int(f[3].strip())
        except ValueError:
            at = since
        try:
            idx = int(f[5].strip())
        except ValueError:
            idx = 0
        found.append({'mid': f[0].strip(), 'sender': f[1].strip(), 'subject': f[2].strip(), 'at': at, 'account': f[4].strip(),
                      'index': idx, 'files': [], 'body': ''})
    return found


def parse_bodies(out):
    got = {}
    for rec in out.split(RS):
        f = rec.split(US)
        if len(f) < 3 or not f[0].strip():
            continue
        got[f[0].strip()] = {'files': [x for x in f[1].split('|') if x.strip()], 'body': US.join(f[2:]).strip()}
    return got


def _osascript(home, name, text, args, timeout):
    script = Path(home) / 'cache' / name
    script.parent.mkdir(parents=True, exist_ok=True)
    if not script.exists() or script.read_text() != text:
        script.write_text(text)
    r = subprocess.run(['osascript', str(script)] + [str(a) for a in args], capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        err = (r.stderr or '').strip()
        if '-1743' in err or 'Not authorized' in err or 'not allowed' in err.lower():
            raise NotAllowed(err)
        raise RuntimeError(err[:300] or 'osascript failed')
    return r.stdout


def read_mail_app(since, home, known=None, bodies=True):
    """Ask the Mail app for each inbox's newest messages since a time (headers in one go per account, then the text of
    only the new ones). Raises NotAllowed / NotRunning."""
    back = max(60, int(time.time() - since))
    out = _osascript(home, 'mail_heads.applescript', HEADS, [back], 300)
    if out.strip() == 'NOT RUNNING':
        raise NotRunning()
    found = parse(out, time.time() - back)
    new = [m for m in found if not (known and known(m['mid']))]
    if bodies:
        want = sorted(new, key=lambda m: -m['at'])[:MOST]
        for i in range(0, len(want), 10):
            batch = want[i:i + 10]
            args = [US.join([m['account'], str(m['index']), m['mid']]) for m in batch]
            try:
                got = parse_bodies(_osascript(home, 'mail_bodies.applescript', BODIES, args, 300))
            except NotAllowed:
                raise
            except Exception as e:
                logging.warning('mail text: %s', e)
                got = {}
            for m in batch:
                m.update(got.get(m['mid'], {}))
    return new


def _sender_name(s):
    m = re.match(r'\s*"?([^"<]+?)"?\s*<', s or '')
    return (m.group(1) if m else (s or '')).strip()[:60]


class Mail:
    def __init__(self, store, work, brain, home, threaded=True, reader=None, clock=time.time):
        self.s, self.w, self.b, self.home, self.clock = store, work, brain, Path(home), clock
        self.reader = reader or (lambda since: read_mail_app(since, self.home, known=self._known))
        self.lock = threading.Lock()
        self.status, self.why = 'waiting', ''
        self.last = 0.0
        self.busy = False
        with store.lock, store.db:
            store.db.executescript('''
                CREATE TABLE IF NOT EXISTS mail (id INTEGER PRIMARY KEY, mid TEXT UNIQUE, origin TEXT DEFAULT 'mail',
                    account TEXT DEFAULT '', sender TEXT DEFAULT '', subject TEXT DEFAULT '', at REAL, body TEXT DEFAULT '',
                    files TEXT DEFAULT '[]', kind TEXT DEFAULT '', venture TEXT DEFAULT '', summary TEXT DEFAULT '',
                    look TEXT DEFAULT '[]', state TEXT DEFAULT 'new', sorted REAL DEFAULT 0);
                CREATE INDEX IF NOT EXISTS mail_at ON mail(at);
            ''')
        work.mail = self
        if threaded:
            threading.Thread(target=self._loop, daemon=True).start()

    def _known(self, mid):
        return bool(self.s._q('SELECT id FROM mail WHERE mid=?', (mid,), one=True))

    def on(self):
        return bool(self.s.get('mail_on', True))

    # ------------------------------------------------------------ taking it in
    def look(self):
        """Read what is new in Mail, keep it, and sort it. Returns how many new."""
        with self.lock:
            if self.busy:
                return 0
            self.busy = True
        try:
            since = self.s.get('mail_since') or (self.clock() - FIRST_HOURS * 3600)
            started = self.clock()
            if self.status in ('waiting', 'not allowed', 'mail closed', 'trouble'):
                self.status = 'looking'
            try:
                found = self.reader(since - 300)              # a little overlap; what was seen before is skipped
                logging.info('mail: %d message(s) from Mail in %.0f s', len(found), self.clock() - started)
            except NotAllowed:
                self.status, self.why = 'not allowed', 'macOS has not let Vithoba read Mail yet'
                return 0
            except NotRunning:
                self.status, self.why = 'mail closed', 'the Mail app is not open'
                return 0
            except subprocess.TimeoutExpired:
                self.status, self.why = 'trouble', 'Mail took more than fifteen minutes to answer'
                return 0
            except Exception as e:
                logging.warning('reading Mail: %s', e)
                self.status, self.why = 'trouble', str(e)[:200]
                return 0
            new = []
            for m in found:
                if not m.get('mid') or self.s._q('SELECT id FROM mail WHERE mid=?', (m['mid'],), one=True):
                    continue
                mid = self.s._w('INSERT INTO mail(mid, origin, account, sender, subject, at, body, files) VALUES(?,?,?,?,?,?,?,?)',
                                (m['mid'], 'mail', m.get('account', '')[:80], m.get('sender', '')[:200], m.get('subject', '')[:300],
                                 m.get('at') or started, (m.get('body') or '')[:4000], json.dumps(m.get('files') or [])))
                new.append(mid)
            self.s.put('mail_since', started)
            self.last, self.status, self.why = started, 'reading', ''
            new.sort(key=lambda i: -(self.s._q('SELECT at FROM mail WHERE id=?', (i,), one=True)['at'] or 0))
            for i in new[MOST:]:
                self.s._w("UPDATE mail SET state='old', kind='fyi', summary='(too many at once; not sorted)' WHERE id=?", (i,))
            for i in new[:MOST]:
                self.sort(i)
            return len(new)
        finally:
            self.busy = False

    def share(self, text, origin='iphone'):
        """Something sent to Vithoba from the phone's Share menu: sorted like a mail."""
        text = str(text or '').strip()
        if not text:
            raise ValueError('nothing was shared')
        first = ' '.join(text.split())[:90]
        mid = self.s._w('INSERT INTO mail(mid, origin, sender, subject, at, body) VALUES(?,?,?,?,?,?)',
                        ('share:%f' % self.clock(), str(origin)[:24], 'shared from ' + str(origin)[:24], first, self.clock(), text[:6000]))
        if self.b.threaded:
            threading.Thread(target=self.sort, args=(mid,), daemon=True).start()
        else:
            self.sort(mid)
        return self.s._q('SELECT * FROM mail WHERE id=?', (mid,), one=True)

    # ------------------------------------------------------------ the brain sorts it
    def sort(self, mid):
        m = self.s._q('SELECT * FROM mail WHERE id=?', (mid,), one=True)
        if not m or m['state'] != 'new':
            return
        vs = self.w.ventures()
        names = [v['name'] for v in vs]
        files = json.loads(m['files'] or '[]')
        pv, person = self.w.by_person(m['sender']) if m['origin'] == 'mail' else (None, None)
        pname = next((v['name'] for v in vs if v['id'] == pv), 'no venture set')
        ask = ('Something just reached him. Sort it for him. Answer only with JSON.\n'
               'kind: "task" if there is work for him to do or someone is waiting on him; "read" if he must open or go through '
               'something (a document, an attachment, a report); "fyi" if worth knowing but nothing to do; "ignore" for newsletters, '
               'promotions, receipts, automatic notifications.\n'
               'tasks: for task or read, one to three short things to do, each under fourteen words, starting with a verb, naming '
               'who or what (e.g. "Reply to Avneer about the benchmark numbers"). Otherwise empty.\n'
               'look: the attachments or documents he needs to open, by name. summary: one line, under twenty words.\n'
               'venture: which of his ventures it belongs to, or NONE.\n\nHIS VENTURES:\n' +
               '\n'.join('- %s%s' % (v['name'], ' (%s)' % v['note'] if v.get('note') else '') for v in vs) +
               ('\n\nTHIS IS FROM SOMEONE WHO MATTERS TO HIM (%s, %s): never "ignore"; assume they may be waiting on him.' % (person, pname) if person else '') +
               '\n\n%s: %s\nSUBJECT: %s\n%s\n\n%s' % ('FROM' if m['origin'] == 'mail' else 'SHARED', m['sender'], m['subject'],
                                                     'ATTACHMENTS: ' + ', '.join(files) if files else '', (m['body'] or '')[:3500]))
        schema = {'type': 'object', 'required': ['kind', 'venture', 'summary', 'tasks', 'look'], 'properties': {
            'kind': {'type': 'string', 'enum': list(KINDS)},
            'venture': {'type': 'string', 'enum': names + ['NONE']},
            'summary': {'type': 'string'},
            'tasks': {'type': 'array', 'items': {'type': 'string'}},
            'look': {'type': 'array', 'items': {'type': 'string'}}}}
        try:
            out = self.b.o.once(self.b.model(), [{'role': 'system', 'content': self.b.system(work=False)}, {'role': 'user', 'content': ask}], schema)
        except Exception as e:
            logging.warning('sorting mail %s: %s', mid, e)
            self.why = 'the brain could not sort mail just now'
            return                                             # stays new; tried again next time
        kind = out.get('kind') if out.get('kind') in KINDS else 'fyi'
        vid = next((v['id'] for v in vs if v['name'].lower() == str(out.get('venture', '')).lower()), '')
        if person:                                             # his own list wins over the brain's guess
            vid = pv or vid
            if kind == 'ignore':
                kind = 'fyi'
        look = [str(x)[:120] for x in (out.get('look') or []) if str(x).strip()][:6]
        tasks = [str(t).strip()[:200] for t in (out.get('tasks') or []) if str(t).strip()][:3] if kind in ('task', 'read') else []
        if kind == 'read' and not tasks:
            tasks = ['Go through ' + (', '.join(look) if look else '“%s”' % m['subject'][:80])]
        who = _sender_name(m['sender']) if m['origin'] == 'mail' else m['sender']
        ref = ('MAIL%s · %s · %s' % (' ★' if person else '', who, m['subject']) if m['origin'] == 'mail' else 'SHARED · %s' % m['subject'])[:200]
        for t in tasks:
            self.w.capture(t, venture=vid or None, origin='mail' if m['origin'] == 'mail' else m['origin'], filed_by='brain', ref=ref, mail=mid)
        self.s._w('UPDATE mail SET kind=?, venture=?, summary=?, look=?, state=?, sorted=? WHERE id=?',
                  (kind, vid, str(out.get('summary', ''))[:240], json.dumps(look), 'sorted', self.clock(), mid))
        if self.why.startswith('the brain'):
            self.why = ''

    def retry(self):
        for m in self.s._q("SELECT id FROM mail WHERE state='new' ORDER BY at DESC LIMIT ?", (MOST,)):
            self.sort(m['id'])

    def _loop(self):
        time.sleep(20)                                         # let the brain wake first
        while True:
            try:
                if self.on():
                    self.look()
                    self.retry()
                self.w.auto_three()
            except Exception:
                logging.exception('the mail loop')
            time.sleep(EVERY)

    # ------------------------------------------------------------ for the page
    def open_in_mail(self, mid):
        """Show the message in the Mail app, on this Mac's own screen."""
        m = self.s._q('SELECT * FROM mail WHERE id=?', (mid,), one=True)
        if not m or m['origin'] != 'mail':
            raise KeyError('no such mail')
        url = 'message://%3c' + m['mid'].strip('<>').replace('%', '%25') + '%3e'
        subprocess.run(['open', url], capture_output=True, timeout=10)
        return True

    def state(self):
        rows = self.s._q("SELECT id, origin, account, venture, sender, subject, at, kind, venture, summary, look, state FROM mail "
                         "WHERE kind!='ignore' ORDER BY at DESC LIMIT 40")
        for r in rows:
            r['look'] = json.loads(r['look'] or '[]')
            r['who'] = _sender_name(r['sender']) if r['origin'] == 'mail' else r['sender']
            r['matters'] = bool(r['origin'] == 'mail' and self.w.by_person(r['sender'])[1])
        day = self.clock() - 86400
        counts = {k: 0 for k in KINDS}
        for r in self.s._q("SELECT kind, COUNT(*) AS n FROM mail WHERE at>? GROUP BY kind", (day,)):
            if r['kind'] in counts:
                counts[r['kind']] = r['n']
        waiting = self.s._q("SELECT COUNT(*) AS n FROM mail WHERE state='new'", one=True)['n']
        return {'sorting': self.s._q("SELECT COUNT(*) AS n FROM mail WHERE state='new'", one=True)['n'] if self.busy else 0, 'on': self.on(), 'status': self.status if self.on() else 'off', 'why': self.why, 'last': self.last,
                'recent': rows, 'day': counts, 'waiting': waiting, 'busy': self.busy}
