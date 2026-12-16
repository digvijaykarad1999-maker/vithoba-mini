"""VITHOBA MM-7 · 7 TODAY: the work side of the house brain.

For a man with too many things on at once (SDE, Vishanti Gurukul, flo101, Dimiverse): it keeps
  * the ventures, by name, with the words that give each one away;
  * the plate: every thing he captures, filed under a venture: by its words when they say it plainly, otherwise by the
    brain (a short question to the model on this Mac), and by him whenever he moves it;
  * today's three: at most three things for the day, chosen by him or suggested by the brain;
  * focus: one venture at a time, a timer that ends by itself, and a log of where the hours actually went;
  * the week: hours and things done for each venture over seven days, the quiet one named, and an evening review the
    brain writes from all of it (kept as a conversation in ASK).
All of it lives in the same database as the rest (~/Vithoba/data/vithoba.db), in tables of its own; nothing else is changed.
Standard library only, Python 3.9.
"""
from __future__ import annotations

import difflib
import json
import logging
import re
import threading
import time

DEFAULT_VENTURES = [
    {'id': 'sde', 'name': 'SDE', 'note': '', 'words': ['sde']},
    {'id': 'vishanti', 'name': 'Vishanti Gurukul', 'note': '', 'words': ['vishanti', 'gurukul']},
    {'id': 'flo101', 'name': 'flo101', 'note': 'startup, Bangalore', 'words': ['flo101', 'flo 101', 'flo']},
    {'id': 'dimiverse', 'name': 'Dimiverse', 'note': 'startup, Delhi', 'words': ['dimiverse', 'dimi']},
]
MAX_VENTURES = 8
DEFAULT_PEOPLE = ['Avneer Badhuria', 'Nitish Chitkara', 'Vinayak Kshirsagar', 'Suhrud Neurgaonkar', 'Dr. Malhar Pangrikar',
                  'Dr. Sunil Karad', 'Vinay Patil', 'Karan Yengul']     # people who matter to him, any venture (16 Dec 2026)
THREE = 3
LENGTHS = (25, 50, 90)                     # the focus lengths offered, in minutes
WEEK = 7


def day_of(t):
    return time.strftime('%Y-%m-%d', time.localtime(t))


def _slug(name, taken):
    base = re.sub(r'[^a-z0-9]+', '', name.lower())[:16] or 'v'
    s, n = base, 2
    while s in taken:
        s, n = '%s%d' % (base, n), n + 1
    return s


class Work:
    def __init__(self, store, brain, threaded=True, clock=time.time):
        self.s, self.b, self.threaded, self.clock = store, brain, threaded, clock
        self.lock = threading.RLock()
        self.suggesting = False
        self.said = ''                      # the brain's last word on the three (or why it could not)
        with store.lock, store.db:
            store.db.executescript('''
                CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY, text TEXT, venture TEXT DEFAULT '',
                    state TEXT DEFAULT 'open', filed TEXT DEFAULT '', day TEXT DEFAULT '', rank INTEGER DEFAULT 0,
                    why TEXT DEFAULT '', created REAL, done_at REAL DEFAULT 0, origin TEXT DEFAULT '');
                CREATE INDEX IF NOT EXISTS items_state ON items(state, id);
                CREATE TABLE IF NOT EXISTS focus (id INTEGER PRIMARY KEY, venture TEXT, item INTEGER DEFAULT 0,
                    started REAL, planned INTEGER, ended REAL DEFAULT 0, how TEXT DEFAULT '');
                CREATE INDEX IF NOT EXISTS focus_started ON focus(started);
            ''')
        cols = {r['name'] for r in store._q('PRAGMA table_info(items)')}
        for col, decl in (('ref', "TEXT DEFAULT ''"), ('mail', 'INTEGER DEFAULT 0'), ('due', "TEXT DEFAULT ''")):   # MM-8: where a thing came from
            if col not in cols:
                store._w('ALTER TABLE items ADD COLUMN %s %s' % (col, decl))
        self.mail = None                    # the mail reader (mail.py), when there is one
        self.act = None                     # the docket, suggestions and drafts (act.py), when there is one
        if store.get('ventures') is None:
            store.put('ventures', DEFAULT_VENTURES)
        if store.get('people') is None:
            store.put('people', DEFAULT_PEOPLE)
        brain.hooks.append(self.context)
        for it in self.s._q("SELECT id FROM items WHERE filed='filing'"):     # left half-filed when the brain last stopped
            self._file_later(it['id'])

    def today(self):
        return day_of(self.clock())

    # ------------------------------------------------------------ the ventures
    def ventures(self):
        return self.s.get('ventures') or []

    def venture(self, vid):
        return next((v for v in self.ventures() if v['id'] == vid), None)

    def set_ventures(self, items):
        old = {v['id']: v for v in self.ventures()}
        clean, taken = [], set()
        for v in (items or [])[:MAX_VENTURES]:
            name = ' '.join(str(v.get('name', '')).split())[:40]
            if not name:
                continue
            vid = str(v.get('id') or '')
            if vid not in old or vid in taken:
                vid = _slug(name, taken | set(old))
            taken.add(vid)
            words = v.get('words', [])
            if isinstance(words, str):
                words = words.split(',')
            words = [' '.join(str(w).lower().split())[:30] for w in words if str(w).strip()][:12]
            people = v.get('people', [])
            if isinstance(people, str):
                people = people.split(',')
            people = [' '.join(str(x).split())[:80] for x in people if str(x).strip()][:30]
            clean.append({'id': vid, 'name': name, 'note': ' '.join(str(v.get('note', '')).split())[:120], 'words': words, 'people': people})
        if not clean:
            raise ValueError('keep at least one venture')
        gone = set(old) - taken
        for vid in gone:                                              # their things stay on the plate, unfiled
            self.s._w("UPDATE items SET venture='', filed='' WHERE venture=?", (vid,))
        self.s.put('ventures', clean)
        return clean

    def people(self):
        return self.s.get('people') or []

    def set_people(self, people):
        if isinstance(people, str):
            people = people.split(',')
        clean = [' '.join(str(x).split())[:80] for x in (people or []) if str(x).strip()][:60]
        self.s.put('people', clean)
        return clean

    def by_person(self, sender):
        """(venture or '', who) if the sender is someone who matters (by address, or by every part of the name), else (None, None)."""
        low = ' ' + re.sub(r'[^a-z0-9@.]+', ' ', str(sender or '').lower()) + ' '
        def hit(p):
            p = p.lower().strip()
            if '@' in p:
                return re.sub(r'[^a-z0-9@.]+', ' ', p).strip() in low
            parts = [w for w in re.sub(r'[^a-z0-9]+', ' ', p).split() if w not in ('dr', 'mr', 'mrs', 'ms', 'prof')]
            have = re.sub(r'[^a-z0-9]+', ' ', low).split()
            def near(w):                                       # a slip of one or two letters in a long name still counts
                return ' %s ' % w in low or ' %s.' % w in low or (len(w) >= 6 and any(
                    len(h) >= 6 and h[0] == w[0] and difflib.SequenceMatcher(None, w, h).ratio() >= 0.85 for h in have))
            return bool(parts) and all(near(w) for w in parts)
        for v in self.ventures():
            for p in v.get('people') or []:
                if hit(p):
                    return v['id'], p
        for p in self.people():
            if hit(p):
                return '', p
        return None, None

    def by_words(self, text):
        """The venture the words name plainly, if exactly one does."""
        low = ' ' + re.sub(r'[^a-z0-9#]+', ' ', text.lower()) + ' '
        hits = []
        for v in self.ventures():
            words = set(v.get('words') or []) | {v['name'].lower()}
            for w in words:
                w = re.sub(r'[^a-z0-9]+', ' ', w).strip()
                if w and (' %s ' % w in low or ' #%s ' % w.replace(' ', '') in low):
                    hits.append(v['id'])
                    break
        return hits[0] if len(hits) == 1 else None

    # ------------------------------------------------------------ the plate
    def item(self, iid):
        return self.s._q('SELECT * FROM items WHERE id=?', (iid,), one=True)

    def capture(self, text, venture=None, origin='deck', today=False, filed_by=None, ref='', mail=0, due=''):
        text = ' '.join(str(text or '').split())[:500]
        if not text:
            raise ValueError('nothing to capture')
        if venture and self.venture(venture):
            vid, filed = venture, filed_by or 'you'
        else:
            vid = self.by_words(text) or ''
            filed = 'words' if vid else ('' if filed_by else 'filing')
        iid = self.s._w('INSERT INTO items(text, venture, filed, created, origin, ref, mail, due) VALUES(?,?,?,?,?,?,?,?)',
                        (text, vid, filed, self.clock(), str(origin)[:24], str(ref)[:200], int(mail or 0), str(due or '')[:10]))
        if today:
            try:
                self.pick(iid, True)
            except ValueError:
                pass
        if filed == 'filing':
            self._file_later(iid)
        return self.item(iid)

    def _file_later(self, iid):
        if self.threaded:
            threading.Thread(target=self.file_with_brain, args=(iid,), daemon=True).start()
        else:
            self.file_with_brain(iid)

    def file_with_brain(self, iid):
        it = self.item(iid)
        if not it or it['filed'] != 'filing':
            return
        vs = self.ventures()
        names = [v['name'] for v in vs]
        choice = None
        try:
            ask = ('File this note of his under one of his ventures. Answer only with JSON.\n\nHIS VENTURES:\n' +
                   '\n'.join('- %s%s' % (v['name'], ' (%s)' % v['note'] if v.get('note') else '') for v in vs) +
                   '\n\nTHE NOTE: ' + it['text'] + '\n\nIf it clearly belongs to none of them, or you cannot tell, say "UNSURE".')
            schema = {'type': 'object', 'properties': {'venture': {'type': 'string', 'enum': names + ['UNSURE']}}, 'required': ['venture']}
            out = self.b.o.once(self.b.model(), [{'role': 'system', 'content': self.b.system(work=False)}, {'role': 'user', 'content': ask}], schema)
            said = str((out or {}).get('venture', ''))
            choice = next((v['id'] for v in vs if v['name'].lower() == said.lower()), None)
        except Exception as e:
            logging.warning('filing %s: %s', iid, e)
        it = self.item(iid)
        if it and it['filed'] == 'filing':                            # he may have filed it himself meanwhile
            self.s._w('UPDATE items SET venture=?, filed=? WHERE id=?', (choice or '', 'brain' if choice else '', iid))

    def change(self, iid, **kw):
        it = self.item(iid)
        if not it:
            raise KeyError('no such thing')
        if 'venture' in kw:
            v = kw['venture'] or ''
            if v and not self.venture(v):
                raise ValueError('no such venture')
            self.s._w('UPDATE items SET venture=?, filed=? WHERE id=?', (v, 'you' if v else '', iid))
        if 'text' in kw:
            t = ' '.join(str(kw['text'] or '').split())[:500]
            if t:
                self.s._w('UPDATE items SET text=? WHERE id=?', (t, iid))
        if 'state' in kw:
            st = kw['state']
            if st not in ('open', 'done', 'dropped'):
                raise ValueError('no such state')
            self.s._w('UPDATE items SET state=?, done_at=? WHERE id=?', (st, self.clock() if st == 'done' else 0, iid))
        return self.item(iid)

    def plate(self):
        return self.s._q("SELECT * FROM items WHERE state='open' ORDER BY CASE WHEN due='' THEN 1 ELSE 0 END, due, id DESC LIMIT 500")

    def done_on(self, day):
        return [i for i in self.s._q("SELECT * FROM items WHERE state='done' AND done_at>? ORDER BY done_at DESC",
                                     (self.clock() - 86400 * 2,)) if day_of(i['done_at']) == day]

    # ------------------------------------------------------------ today's three
    def three(self):
        return self.s._q("SELECT * FROM items WHERE day=? AND state!='dropped' ORDER BY rank, id", (self.today(),))

    def pick(self, iid, on=True, why=''):
        it = self.item(iid)
        if not it:
            raise KeyError('no such thing')
        if not on:
            self.s._w("UPDATE items SET day='', rank=0, why='' WHERE id=?", (iid,))
            return self.three()
        now3 = self.three()
        if any(x['id'] == iid for x in now3):
            return now3
        if len(now3) >= THREE:
            raise ValueError('three already: finish or take one off first')
        if it['state'] != 'open':
            raise ValueError('that one is not open')
        rank = max([x['rank'] for x in now3] + [0]) + 1
        self.s._w('UPDATE items SET day=?, rank=?, why=? WHERE id=?', (self.today(), rank, str(why)[:200], iid))
        return self.three()

    def suggest(self):
        """The brain picks the open slots of today's three from the plate, minding the week."""
        if self.suggesting:
            return False
        self.suggesting, self.said = True, ''
        (threading.Thread(target=self._suggest, daemon=True).start() if self.threaded else self._suggest())
        return True

    def _suggest(self):
        try:
            keep = [x for x in self.three() if x['state'] == 'done']
            free = THREE - len(keep)
            plate = [i for i in self.plate()][:120]
            if free <= 0 or not plate:
                self.said = 'Nothing to choose: ' + ('today already has three done.' if free <= 0 else 'the plate is empty. Capture a few things first.')
                return
            vs = {v['id']: v['name'] for v in self.ventures()}
            wk = self.week()
            plate = plate[:60]
            lines = ['%d. [%s] %s (captured %s%s%s)' % (n + 1, vs.get(i['venture'], 'unfiled'), i['text'], _age(self.clock() - i['created']),
                                                     ', ' + i['ref'] if i.get('ref') else '', ', DUE ' + i['due'] if i.get('due') else '')
                     for n, i in enumerate(plate)]
            hours = ['- %s: %s focused, %d done' % (r['name'], _hm(r['minutes']), r['done']) for r in wk['ventures']]
            ask = ('Choose %d thing(s) from his plate for today, %s. Prefer what moves a venture forward, what is waiting on him '
                   '(things from his mail or his PA that someone is waiting on count most, and anything DUE today or in the next two days comes first), '
                   'and a venture that has been quiet this week; do not pick three from one venture unless one is clearly urgent. '
                   'Give each its number from the list below and a reason of at most twelve words, and one short sentence for him about the day. '
                   'Answer only with JSON, like {"picks": [{"n": 3, "why": "..."}], "note": "..."}.\n\n'
                   'THE WEEK SO FAR:\n%s\n\nHIS PLATE:\n%s') % (free, time.strftime('%A %d %B', time.localtime(self.clock())),
                                                              '\n'.join(hours), '\n'.join(lines))
            schema = {'type': 'object', 'required': ['picks', 'note'], 'properties': {
                'picks': {'type': 'array', 'items': {'type': 'object', 'required': ['n', 'why'],
                                                     'properties': {'n': {'type': 'integer'}, 'why': {'type': 'string'}}}},
                'note': {'type': 'string'}}}
            try:
                out = self.b.o.once(self.b.model(), [{'role': 'system', 'content': self.b.system(work=False)}, {'role': 'user', 'content': ask}], schema)
            except Exception as e:
                logging.warning('suggesting the three: %s', e)
                out = {}
            picks = []
            for p in (out or {}).get('picks') or [] if isinstance(out, dict) else []:
                p = p if isinstance(p, dict) else {'n': p}
                raw = p.get('n', p.get('id', p.get('number')))
                found = re.search(r'\d+', str(raw if raw is not None else ''))
                n = int(found.group(0)) if found else 0
                item = plate[n - 1] if 1 <= n <= len(plate) else next((i for i in plate if i['id'] == n), None)
                if item and item['id'] not in [x[0] for x in picks]:
                    picks.append((item['id'], str(p.get('why', ''))[:160]))
            note = str((out or {}).get('note', ''))[:300] if isinstance(out, dict) else ''
            if len(picks) < free:                                    # the brain gave too few it could use: fill by rule
                logging.info('suggesting the three: the brain gave %d usable pick(s); the rest by rule (answer: %s)', len(picks), str(out)[:300])
                for iid, why in self._rule_picks(plate, free, {x[0] for x in picks}):
                    picks.append((iid, why))
                if not note:
                    note = 'Chosen by what is due first, then what someone is waiting on, one per venture where possible.'
            if not picks:
                self.said = 'Nothing on the plate could be chosen.'
                return
            for x in self.three():                                   # the open picks make way; what is done stays
                if x['state'] != 'done':
                    self.pick(x['id'], False)
            for pid, why in picks[:free]:
                self.pick(pid, True, why)
            self.said = note
        except Exception as e:
            logging.warning('suggesting the three: %s', e)
            self.said = 'The brain could not choose just now (%s).' % str(e)[:120]
        finally:
            self.suggesting = False

    def _rule_picks(self, plate, free, taken):
        """Without the brain: due soonest, then mail from people who matter, then other mail, then the oldest; one per venture first."""
        today = time.strftime('%Y-%m-%d', time.localtime(self.clock()))
        def rank(i):
            ref = i.get('ref') or ''
            return (0 if i.get('due') and i['due'] <= today else 1 if i.get('due') else 2,
                    i.get('due') or '9', 0 if '★' in ref else 1 if ref else 2, i['created'])
        pool = sorted((i for i in plate if i['id'] not in taken), key=rank)
        out, seen = [], set()
        for second in (False, True):
            for i in pool:
                if len(out) >= free:
                    return out
                if i['id'] in [x[0] for x in out] or (not second and (i['venture'] or '?') in seen):
                    continue
                seen.add(i['venture'] or '?')
                why = ('due ' + i['due']) if i.get('due') else ('someone is waiting on you' if (i.get('ref') or '').startswith(('MAIL', 'SHARED')) else 'on your plate longest')
                out.append((i['id'], why))
        return out

    # ------------------------------------------------------------ focus
    def running(self):
        """The focus session under way, closing it first if its time has run out."""
        f = self.s._q('SELECT * FROM focus WHERE ended=0 ORDER BY id DESC', one=True)
        if f and self.clock() >= f['started'] + f['planned'] * 60:
            self.s._w("UPDATE focus SET ended=?, how='time' WHERE id=?", (f['started'] + f['planned'] * 60, f['id']))
            return None
        return f

    def start(self, venture, minutes, item=0):
        if not self.venture(venture):
            raise ValueError('choose a venture to focus on')
        try:
            minutes = int(minutes)
        except (TypeError, ValueError):
            raise ValueError('how many minutes?')
        if not 5 <= minutes <= 180:
            raise ValueError('between 5 and 180 minutes')
        with self.lock:
            self.stop('switched')
            it = self.item(int(item or 0)) if item else None
            fid = self.s._w('INSERT INTO focus(venture, item, started, planned) VALUES(?,?,?,?)',
                            (venture, it['id'] if it else 0, self.clock(), minutes))
        return self.s._q('SELECT * FROM focus WHERE id=?', (fid,), one=True)

    def stop(self, how='stopped'):
        with self.lock:
            f = self.running()
            if f:
                self.s._w('UPDATE focus SET ended=?, how=? WHERE id=?', (self.clock(), how, f['id']))
            return f

    def last_finished(self):
        f = self.s._q("SELECT * FROM focus WHERE ended>0 ORDER BY id DESC", one=True)
        return f if f and f['how'] == 'time' and self.clock() - f['ended'] < 900 else None

    def minutes(self, since):
        """Focused minutes since a time, per venture (a running session counts so far)."""
        out = {}
        for f in self.s._q('SELECT * FROM focus WHERE started>=? OR ended=0 OR ended>=?', (since, since)):
            a = max(f['started'], since)
            b = f['ended'] or min(self.clock(), f['started'] + f['planned'] * 60)
            if b > a:
                out[f['venture']] = out.get(f['venture'], 0) + (b - a) / 60
        return out

    # ------------------------------------------------------------ the week
    def week(self):
        t = self.clock()
        lt = time.localtime(t)
        midnight = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1))
        start = midnight - 86400 * (WEEK - 1)
        mins, today = self.minutes(start), self.minutes(midnight)
        done = {}
        for i in self.s._q("SELECT venture FROM items WHERE state='done' AND done_at>=?", (start,)):
            done[i['venture']] = done.get(i['venture'], 0) + 1
        openn = {}
        for i in self.s._q("SELECT venture, COUNT(*) AS n FROM items WHERE state='open' GROUP BY venture"):
            openn[i['venture']] = i['n']
        rows = [{'id': v['id'], 'name': v['name'], 'minutes': round(mins.get(v['id'], 0)), 'today': round(today.get(v['id'], 0)),
                 'done': done.get(v['id'], 0), 'open': openn.get(v['id'], 0)} for v in self.ventures()]
        quiet = None
        if rows and any(r['minutes'] or r['done'] for r in rows):
            quiet = min(rows, key=lambda r: (r['minutes'], r['done']))['id']
        return {'ventures': rows, 'quiet': quiet, 'total': sum(r['minutes'] for r in rows), 'unfiled': openn.get('', 0),
                'from': day_of(start), 'to': day_of(t)}

    # ------------------------------------------------------------ the evening review (written by the brain, kept in ASK)
    def facts(self):
        """What the brain is told for a review: today, the three, the week, the plate."""
        vs = {v['id']: v['name'] for v in self.ventures()}
        wk = self.week()
        th = self.three()
        done = self.done_on(self.today())
        lines = ['TODAY (%s):' % time.strftime('%A %d %B', time.localtime(self.clock()))]
        lines += ['- three for today: ' + ('; '.join('%s [%s]%s' % (x['text'], vs.get(x['venture'], 'unfiled'), ' DONE' if x['state'] == 'done' else ' not done')
                                                     for x in th) or 'none were chosen')]
        lines += ['- done today: ' + ('; '.join('%s [%s]' % (x['text'], vs.get(x['venture'], 'unfiled')) for x in done) or 'nothing marked done')]
        lines += ['- focused today: ' + (', '.join('%s %s' % (r['name'], _hm(r['today'])) for r in wk['ventures'] if r['today']) or 'no focus sessions')]
        lines += ['', 'THE LAST SEVEN DAYS:']
        lines += ['- %s: %s focused, %d done, %d still open' % (r['name'], _hm(r['minutes']), r['done'], r['open']) for r in wk['ventures']]
        if wk['quiet']:
            lines += ['- the quietest: ' + vs.get(wk['quiet'], '')]
        plate = self.plate()[:60]
        lines += ['', 'STILL ON HIS PLATE (%d):' % len(self.plate())]
        lines += ['- [%s] %s' % (vs.get(i['venture'], 'unfiled'), i['text']) for i in plate]
        return '\n'.join(lines)

    def review(self):
        title = 'Evening review · ' + time.strftime('%A %d %B', time.localtime(self.clock()))
        ctx = ('\n\nTONIGHT HE WANTS HIS EVENING REVIEW. Use only the facts below. In under 180 words of plain prose (no lists, '
               'no headings): what moved today, where his hours went this week and which venture has been neglected, '
               'and the one thing to start tomorrow with. Be honest and kind; no pep talk.\n\n' + self.facts())
        job = self.b.ask(title, think=False, origin='review', context=ctx)
        reviews = self.s.get('reviews') or {}
        reviews[self.today()] = job.chat
        self.s.put('reviews', dict(sorted(reviews.items())[-60:]))
        return job

    def last_review(self):
        reviews = self.s.get('reviews') or {}
        for day in sorted(reviews, reverse=True):
            msgs = [m for m in self.s.messages(reviews[day]) if m['role'] == 'assistant' and m['text']]
            if msgs:
                return {'day': day, 'chat': reviews[day], 'text': msgs[0]['text'], 'at': msgs[0]['at']}
        return None

    # ------------------------------------------------------------ what the brain is told in every conversation
    def context(self):
        vs = self.ventures()
        if not vs:
            return ''
        names = {v['id']: v['name'] for v in vs}
        th = self.three()
        f = self.running()
        lines = ['HIS WORK (from page 7 TODAY): his ventures are ' + ', '.join(v['name'] + (' (%s)' % v['note'] if v.get('note') else '') for v in vs) + '.']
        if th:
            lines.append("Today's three: " + '; '.join('%s [%s]%s' % (x['text'], names.get(x['venture'], 'unfiled'), ', done' if x['state'] == 'done' else '') for x in th) + '.')
        if f:
            lines.append('He is in a focus session on %s right now, %d minutes left.' % (names.get(f['venture'], '?'), max(0, round((f['started'] + f['planned'] * 60 - self.clock()) / 60))))
        return '\n'.join(lines)

    # ------------------------------------------------------------ for the page
    def brief(self):
        """Small, for every page (the countdown in the footer and on the rail)."""
        f = self.running()
        out = {'focus': None, 'finished': None}
        if f:
            v = self.venture(f['venture']) or {'name': '?'}
            out['focus'] = {'id': f['id'], 'venture': f['venture'], 'name': v['name'], 'item': f['item'], 'planned': f['planned'],
                            'started': f['started'], 'left': round(f['started'] + f['planned'] * 60 - self.clock())}
        e = self.last_finished()
        if e:
            v = self.venture(e['venture']) or {'name': '?'}
            out['finished'] = {'id': e['id'], 'venture': e['venture'], 'name': v['name'], 'minutes': e['planned'], 'at': e['ended']}
        th = self.three()
        out['picked'] = len(th)
        out['picked_done'] = sum(1 for x in th if x['state'] == 'done')
        return out

    def auto_three(self):
        """Each morning, once: if nothing is chosen for today, the brain chooses the three by itself."""
        if not self.s.get('auto_three', True) or time.localtime(self.clock()).tm_hour < 7:
            return False
        if self.s.get('auto_day') == self.today() or self.three() or not self.plate():
            return False
        self.s.put('auto_day', self.today())
        return self.suggest()

    def state(self):
        return dict(self.brief(), mail=self.mail.state() if self.mail else None, act=self.act.state() if self.act else None, ventures=self.ventures(), three=self.three(), plate=self.plate(), done=self.done_on(self.today()),
                    week=self.week(), people=self.people(), suggesting=self.suggesting, said=self.said, review=self.last_review(), lengths=list(LENGTHS),
                    today=self.today(), three_max=THREE)


def _hm(minutes):
    m = int(round(minutes))
    return '%d h %02d min' % (m // 60, m % 60) if m >= 60 else '%d min' % m


def _age(s):
    d = int(s // 86400)
    return 'today' if d < 1 else 'yesterday' if d < 2 else '%d days ago' % d
