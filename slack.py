"""VITHOBA MM-11 · Slack, read only.

He makes a small Slack app of his own in his workspace with read-only user scopes and pastes its user key
(xoxp-...) on page 7 · MAIL. Every few minutes Vithoba reads what is new in the conversations he is in (channels,
private channels, group DMs, DMs) into the house's own database, so the brain can see it: in ASK, in suggestions,
and when he asks about someone. Vithoba never writes to Slack: only the read methods below can be called at all.
Internal (customer-built) apps keep Slack's ordinary rate limits; we still go gently, one call a second or so.
Standard library only, Python 3.9.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

API = 'https://slack.com/api/'
READ_ONLY = ('auth.test', 'users.conversations', 'conversations.history', 'users.list')   # nothing else is ever called
EVERY = 300                    # seconds between looks
FIRST = 14 * 86400             # the first look at a conversation goes two weeks back
KEEP = 60 * 86400              # messages older than this are let go
GAP = 1.1                      # seconds between calls
PER_ROUND = 60                 # conversations looked at in one round (besides all that spoke this week)


class NotAllowed(Exception):
    pass


def _fetch(method, params, token, timeout=30):
    if method not in READ_ONLY:
        raise NotAllowed('Vithoba only reads Slack: %s is not allowed' % method)
    url = API + method + '?' + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + token})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:
                time.sleep(min(60, int(e.headers.get('Retry-After') or 5)))
                continue
            raise
    return {}


_MENTION = re.compile(r'<@([A-Z0-9]+)(?:\|[^>]*)?>')
_LINK = re.compile(r'<(https?://[^|>]+)(?:\|([^>]*))?>')
_CHAN = re.compile(r'<#[A-Z0-9]+\|([^>]*)>')


class Slack:
    def __init__(self, store, threaded=True, fetch=None, clock=time.time, gap=GAP):
        self.s, self.threaded, self.clock, self.gap = store, threaded, clock, gap
        self.fetch = fetch or _fetch
        self.busy, self.why, self.last = False, '', 0
        self.names = {}
        self.lock = threading.Lock()
        self.convs = 0
        with store.lock, store.db:
            store.db.executescript('''
                CREATE TABLE IF NOT EXISTS slack (id INTEGER PRIMARY KEY, ch TEXT, chname TEXT DEFAULT '', kind TEXT DEFAULT '',
                ts TEXT, user TEXT DEFAULT '', who TEXT DEFAULT '', text TEXT DEFAULT '', at REAL, thread TEXT DEFAULT '',
                tohim INTEGER DEFAULT 0, UNIQUE(ch, ts));
                CREATE INDEX IF NOT EXISTS slack_at ON slack(at);
            ''')
        if threaded:
            threading.Thread(target=self._loop, daemon=True).start()

    # ------------------------------------------------------------ the key
    def token(self):
        return self.s.get('slack_token') or ''

    def set_token(self, tok):
        tok = re.sub(r'\s+', '', str(tok or '')).strip('"\'')
        if tok and not re.match(r'^xox[a-z]?[A-Za-z0-9.]*-[A-Za-z0-9-]+$', tok):
            raise ValueError('Wrong key: copy the User OAuth Token (xoxp-…) from OAuth & Permissions')
        self.s.put('slack_token', tok)
        self.s.put('slack_me', None)
        self.why = ''
        if tok:
            (threading.Thread(target=self.look, daemon=True).start() if self.threaded else self.look())
        return self.state()

    def _call(self, method, **params):
        out = self.fetch(method, params, self.token())
        if not out.get('ok'):
            raise RuntimeError(out.get('error') or 'Slack said no')
        time.sleep(self.gap)
        return out

    # ------------------------------------------------------------ reading
    def look(self):
        if not self.token() or not self.lock.acquire(blocking=False):
            return 0
        self.busy, n = True, 0
        try:
            me = self.s.get('slack_me')
            if not me:
                a = self._call('auth.test')
                me = {'user': a.get('user_id', ''), 'team': a.get('team', '')}
                self.s.put('slack_me', me)
            self._people()
            seen = self.s.get('slack_seen') or {}
            convs, cursor = [], ''
            while True:
                r = self._call('users.conversations', types='public_channel,private_channel,mpim,im', exclude_archived='true',
                               limit=200, cursor=cursor)
                convs += r.get('channels') or []
                cursor = (r.get('response_metadata') or {}).get('next_cursor') or ''
                if not cursor:
                    break
            checked = self.s.get('slack_checked') or {}
            n += self._round(convs[::-1], me['user'], seen, checked)     # Slack lists the oldest first: newest first here
            self.s.put('slack_seen', seen)
            self.s.put('slack_checked', checked)
            self.convs = len(convs)
            self.s._w('DELETE FROM slack WHERE at<?', (self.clock() - KEEP,))
            self.why, self.last = '', self.clock()
            if n:
                logging.info('slack: %d new message(s)', n)
        except Exception as e:
            self.why = {'invalid_auth': 'Slack does not accept this key any more: make a new one and paste it again.',
                        'not_authed': 'Slack did not get the key.', 'missing_scope': 'The key is missing a permission: see the steps again.',
                        'token_revoked': 'This key was switched off in Slack.'}.get(str(e), 'Could not read Slack just now (%s).' % str(e)[:80])
            logging.warning('slack: %s', e)
        finally:
            self.busy = False
            self.lock.release()
        return n

    def _round(self, convs, me, seen, checked):
        """MM-11.3: which conversations to read this round. He is in hundreds (mostly group DMs). Every round: all that
        spoke in the last week; then those looked at longest ago, so every one is reached within a few rounds. The very
        first round reads them all (a few minutes, once)."""
        now, n = self.clock(), 0
        first = not checked
        live = [c for c in convs if float(seen.get(c['id'], 0) or 0) > now - 7 * 86400]
        rest = sorted((c for c in convs if c not in live), key=lambda c: checked.get(c['id'], 0))
        pick = live + rest[:(len(rest) if first else max(0, PER_ROUND - len(live)))]
        for c in pick:
            try:
                n += self._read(c, me, seen)
            except Exception as e:                                 # one conversation Slack will not show: go on with the rest
                if str(e) in ('invalid_auth', 'token_revoked', 'not_authed', 'account_inactive', 'missing_scope'):
                    raise
                logging.info('slack %s: %s', c.get('id'), e)
            checked[c['id']] = now
        return n

    def _people(self):
        if self.names and self.clock() - (self.s.get('slack_people_at') or 0) < 86400:
            return
        names = self.s.get('slack_people') or {}
        if not names or self.clock() - (self.s.get('slack_people_at') or 0) > 86400:
            cursor = ''
            while True:
                r = self._call('users.list', limit=200, cursor=cursor)
                for u in r.get('members') or []:
                    p = u.get('profile') or {}
                    names[u['id']] = p.get('real_name') or p.get('display_name') or u.get('name') or u['id']
                cursor = (r.get('response_metadata') or {}).get('next_cursor') or ''
                if not cursor:
                    break
            self.s.put('slack_people', names)
            self.s.put('slack_people_at', self.clock())
        self.names = names

    def _chname(self, c):
        if c.get('is_im'):
            return 'DM · ' + self.names.get(c.get('user', ''), c.get('user', ''))
        if c.get('is_mpim'):                                   # mpdm-anju.hiranwar--avneer.bhadauria--digvijay-1: who is in it
            me = (self.s.get('slack_me') or {}).get('user', '')
            handles = re.sub(r'^mpdm-|-\d+$', '', c.get('name') or '').split('--')
            mine = self.names.get(me, '').lower()
            who = [h for h in handles if h and not h.startswith('digvijay') and h.lower() != mine]
            return 'group · ' + ', '.join(who)[:120]
        return '#' + (c.get('name') or c['id'])

    def plain(self, text):
        text = _MENTION.sub(lambda m: '@' + self.names.get(m.group(1), m.group(1)), text or '')
        text = _CHAN.sub(lambda m: '#' + m.group(1), text)
        text = _LINK.sub(lambda m: m.group(2) or m.group(1), text)
        return text.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')

    def _read(self, c, me, seen):
        oldest = seen.get(c['id']) or '%.6f' % (self.clock() - FIRST)
        r = self._call('conversations.history', channel=c['id'], oldest=oldest, limit=100)
        msgs, n = r.get('messages') or [], 0
        kind = 'dm' if c.get('is_im') else 'group' if c.get('is_mpim') else 'channel'
        name = self._chname(c)
        for m in msgs:
            ts = m.get('ts') or ''
            if float(ts or 0) > float(seen.get(c['id'], 0) or 0):
                seen[c['id']] = ts
            if m.get('subtype') in ('channel_join', 'channel_leave', 'bot_add', 'channel_topic', 'channel_purpose'):
                continue
            raw = m.get('text') or ''
            who = self.names.get(m.get('user', ''), m.get('username') or m.get('user') or 'someone')
            tohim = int(m.get('user') != me and (kind == 'dm' or ('<@%s' % me) in raw))
            with self.s.lock, self.s.db:
                cur = self.s.db.execute('INSERT OR IGNORE INTO slack(ch, chname, kind, ts, user, who, text, at, thread, tohim) VALUES(?,?,?,?,?,?,?,?,?,?)',
                                        (c['id'], name, kind, ts, m.get('user', ''), who, self.plain(raw)[:4000], float(ts or 0),
                                         m.get('thread_ts', ''), tohim))
                n += cur.rowcount
        return n

    def _loop(self):
        time.sleep(40)
        while True:
            try:
                self.look()
            except Exception:
                logging.exception('the slack loop')
            time.sleep(EVERY)

    # ------------------------------------------------------------ for the brain and the page
    def to_him(self, days=2, most=12):
        return self.s._q('SELECT chname, who, text, at FROM slack WHERE tohim=1 AND at>? ORDER BY at DESC LIMIT ?',
                         (self.clock() - days * 86400, most))

    def search(self, words, most=8):
        if not words:
            return []
        rows = self.s._q('SELECT chname, who, text, at FROM slack WHERE at>? ORDER BY at DESC LIMIT 4000', (self.clock() - KEEP,))
        scored = []
        for r in rows:
            hay = (r['who'] + ' ' + r['chname'] + ' ' + r['text']).lower()
            k = sum(1 for w in words if w in hay)
            if k:
                scored.append((k, r['at'], r))
        scored.sort(key=lambda x: (-x[0], -x[1]))
        return [r for _, _, r in scored[:most]]

    def state(self):
        me = self.s.get('slack_me') or {}
        n = self.s._q('SELECT COUNT(*) AS n FROM slack', one=True)['n']
        return {'on': bool(self.token()), 'team': me.get('team', ''), 'busy': self.busy, 'why': self.why, 'last': self.last, 'count': n,
                'convs': self.convs,
                'key': (self.token()[:9] + '…') if self.token() else ''}
