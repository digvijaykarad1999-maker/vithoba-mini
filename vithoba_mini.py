#!/usr/bin/env python3
"""VITHOBA ON THE MAC MINI, build MM-7: the house brain and the deck in one.

One program, nothing to install beyond macOS's own Python and Ollama. It
  * keeps the brain: asks Ollama on this Mac (the model you choose), with THINK HARDER when you want it;
  * keeps the memory: every conversation (scrollable, kept), what you told it to remember, and your profile,
    in one file: ~/Vithoba/data/vithoba.db;
  * watches the house: which of your machines answer, every half minute;
  * reads the mail (mail.py): new mail from the Mac's Mail app and what is shared from the iPhone, sorted by the brain;
  * keeps the work (7 TODAY, work.py): today's three, everything captured and filed under a venture, focus sessions
    and where the hours went, and an evening review written by the brain;
  * draws BUFFER: the original river road (buffer/, needs numpy), with Pune's weather and air (Open-Meteo) and the
    headlines it always had (Indian politics, education policy, institutions);
  * serves the deck: the Vithoba page on http://127.0.0.1:7700, shown full screen on this Mac by Vithoba.app,
    and reachable from your own network and Tailscale (the Fold, the G9) - nothing else may open it.

    python3 vithoba_mini.py run                 run it in this Terminal (Control and C stops it)
    python3 vithoba_mini.py check               is everything in place? (changes nothing)
    python3 vithoba_mini.py autostart on|off    start it whenever you are logged in
    python3 vithoba_mini.py status              is it running, which model
    python3 vithoba_mini.py mail                can it read Mail? (reads the last day, changes nothing)

Settings live in the database and are changed from the deck itself (the model, your profile, the machines).
"""
from __future__ import annotations

import ipaddress
import json
import logging
import mimetypes
import os
import plistlib
import shutil
import tempfile
import html
import email.utils
import xml.etree.ElementTree as ET

import river as RIVER
import work as WORK
import mail as MAIL
import act as ACT
import slack as SLACK
import re
import sqlite3
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from logging.handlers import RotatingFileHandler
from pathlib import Path

BUILD = 'MM-11.1'
HOME = Path(os.environ.get('VITHOBA_HOME', Path.home() / 'Vithoba'))
WEB = Path(__file__).resolve().parent / 'web'
PORT = int(os.environ.get('VITHOBA_PORT', '7700'))
OLLAMA = os.environ.get('VITHOBA_OLLAMA', 'http://127.0.0.1:11434')
MODELS = ('qwen4:35b-a3b', 'qwen3.8:27b')         # the first one installed is used, until you choose another
HISTORY = 30                                      # messages of a conversation sent back to the model
NUM_CTX = 24576
LABEL = 'in.vithoba.mini'
APP_DIRS = [Path(d) for d in os.environ.get('VITHOBA_APP_DIRS', os.pathsep.join([
    '/Applications', '/Applications/Utilities', '/System/Applications', '/System/Applications/Utilities',
    str(Path.home() / 'Applications')])).split(os.pathsep) if d]
PLACE = {'name': 'Baner, Pune', 'lat': 18.56, 'lon': 73.79}
OFFLINE = os.environ.get('VITHOBA_OFFLINE') == '1'
GN = 'https://news.google.com/rss/search?q=%s&hl=en-IN&gl=IN&ceid=IN:en'
NEWS_FEEDS = [                                    # BUFFER's own feeds (v5.38): (topic, address); one that fails is skipped
    ('POLITICS', GN % 'India+politics+Parliament'),
    ('POLITICS', 'https://www.thehindu.com/news/national/feeder/default.rss'),
    ('EDUCATION', GN % 'education+policy+India+NEP'),
    ('EDUCATION', 'https://www.thehindu.com/education/feeder/default.rss'),
    ('INSTITUTIONS', GN % 'UGC+OR+AICTE+OR+CBSE+OR+NCERT'),
    ('INSTITUTIONS', GN % '%22MIT-WPU%22+OR+MAEER+OR+%22MIT+Pune%22'),
]
DEFAULT_PINS = ['Safari', 'Finder', 'Music', 'Photos', 'Notes', 'System Settings']

DEFAULT_MACHINES = [
    {'name': 'The Pi (library)', 'kind': 'pi', 'host': '192.168.1.2', 'port': 22},
    {'name': 'Jetson (BenQ deck)', 'kind': 'jetson', 'host': '', 'port': 22},
    {'name': 'MacBook (old brain)', 'kind': 'mac', 'host': '', 'port': 22},
    {'name': 'Workstation (Forge, films)', 'kind': 'pc', 'host': '', 'port': 8096},
    {'name': 'G9 gaming PC', 'kind': 'pc', 'host': '192.168.1.24', 'port': 3389},
    {'name': 'Fold', 'kind': 'phone', 'host': '', 'port': 0},
]

REMEMBER = re.compile(r'^\s*(?:please\s+)?remember(?:\s+that)?[\s,:]+(.{3,})$', re.I | re.S)
# MM-11.1: now that Vithoba holds his mail and Slack and can send mail, only this Mac and his own Tailscale devices may open it
# (no longer anyone on the home Wi-Fi).
ALLOWED = [ipaddress.ip_network(n) for n in ('127.0.0.0/8', '::1/128', '100.64.0.0/10', 'fd7a:115c:a1e0::/48')]
_HOST_OK = re.compile(r'^(localhost|127\.\d+\.\d+\.\d+|\[::1\]|\d+\.\d+\.\d+\.\d+|\[[0-9a-f:]+\]|[\w-]+(\.[\w-]+)*\.ts\.net|[\w-]+)(:\d+)?$', re.I)


def host_ok(host):
    """The address typed to reach Vithoba: this Mac, an IP, a Tailscale name or a bare machine name; never someone else's
    domain (a page elsewhere pointing its name at this Mac to read the mail)."""
    return bool(_HOST_OK.match((host or '').strip()))


def origin_ok(origin, host):
    """A POST from a page: only from Vithoba's own page, never from another site open in some browser."""
    if not origin:
        return True
    return urllib.parse.urlsplit(origin).netloc.lower() == (host or '').strip().lower()


def now():
    return time.time()


# ======================================================================== the memory
class Store:
    """Everything kept, in one SQLite file. Safe from several threads (one connection, one lock)."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path), check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock, self.db:
            self.db.executescript('''
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS chats (id INTEGER PRIMARY KEY, title TEXT, created REAL, updated REAL);
                CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY, chat INTEGER, role TEXT, text TEXT,
                    thinking TEXT DEFAULT '', at REAL, model TEXT DEFAULT '', seconds REAL DEFAULT 0, tokens INTEGER DEFAULT 0,
                    origin TEXT DEFAULT '');
                CREATE INDEX IF NOT EXISTS messages_chat ON messages(chat, id);
                CREATE TABLE IF NOT EXISTS memories (id INTEGER PRIMARY KEY, text TEXT, at REAL, source TEXT);
                CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
            ''')

    def _q(self, sql, args=(), one=False):
        with self.lock:
            cur = self.db.execute(sql, args)
            rows = cur.fetchall()
        rows = [dict(r) for r in rows]
        return (rows[0] if rows else None) if one else rows

    def _w(self, sql, args=()):
        with self.lock, self.db:
            return self.db.execute(sql, args).lastrowid

    # settings
    def get(self, key, default=None):
        r = self._q('SELECT value FROM settings WHERE key=?', (key,), one=True)
        return json.loads(r['value']) if r else default

    def put(self, key, value):
        self._w('INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',
                (key, json.dumps(value)))

    # conversations
    def new_chat(self, title):
        t = now()
        return self._w('INSERT INTO chats(title, created, updated) VALUES(?, ?, ?)', (title[:80], t, t))

    def chats(self, limit=200):
        return self._q('''SELECT c.id, c.title, c.created, c.updated, COUNT(m.id) AS n FROM chats c
                          LEFT JOIN messages m ON m.chat = c.id GROUP BY c.id ORDER BY c.updated DESC LIMIT ?''', (limit,))

    def chat(self, cid):
        return self._q('SELECT * FROM chats WHERE id=?', (cid,), one=True)

    def messages(self, cid, limit=None):
        rows = self._q('SELECT * FROM messages WHERE chat=? ORDER BY id', (cid,))
        return rows[-limit:] if limit else rows

    def add(self, cid, role, text, **kw):
        mid = self._w('INSERT INTO messages(chat, role, text, thinking, at, model, seconds, tokens, origin) VALUES(?,?,?,?,?,?,?,?,?)',
                      (cid, role, text, kw.get('thinking', ''), now(), kw.get('model', ''), kw.get('seconds', 0),
                       kw.get('tokens', 0), kw.get('origin', '')))
        self._w('UPDATE chats SET updated=? WHERE id=?', (now(), cid))
        return mid

    def rename(self, cid, title):
        self._w('UPDATE chats SET title=? WHERE id=?', (title[:80], cid))

    def drop_chat(self, cid):
        self._w('DELETE FROM messages WHERE chat=?', (cid,))
        self._w('DELETE FROM chats WHERE id=?', (cid,))

    def answered(self):
        return self._q("SELECT COUNT(*) AS n FROM messages WHERE role='assistant'", one=True)['n']

    def recent(self, n=6):
        return self._q('''SELECT q.text AS q, a.text AS a, a.at, a.seconds, a.tokens, a.origin, a.model FROM messages a
                          JOIN messages q ON q.id = (SELECT MAX(id) FROM messages WHERE chat=a.chat AND id<a.id AND role='user')
                          WHERE a.role='assistant' ORDER BY a.id DESC LIMIT ?''', (n,))

    # what it knows
    def memories(self):
        return self._q('SELECT * FROM memories ORDER BY id')

    def remember(self, text, source='you'):
        text = ' '.join(text.split())
        if not text:
            return None
        hit = self._q('SELECT id FROM memories WHERE lower(text)=lower(?)', (text,), one=True)
        return hit['id'] if hit else self._w('INSERT INTO memories(text, at, source) VALUES(?, ?, ?)', (text[:600], now(), source))

    def forget(self, mid):
        self._w('DELETE FROM memories WHERE id=?', (mid,))


# ======================================================================== Ollama
class Ollama:
    def __init__(self, base=OLLAMA):
        self.base = base.rstrip('/')

    def _get(self, path, timeout=3):
        with urllib.request.urlopen(self.base + path, timeout=timeout) as r:
            return json.loads(r.read().decode('utf-8'))

    def installed(self):
        """Names of the models on this Mac, or None when Ollama is not running."""
        try:
            return [m.get('name', '') for m in self._get('/api/tags').get('models', [])]
        except Exception:
            return None

    def loaded(self):
        try:
            return {m.get('name', ''): m.get('size_vram') or m.get('size') or 0 for m in self._get('/api/ps').get('models', [])}
        except Exception:
            return {}

    def stream(self, model, messages, think, emit, stop):
        """Ask, and hand every piece to emit(kind, text) as it comes ('think' or 'say'). Returns (tokens, seconds)."""
        body = {'model': model, 'messages': messages, 'stream': True, 'think': bool(think), 'keep_alive': -1,
                'options': {'num_ctx': NUM_CTX, 'temperature': 0.6 if think else 0.4}}
        data = json.dumps(body).encode('utf-8')
        req = urllib.request.Request(self.base + '/api/chat', data=data, method='POST', headers={'Content-Type': 'application/json'})
        try:
            r = urllib.request.urlopen(req, timeout=600)
        except urllib.error.HTTPError as e:
            said = (e.read(600) or b'').decode('utf-8', 'replace')
            if e.code == 400 and 'think' in said:                  # a model that cannot think aloud: ask plainly
                body['think'] = False
                req = urllib.request.Request(self.base + '/api/chat', data=json.dumps(body).encode('utf-8'), method='POST',
                                             headers={'Content-Type': 'application/json'})
                r = urllib.request.urlopen(req, timeout=600)
            else:
                raise RuntimeError(_said(said) or 'Ollama answered %d' % e.code)
        tokens, seconds = 0, 0.0
        with r:
            for line in r:
                if stop.is_set():
                    break
                line = line.strip()
                if not line:
                    continue
                part = json.loads(line.decode('utf-8'))
                if part.get('error'):
                    raise RuntimeError(part['error'])
                msg = part.get('message') or {}
                if msg.get('thinking'):
                    emit('think', msg['thinking'])
                if msg.get('content'):
                    emit('say', msg['content'])
                if part.get('done'):
                    tokens = part.get('eval_count') or 0
                    seconds = (part.get('eval_duration') or 0) / 1e9
        return tokens, seconds

    def once(self, model, messages, schema=None, timeout=300):
        """One short answer, not streamed and without thinking aloud; with a schema, parsed as JSON."""
        body = {'model': model, 'messages': messages, 'stream': False, 'think': False, 'keep_alive': -1,
                'options': {'num_ctx': NUM_CTX, 'temperature': 0.2}}
        if schema is not None:
            body['format'] = schema
        req = urllib.request.Request(self.base + '/api/chat', data=json.dumps(body).encode('utf-8'), method='POST',
                                     headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                out = json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            said = (e.read(600) or b'').decode('utf-8', 'replace')
            if e.code == 400 and 'think' in said:
                body.pop('think')
                req = urllib.request.Request(self.base + '/api/chat', data=json.dumps(body).encode('utf-8'), method='POST',
                                             headers={'Content-Type': 'application/json'})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    out = json.loads(r.read().decode('utf-8'))
            else:
                raise RuntimeError(_said(said) or 'Ollama answered %d' % e.code)
        text = ((out.get('message') or {}).get('content') or '').strip()
        if schema is None:
            return text
        text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text)
        return json.loads(text) if text else {}

    def warm(self, model):
        try:
            req = urllib.request.Request(self.base + '/api/generate', method='POST', headers={'Content-Type': 'application/json'},
                                         data=json.dumps({'model': model, 'keep_alive': -1}).encode('utf-8'))
            with urllib.request.urlopen(req, timeout=600) as r:
                r.read()
            return True
        except Exception:
            return False


def _said(text):
    try:
        return json.loads(text).get('error', '')
    except Exception:
        return text[:200]


# ======================================================================== the brain
class Job:
    def __init__(self, chat, question, think, origin, model):
        self.id = '%x' % int(now() * 1000)
        self.chat, self.q, self.think, self.origin, self.model = chat, question, think, origin, model
        self.started = now()
        self.first = None                  # when the first piece came
        self.say, self.thinking = '', ''
        self.pieces = 0
        self.done = False
        self.error = ''
        self.rate = 0.0
        self.stop = threading.Event()

    def view(self, frm=0, tfrm=0):
        return {'id': self.id, 'chat': self.chat, 'q': self.q, 'think': self.think, 'from': self.origin, 'model': self.model,
                'text': self.say[frm:], 'at': len(self.say), 'thinking': self.thinking[tfrm:], 'tat': len(self.thinking),
                'done': self.done, 'error': self.error, 'elapsed': round(now() - self.started, 1), 'pieces': self.pieces,
                'rate': round(self.rate, 1)}


class Brain:
    def __init__(self, store, ollama, threaded=True):
        self.s, self.o, self.threaded = store, ollama, threaded
        self.job = None
        self.lock = threading.Lock()
        self.installed = None
        self.loaded = {}
        self.warming = False
        self.last_look = 0.0
        self.hooks = []                    # more to tell it before every question (the work, from 7 TODAY)

    # which model
    def model(self):
        chosen = self.s.get('model')
        names = self.installed or []
        if chosen and (not names or chosen in names):
            return chosen
        for m in MODELS:
            if m in names:
                return m
        qwen = [n for n in names if n.startswith('qwen')]
        return chosen or (qwen[0] if qwen else (names[0] if names else MODELS[0]))

    def look(self, force=False):
        if force or now() - self.last_look > 4:
            self.last_look = now()
            self.installed = self.o.installed()
            self.loaded = self.o.loaded() if self.installed is not None else {}

    def phase(self):
        j = self.job
        if j is not None and not j.done:
            if j.first is None:
                return 'loading' if self.model() not in self.loaded else 'thinking'
            return 'thinking' if j.think and not j.say else 'answering'
        if self.installed is None:
            return 'down'
        if self.model() not in (self.installed or []):
            return 'missing'
        if self.warming:
            return 'loading'
        return 'idle' if self.model() in self.loaded else 'asleep'

    # what it is told before every question
    def system(self, work=True):
        profile = (self.s.get('profile') or '').strip()
        mems = self.s.memories()
        lines = ["You are Vithoba, the house brain of Digvijay Karad's home in Pune: a private assistant running entirely on "
                 "his Mac mini, with no internet access. Answer plainly and warmly, in clear prose; be direct, say so when you "
                 "do not know, and never invent facts about him. Use what you are told below."]
        if profile:
            lines.append('ABOUT HIM (his own words):\n' + profile[:6000])
        if mems:
            lines.append('WHAT HE ASKED YOU TO REMEMBER:\n' + '\n'.join('- ' + m['text'] for m in mems[-200:]))
        for hook in (self.hooks if work else []):
            try:
                more = hook()
            except Exception as e:
                logging.warning('telling the brain: %s', e)
                more = ''
            if more:
                lines.append(more)
        lines.append('It is now %s.' % time.strftime('%A %d %B %Y, %H:%M'))   # last: what comes before it stays the same, so the brain need not read it again
        return '\n\n'.join(lines)

    # asking
    def ask(self, text, chat=None, think=False, origin='deck', context=''):
        text = (text or '').strip()
        if not text:
            raise ValueError('nothing was asked')
        with self.lock:
            if self.job is not None and not self.job.done:
                raise RuntimeError('still answering the last question')
            if chat is None or self.s.chat(chat) is None:
                chat = self.s.new_chat(_title(text))
            self.s.add(chat, 'user', text, origin=origin)
            saved = None
            m = REMEMBER.match(text)
            if m:
                saved = self.s.remember(m.group(1).strip().rstrip('.'), 'you')
            self.look(force=True)
            job = Job(chat, text, bool(think), origin, self.model())
            job.saved = saved
            self.job = job
        history = [{'role': r['role'], 'content': r['text']} for r in self.s.messages(chat, HISTORY)]
        messages = [{'role': 'system', 'content': self.system() + (context or '')}] + history
        doer = getattr(self, 'doer', None)                        # MM-11: the one place to ask sees and does everything
        if doer is not None and doer.is_order(text):
            job.act = doer
        elif doer is not None and not context and messages[-1]['role'] == 'user':
            found = doer.lookup(text)
            if found:
                messages[-1] = {'role': 'user', 'content': text + '\n\n---\nWHAT VITHOBA FOUND IN HIS MAIL, SLACK AND PLATE FOR THIS '
                                '(use it if it helps; say where something comes from; you cannot send anything, but if he wants a mail '
                                'written, tell him to say "mail <name> ..." and you will draft it):\n' + found}
        if self.threaded:
            threading.Thread(target=self._answer, args=(job, messages), daemon=True).start()
        else:
            self._answer(job, messages)
        return job

    def _answer(self, job, messages):
        def emit(kind, piece):
            if job.first is None:
                job.first = now()
            if kind == 'think':
                job.thinking += piece
            else:
                job.say += piece
            job.pieces += 1
        if getattr(job, 'act', None) is not None:               # MM-11: something to do, not to answer: a draft or a task
            try:
                job.first = now()
                res = job.act.do_now(job.q)
                job.say = res.get('answer') or 'Done.'
                self.s.add(job.chat, 'assistant', job.say, model=job.model, seconds=round(now() - job.started, 1),
                           origin='act:draft:%d' % res['draft'] if res.get('draft') else 'act')
            except Exception as e:
                job.error = str(e)[:200]
                self.s.add(job.chat, 'assistant', '', model=job.model, origin='error: ' + job.error)
            finally:
                job.done = True
            return
        try:
            tokens, secs = self.o.stream(job.model, messages, job.think, emit, job.stop)
            job.rate = tokens / secs if secs else 0.0
            text = job.say.strip() or ('(stopped)' if job.stop.is_set() else '(no answer)')
            self.s.add(job.chat, 'assistant', text, thinking=job.thinking, model=job.model,
                       seconds=round(now() - job.started, 1), tokens=tokens, origin=job.origin)
        except Exception as e:
            job.error = _plain(e, job.model)
            self.s.add(job.chat, 'assistant', job.say.strip() or '', model=job.model, seconds=round(now() - job.started, 1),
                       origin='error: ' + job.error)
            logging.warning('answer failed: %s', e)
        finally:
            job.done = True
            self.look(force=True)

    def stop(self):
        j = self.job
        if j is not None and not j.done:
            j.stop.set()
        return True

    def warm(self):
        if self.warming:
            return
        self.warming = True

        def go():
            try:
                self.o.warm(self.model())
            finally:
                self.warming = False
                self.look(force=True)
        threading.Thread(target=go, daemon=True).start() if self.threaded else go()

    def state(self):
        self.look()
        j = self.job
        return {'phase': self.phase(), 'model': self.model(), 'installed': self.installed or [], 'ollama': self.installed is not None,
                'loaded': self.model() in self.loaded, 'loaded_gb': round(self.loaded.get(self.model(), 0) / 1e9, 1),
                'job': j.view() if j is not None and (not j.done or now() - (j.first or j.started) < 3) else None,
                'answered': self.s.answered(), 'recent': self.s.recent(5), 'memories': len(self.s.memories())}


def _title(text):
    t = ' '.join(text.split())
    return t if len(t) <= 60 else t[:57].rsplit(' ', 1)[0] + '…'


def _plain(e, model):
    s = str(e)
    if isinstance(e, urllib.error.URLError) or 'Connection refused' in s:
        return 'Ollama is not running on this Mac'
    if 'not found' in s and 'model' in s:
        return 'the model %s is not on this Mac yet' % model
    return s[:200]


# ======================================================================== this Mac and the house
def mac_stats():
    out = {'cores': os.cpu_count() or 0, 'name': socket.gethostname().split('.')[0]}
    try:
        out['load'] = os.getloadavg()[0]
    except OSError:
        pass
    try:
        total = int(subprocess.run(['sysctl', '-n', 'hw.memsize'], capture_output=True, text=True, timeout=2).stdout.strip())
        vm = subprocess.run(['vm_stat'], capture_output=True, text=True, timeout=2).stdout
        page = int(re.search(r'page size of (\d+)', vm).group(1))
        pages = {k.strip(): int(v.strip().rstrip('.')) for k, v in re.findall(r'^([^:]+):\s+(\d+)\.?$', vm, re.M)}
        used = (pages.get('Pages active', 0) + pages.get('Pages wired down', 0) + pages.get('Pages occupied by compressor', 0)) * page
        out['mem_total'], out['mem_used'] = total, used
    except Exception:
        pass
    out['ips'] = addresses()
    return out


def addresses():
    """This Mac's addresses: the home network and Tailscale."""
    found = []
    try:
        txt = subprocess.run(['ifconfig'], capture_output=True, text=True, timeout=2).stdout
        for ip in re.findall(r'inet (\d+\.\d+\.\d+\.\d+)', txt):
            if not ip.startswith('127.'):
                found.append(ip)
    except Exception:
        pass
    return found


class House:
    """Which machines answer. A machine answers if its port takes a connection (or, with no port, a ping)."""

    def __init__(self, store, threaded=True, every=30.0):
        self.s, self.every = store, every
        self.seen = {}                     # name -> {'ok', 'ms', 'at'}
        if store.get('machines') is None:
            store.put('machines', DEFAULT_MACHINES)
        if threaded:
            threading.Thread(target=self._loop, daemon=True).start()

    def machines(self):
        return self.s.get('machines') or []

    def set_machines(self, items):
        clean = []
        for m in items[:40]:
            name = str(m.get('name', '')).strip()[:40]
            if not name:
                continue
            try:
                port = max(0, min(65535, int(m.get('port') or 0)))
            except (TypeError, ValueError):
                port = 0
            clean.append({'name': name, 'kind': str(m.get('kind', 'pc'))[:12], 'host': str(m.get('host', '')).strip()[:120], 'port': port})
        self.s.put('machines', clean)
        self.check_all()
        return clean

    @staticmethod
    def check(host, port, timeout=1.5):
        if not host:
            return None
        t = time.monotonic()
        if port:
            try:
                with socket.create_connection((host, port), timeout=timeout):
                    return round((time.monotonic() - t) * 1000)
            except OSError:
                return False
        try:
            ok = subprocess.run(['ping', '-c', '1', '-t', '2', host], capture_output=True, timeout=3).returncode == 0
        except Exception:
            ok = False
        return round((time.monotonic() - t) * 1000) if ok else False

    def check_all(self):
        for m in self.machines():
            r = self.check(m['host'], m['port'])
            self.seen[m['name']] = {'ok': r is not None and r is not False, 'ms': r if isinstance(r, int) and r is not False else None,
                                    'unset': r is None, 'at': now()}

    def _loop(self):
        while True:
            try:
                self.check_all()
            except Exception as e:
                logging.warning('house check: %s', e)
            time.sleep(self.every)

    def state(self):
        return [dict(m, **self.seen.get(m['name'], {'ok': False, 'unset': not m['host'], 'ms': None, 'at': 0})) for m in self.machines()]


# ======================================================================== the web side
# ======================================================================== the Mac's own apps
class Apps:
    """The apps on this Mac (for the APPS page and the rail), their icons as small pictures, and the pinned ones.
    Opening an app is done by Vithoba.app itself, on this Mac's screen; this only lists and draws."""

    def __init__(self, store, home):
        self.store = store
        self.cache = Path(home) / 'cache' / 'icons'
        self.lock = threading.Lock()

    def all(self):
        seen, out = set(), []
        for d in APP_DIRS:
            try:
                items = sorted(d.iterdir())
            except OSError:
                continue
            for p in items:
                if p.suffix == '.app' and p.is_dir() and p.stem not in seen:
                    seen.add(p.stem)
                    out.append({'name': p.stem, 'path': str(p)})
        out.sort(key=lambda a: a['name'].lower())
        return out

    def pins(self):
        saved = self.store.get('pins')
        if saved:
            try:
                return [x for x in json.loads(saved) if isinstance(x, str)][:24]
            except ValueError:
                pass
        by_name = {a['name']: a['path'] for a in self.all()}
        return [by_name[n] for n in DEFAULT_PINS if n in by_name]

    def set_pins(self, paths):
        clean = [str(p) for p in paths if isinstance(p, str) and p.endswith('.app')][:24]
        self.store.put('pins', json.dumps(clean))
        return clean

    def icon(self, path):
        """The app's icon as a 32-pixel PNG (shown enlarged on the page, so it reads as pixel art), or None."""
        p = Path(str(path or ''))
        if p.suffix != '.app' or not p.is_absolute() or '..' in p.parts or not p.is_dir():
            return None
        self.cache.mkdir(parents=True, exist_ok=True)
        out = self.cache / (re.sub(r'[^A-Za-z0-9]+', '_', str(p)).strip('_')[-140:] + '.png')
        with self.lock:
            if out.exists():
                return out.read_bytes()
            icns = None
            try:
                with open(str(p / 'Contents' / 'Info.plist'), 'rb') as f:
                    info = plistlib.load(f)
                name = str(info.get('CFBundleIconFile') or 'AppIcon')
                for n in (name, name + '.icns', 'AppIcon.icns'):
                    c = p / 'Contents' / 'Resources' / n
                    if c.is_file() and c.suffix == '.icns':
                        icns = c
                        break
            except Exception:
                pass
            try:
                if icns and shutil.which('sips'):
                    subprocess.run(['sips', '-s', 'format', 'png', '-Z', '32', str(icns), '--out', str(out)],
                                   capture_output=True, timeout=20)
                if not out.exists() and shutil.which('qlmanage'):      # apps whose icon is only in an asset catalogue
                    tmp = tempfile.mkdtemp()
                    subprocess.run(['qlmanage', '-t', '-s', '32', '-o', tmp, str(p)], capture_output=True, timeout=20)
                    made = Path(tmp) / (p.name + '.png')
                    if made.exists():
                        shutil.move(str(made), str(out))
                    shutil.rmtree(tmp, ignore_errors=True)
            except Exception:
                logging.exception('icon for %s', p)
            return out.read_bytes() if out.exists() else None


# ======================================================================== outside, for BUFFER
WMO = {0: 'CLEAR', 1: 'MOSTLY CLEAR', 2: 'PARTLY CLOUDY', 3: 'OVERCAST', 45: 'MIST', 48: 'FREEZING MIST',
       51: 'LIGHT DRIZZLE', 53: 'DRIZZLE', 55: 'HEAVY DRIZZLE', 56: 'FREEZING DRIZZLE', 57: 'FREEZING DRIZZLE',
       61: 'LIGHT RAIN', 63: 'RAIN', 65: 'HEAVY RAIN', 66: 'FREEZING RAIN', 67: 'FREEZING RAIN',
       71: 'LIGHT SNOW', 73: 'SNOW', 75: 'HEAVY SNOW', 77: 'SNOW GRAINS', 80: 'SHOWERS', 81: 'HEAVY SHOWERS',
       82: 'VIOLENT SHOWERS', 85: 'SNOW SHOWERS', 86: 'SNOW SHOWERS', 95: 'THUNDERSTORM', 96: 'THUNDER AND HAIL', 99: 'THUNDER AND HAIL'}
AQI_BANDS = ((50, 'GOOD'), (100, 'MODERATE'), (150, 'UNHEALTHY FOR SOME'), (200, 'UNHEALTHY'), (300, 'VERY UNHEALTHY'), (10 ** 6, 'HAZARDOUS'))
COMPASS = ('N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW')


def _num(v):
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def parse_weather(j):
    """Open-Meteo forecast JSON -> what BUFFER shows."""
    c, d = j.get('current') or {}, j.get('daily') or {}
    first = lambda k: _num((d.get(k) or [None])[0])
    code = int(_num(c.get('weather_code')) or 0)
    wd = _num(c.get('wind_direction_10m'))
    return {'temp': _num(c.get('temperature_2m')), 'feels': _num(c.get('apparent_temperature')),
            'humidity': _num(c.get('relative_humidity_2m')), 'cloud': _num(c.get('cloud_cover')),
            'rain': _num(c.get('precipitation')), 'wind': _num(c.get('wind_speed_10m')),
            'wind_from': COMPASS[int((wd + 22.5) % 360 // 45)] if wd is not None else '',
            'code': code, 'words': WMO.get(code, 'WEATHER %d' % code),
            'high': first('temperature_2m_max'), 'low': first('temperature_2m_min'),
            'rain_chance': first('precipitation_probability_max'), 'uv': first('uv_index_max')}


def parse_air(j):
    c = j.get('current') or {}
    aqi = _num(c.get('us_aqi'))
    return {'aqi': aqi, 'pm25': _num(c.get('pm2_5')), 'pm10': _num(c.get('pm10')),
            'words': next(w for lim, w in AQI_BANDS if aqi is None or aqi <= lim) if aqi is not None else ''}


def _clean(text):
    text = re.sub(r'<[^>]+>', ' ', html.unescape(text or ''))
    return re.sub(r'\s+', ' ', html.unescape(text)).strip()


def parse_feed(data, label):
    """RSS 2.0 or Atom bytes -> [{title, link, source, ts}]. Only http(s) links are kept."""
    out = []
    if b'<!ENTITY' in data[:4000]:
        return []                                  # no entity declarations, ever
    root = ET.fromstring(data)
    strip = lambda t: t.split('}', 1)[-1]
    ch = root.find('channel')
    feed_name = re.sub(r'\s*[-|:]\s*(Google News|RSS|Feed).*$', '', _clean(ch.findtext('title') or '')) if ch is not None else ''
    for it in root.iter():
        if strip(it.tag) not in ('item', 'entry'):
            continue
        f = {strip(ch.tag): ch for ch in it}
        title = _clean(f['title'].text if 'title' in f else '')
        link = ''
        if 'link' in f:
            link = (f['link'].text or f['link'].get('href') or '').strip()
        ts = None
        for k in ('pubDate', 'published', 'updated', 'date'):
            if k in f and f[k].text:
                try:
                    ts = email.utils.parsedate_to_datetime(f[k].text.strip()).timestamp()
                except (TypeError, ValueError):
                    try:
                        from datetime import datetime
                        ts = datetime.fromisoformat(f[k].text.strip().replace('Z', '+00:00')).timestamp()
                    except ValueError:
                        ts = None
                if ts:
                    break
        source = _clean(f['source'].text) if 'source' in f and f['source'].text else ''
        if source and title.endswith(' - ' + source):
            title = title[:-len(' - ' + source)].rstrip()
        if ts and ts > now() + 3600:
            ts = now()
        if title and re.match(r'^https?://', link):
            out.append({'title': title[:220], 'link': link[:600], 'topic': label, 'source': (source or feed_name or label)[:60], 'ts': ts})
    return out


def merge_headlines(lists, per_topic=8, limit=24):
    """BUFFER's way: newest first within each topic, no repeats, the topics taken in turn."""
    seen, by_topic = set(), {}
    for items in lists:
        for h in items:
            key = re.sub(r'\W+', '', h['title'].lower())[:80]
            if key in seen:
                continue
            seen.add(key)
            by_topic.setdefault(h['topic'], []).append(h)
    for k in by_topic:
        by_topic[k] = sorted(by_topic[k], key=lambda h: -(h['ts'] or 0))[:per_topic]
    order = [k for k in ('POLITICS', 'EDUCATION', 'INSTITUTIONS') if k in by_topic] + sorted(k for k in by_topic if k not in ('POLITICS', 'EDUCATION', 'INSTITUTIONS'))
    out = []
    for i in range(per_topic):
        for k in order:
            if i < len(by_topic[k]):
                out.append(by_topic[k][i])
    return out[:limit]


class Outside:
    """Weather every 15 minutes, air every 30, news every 20, fetched in the background and kept in a file so that
    BUFFER has something to show straight after a restart. Nothing is fetched in tests or with VITHOBA_OFFLINE=1."""
    EVERY = {'weather': 900, 'air': 1800, 'news': 1800}

    def __init__(self, home, threaded=True, fetch=None):
        self.file = Path(home) / 'cache' / 'outside.json'
        self.lock = threading.Lock()
        self.fetch = fetch or self._fetch
        try:
            self.data = json.loads(self.file.read_text())
        except Exception:
            self.data = {}
        self.data.setdefault('errors', {})
        if threaded and not OFFLINE:
            threading.Thread(target=self._loop, daemon=True).start()

    def _fetch(self, url):
        req = urllib.request.Request(url, headers={'User-Agent': 'Vithoba/%s (home dashboard)' % BUILD})
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.read(3_000_000)

    def refresh(self, what):
        try:
            if what == 'weather':
                q = urllib.parse.urlencode({'latitude': PLACE['lat'], 'longitude': PLACE['lon'], 'timezone': 'auto', 'forecast_days': 1,
                    'current': 'temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,cloud_cover,wind_speed_10m,wind_direction_10m',
                    'daily': 'temperature_2m_max,temperature_2m_min,precipitation_probability_max,uv_index_max'})
                val = parse_weather(json.loads(self.fetch('https://api.open-meteo.com/v1/forecast?' + q)))
            elif what == 'air':
                q = urllib.parse.urlencode({'latitude': PLACE['lat'], 'longitude': PLACE['lon'], 'timezone': 'auto', 'current': 'us_aqi,pm2_5,pm10'})
                val = parse_air(json.loads(self.fetch('https://air-quality-api.open-meteo.com/v1/air-quality?' + q)))
            else:
                lists, bad = [], []
                for label, url in NEWS_FEEDS:
                    try:
                        got = parse_feed(self.fetch(url), label)
                        if got:
                            lists.append(got)
                    except Exception as e:
                        bad.append('%s: %s' % (label, str(e)[:80]))
                if not lists:
                    raise RuntimeError('; '.join(bad) or 'no headlines')
                val = merge_headlines(lists)
                with self.lock:
                    self.data['news_note'] = '%d HEADLINES · %d OF %d FEEDS' % (len(val), len(lists), len(NEWS_FEEDS))
            with self.lock:
                self.data[what] = val
                self.data[what + '_at'] = now()
                self.data['errors'].pop(what, None)
        except Exception as e:
            logging.warning('outside %s: %s', what, e)
            with self.lock:
                self.data['errors'][what] = str(e)[:160]
                self.data[what + '_tried'] = now()
        self._save()

    def _save(self):
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.file.with_suffix('.tmp')
            with self.lock:
                tmp.write_text(json.dumps(self.data))
            tmp.replace(self.file)
        except OSError:
            pass

    def _loop(self):
        while True:
            for what, every in self.EVERY.items():
                last = max(self.data.get(what + '_at') or 0, (self.data.get(what + '_tried') or 0) - every + 120)
                if now() - last >= every:
                    self.refresh(what)
            time.sleep(30)

    def state(self):
        with self.lock:
            d = json.loads(json.dumps(self.data))
        d['place'] = PLACE['name']
        d['offline'] = OFFLINE
        return d


def allowed(ip):
    try:
        a = ipaddress.ip_address(ip.split('%')[0])
        if a.version == 6 and a.ipv4_mapped:
            a = a.ipv4_mapped
        return any(a in n for n in ALLOWED if n.version == a.version)
    except ValueError:
        return False


class App:
    def __init__(self, home=HOME, ollama=None, threaded=True):
        self.home = Path(home)
        self.threaded = threaded
        self.store = Store(self.home / 'data' / 'vithoba.db')
        self.brain = Brain(self.store, ollama or Ollama(), threaded=threaded)
        self.house = House(self.store, threaded=threaded)
        self.apps = Apps(self.store, self.home)
        self.outside = Outside(self.home, threaded=threaded)
        self.river = RIVER.River()
        self.work = WORK.Work(self.store, self.brain, threaded=threaded)
        self.mail = MAIL.Mail(self.store, self.work, self.brain, self.home, threaded=threaded)
        self.act = ACT.Act(self.store, self.work, self.mail, self.brain, self.home, threaded=threaded)
        self.slack = SLACK.Slack(self.store, threaded=threaded)            # MM-11: Slack, read only
        self.act.slack = self.slack
        self.brain.doer = self.act
        self.started = now()

    def state(self):
        return {'build': BUILD, 'time': now(), 'brain': self.brain.state(), 'mac': mac_stats(), 'house': self.house.state(),
                'up': round(now() - self.started), 'work': self.work.brief()}

    # every call the page makes: (method, path) -> function(query, body) -> (status, object)
    def route(self, method, path, query, body):
        b = self.brain
        s = self.store
        if method == 'GET':
            if path == '/api/state':
                return 200, self.state()
            if path == '/api/chats':
                return 200, {'chats': s.chats()}
            if path == '/api/chat':
                cid = _int(query.get('id'))
                c = s.chat(cid)
                return (200, {'chat': c, 'messages': s.messages(cid)}) if c else (404, {'error': 'no such conversation'})
            if path == '/api/job':
                j = b.job
                if j is None or j.id != query.get('id'):
                    return 404, {'error': 'no such answer'}
                return 200, j.view(_int(query.get('from')) or 0, _int(query.get('tfrom')) or 0)
            if path == '/api/memory':
                return 200, {'memories': s.memories(), 'profile': s.get('profile', '')}
            if path == '/api/outside':
                return 200, self.outside.state()
            if path == '/api/river/meta':
                if not self.river.ok():
                    return 503, {'error': 'BUFFER needs numpy', 'why': RIVER.PROBLEM}
                try:
                    return 200, self.river.meta(query.get('w'), query.get('h'))
                except (TypeError, ValueError) as e:
                    return 400, {'error': str(e)}
            if path == '/api/apps':
                return 200, {'apps': self.apps.all(), 'pins': self.apps.pins()}
            if path == '/api/work':
                return 200, self.work.state()
            if path == '/api/models':
                b.look(force=True)
                return 200, {'installed': b.installed or [], 'model': b.model(), 'suggested': list(MODELS)}
        if method == 'POST':
            if path == '/api/ask':
                try:
                    j = b.ask(body.get('text', ''), _int(body.get('chat')), bool(body.get('think')), str(body.get('from') or 'deck')[:24])
                except ValueError as e:
                    return 400, {'error': str(e)}
                except RuntimeError as e:
                    return 409, {'error': str(e)}
                return 200, {'job': j.id, 'chat': j.chat, 'model': j.model, 'saved': getattr(j, 'saved', None)}
            if path == '/api/stop':
                return 200, {'ok': b.stop()}
            if path == '/api/warm':
                b.warm()
                return 200, {'ok': True}
            if path == '/api/model':
                name = str(body.get('model', '')).strip()
                b.look(force=True)
                if name not in (b.installed or []):
                    return 400, {'error': '%s is not on this Mac' % name}
                s.put('model', name)
                b.warm()
                return 200, {'model': name}
            if path == '/api/remember':
                mid = s.remember(str(body.get('text', '')), 'you')
                return (200, {'id': mid}) if mid else (400, {'error': 'nothing to remember'})
            if path == '/api/forget':
                s.forget(_int(body.get('id')))
                return 200, {'ok': True}
            if path == '/api/profile':
                s.put('profile', str(body.get('profile', ''))[:20000])
                return 200, {'ok': True}
            if path == '/api/chat/rename':
                s.rename(_int(body.get('id')), str(body.get('title', '')).strip() or 'Untitled')
                return 200, {'ok': True}
            if path == '/api/chat/delete':
                s.drop_chat(_int(body.get('id')))
                return 200, {'ok': True}
            if path == '/api/pins':
                return 200, {'pins': self.apps.set_pins(body.get('pins') or [])}
            if path == '/api/machines':
                return 200, {'machines': self.house.set_machines(body.get('machines') or [])}
            if path.startswith('/api/work/'):
                return self.work_route(path[10:], body)
        return 404, {'error': 'no such thing'}


    def work_route(self, what, body):
        """7 TODAY: capture, file, pick, focus, the ventures, the review. Every answer is the whole work state."""
        w = self.work
        try:
            if what == 'capture':
                it = w.capture(body.get('text', ''), body.get('venture') or None, str(body.get('from') or 'deck'), bool(body.get('today')))
                return 200, dict(w.state(), captured=it)
            if what == 'item':
                kw = {k: body[k] for k in ('venture', 'state', 'text') if k in body}
                w.change(_int(body.get('id')), **kw)
            elif what == 'pick':
                w.pick(_int(body.get('id')), bool(body.get('on', True)))
            elif what == 'suggest':
                w.suggest()
            elif what == 'focus':
                w.start(str(body.get('venture', '')), body.get('minutes'), _int(body.get('item')) or 0)
            elif what == 'stop':
                w.stop()
            elif what == 'ventures':
                w.set_ventures(body.get('ventures') or [])
                if 'people' in body:
                    w.set_people(body.get('people'))
                if 'muted' in body:
                    self.mail.set_muted(body.get('muted'))
                if 'circle' in body:
                    self.mail.set_circle(body.get('circle'))
            elif what == 'share':                                  # from the iPhone's Share menu, or anything else
                m = self.mail.share(body.get('text', ''), str(body.get('from') or 'iphone'))
                return 200, {'ok': True, 'shared': m['id'], 'said': 'Vithoba has it; the brain is sorting it.'}
            elif what == 'look':
                threading.Thread(target=self.mail.look, daemon=True).start() if self.brain.threaded else self.mail.look()
            elif what == 'mute':
                self.mail.mute(_int(body.get('id')))
            elif what == 'openmail':
                self.mail.open_in_mail(_int(body.get('id')))
            elif what == 'mailon':
                self.store.put('mail_on', bool(body.get('on')))
            elif what == 'autothree':
                self.store.put('auto_three', bool(body.get('on')))
            elif what == 'advise':                                 # MM-10: what Vithoba suggests
                self.act.advise()
            elif what == 'take':
                self.act.take(_int(body.get('n')), 'do' if body.get('how') == 'do' else 'plate')
            elif what == 'order':                                  # MM-10: he tells Vithoba to do something
                self.act.order(body.get('text', ''))
            elif what == 'stopwait':                               # MM-10.4: he stops waiting for it
                self.act.stop_waiting()
            elif what == 'slackkey':                               # MM-11: his read-only Slack key
                self.slack.set_token(body.get('key', ''))
            elif what == 'slacklook':
                (threading.Thread(target=self.slack.look, daemon=True).start() if self.threaded else self.slack.look())
            elif what == 'draft':
                kw = {k: body[k] for k in ('to_addr', 'cc', 'subject', 'body', 'sender') if k in body}
                self.act.edit(_int(body.get('id')), **kw)
            elif what == 'send':                                   # only from SEND NOW on his screen
                try:
                    self.act.send(_int(body.get('id')), really=body.get('really') is True, window=bool(body.get('window')))
                except PermissionError as e:
                    return 403, {'error': str(e)}
                except MAIL.NotAllowed:
                    return 409, {'error': 'macOS has not let Vithoba use Mail for this yet: allow it when asked, then try again'}
            elif what == 'discard':
                self.act.discard(_int(body.get('id')))
            elif what == 'docket':
                self.act.set_docket(body.get('text', ''))
            elif what == 'accounts':
                self.act.accounts(fresh=True)
            elif what == 'review':
                j = w.review()
                return 200, dict(w.state(), job=j.id, chat=j.chat)
            else:
                return 404, {'error': 'no such thing'}
        except KeyError as e:
            return 404, {'error': str(e).strip("'")}
        except ValueError as e:
            return 400, {'error': str(e)}
        except RuntimeError as e:
            return 409, {'error': str(e)}
        return 200, w.state()


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def handler_for(app, web=WEB):
    class H(BaseHTTPRequestHandler):
        server_version = 'Vithoba/' + BUILD

        def log_message(self, *a):
            pass

        def _send(self, code, obj=None, raw=None, ctype='application/json; charset=utf-8', keep=False):
            data = raw if raw is not None else json.dumps(obj).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'max-age=86400' if keep else 'no-store')   # icons may be kept; nothing else
            self.end_headers()
            self.wfile.write(data)

        def _guard(self, post=False):
            if not allowed(self.client_address[0]):
                self._send(403, {'error': 'only this Mac and your Tailscale devices may open Vithoba'})
                return False
            if not host_ok(self.headers.get('Host')):
                self._send(403, {'error': 'not by that name'})
                return False
            if post and (not origin_ok(self.headers.get('Origin'), self.headers.get('Host'))
                         or not (self.headers.get('Content-Type') or '').lower().startswith('application/json')):
                self._send(403, {'error': 'only from the Vithoba page'})
                return False
            return True

        def do_GET(self):
            if not self._guard():
                return
            u = urllib.parse.urlsplit(self.path)
            if u.path == '/api/icon':
                q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
                png = app.apps.icon(q.get('path'))
                return self._send(200, raw=png, ctype='image/png', keep=True) if png else self._send(404, {'error': 'no icon'})
            if u.path in ('/api/river/sky', '/api/river/strip'):
                q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
                if not app.river.ok():
                    return self._send(503, {'error': 'BUFFER needs numpy'})
                try:
                    if u.path == '/api/river/sky':
                        return self._send(200, raw=app.river.picture(q.get('w'), q.get('h')).sky(), ctype='image/png')
                    png = app.river.strip(q.get('w'), q.get('h'), q.get('layer', ''), q.get('kind', ''))
                except (TypeError, ValueError) as e:
                    return self._send(400, {'error': str(e)})
                except Exception as e:
                    logging.exception('the river')
                    return self._send(500, {'error': str(e)})
                return self._send(200, raw=png, ctype='image/png', keep=True) if png else self._send(404, {'error': 'no such strip'})
            if u.path.startswith('/api/'):
                q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
                try:
                    code, obj = app.route('GET', u.path, q, {})
                except Exception as e:
                    logging.exception('GET %s', u.path)
                    code, obj = 500, {'error': str(e)}
                return self._send(code, obj)
            name = 'index.html' if u.path in ('/', '') else u.path.lstrip('/')
            p = (web / name).resolve()
            if web.resolve() not in p.parents or not p.is_file():
                return self._send(404, {'error': 'not here'})
            ctype = mimetypes.guess_type(str(p))[0] or 'application/octet-stream'
            if p.suffix == '.ttf':
                ctype = 'font/ttf'
            self._send(200, raw=p.read_bytes(), ctype=ctype)

        def do_POST(self):
            if not self._guard(post=True):
                return
            u = urllib.parse.urlsplit(self.path)
            n = int(self.headers.get('Content-Length') or 0)
            try:
                body = json.loads(self.rfile.read(n).decode('utf-8')) if n else {}
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                return self._send(400, {'error': 'not JSON'})
            try:
                code, obj = app.route('POST', u.path, {}, body)
            except Exception as e:
                logging.exception('POST %s', u.path)
                code, obj = 500, {'error': str(e)}
            self._send(code, obj)
    return H


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


# ======================================================================== the commands
def setup_logging():
    (HOME / 'logs').mkdir(parents=True, exist_ok=True)
    h = RotatingFileHandler(str(HOME / 'logs' / 'vithoba.log'), maxBytes=2_000_000, backupCount=3)
    h.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    logging.basicConfig(level=logging.INFO, handlers=[h, logging.StreamHandler(sys.stdout)])


def cmd_run():
    setup_logging()
    app = App()
    srv = Server(('0.0.0.0', PORT), handler_for(app))
    logging.info('Vithoba %s on port %d; model %s', BUILD, PORT, app.brain.model())
    app.brain.look(force=True)
    if app.brain.phase() == 'asleep':
        app.brain.warm()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


def say(msg=''):
    print(msg, flush=True)


def cmd_check():
    ok = True
    say('VITHOBA %s · CHECK' % BUILD)
    say('  python      %s' % sys.version.split()[0])
    o = Ollama()
    names = o.installed()
    if names is None:
        say('  ollama      NOT RUNNING: open the Ollama app (Applications), then check again'); ok = False
    else:
        say('  ollama      running, %d model(s): %s' % (len(names), ', '.join(names) or 'none yet'))
        if not any(m in names for m in MODELS):
            say('  model       none of %s yet: ollama pull %s' % (', '.join(MODELS), MODELS[0])); ok = False
    say('  web         %s' % ('in place' if (WEB / 'index.html').is_file() else 'MISSING')); ok = ok and (WEB / 'index.html').is_file()
    say('  data        %s' % (HOME / 'data'))
    say('  addresses   %s' % (', '.join(addresses()) or 'none'))
    try:
        with urllib.request.urlopen('http://127.0.0.1:%d/api/state' % PORT, timeout=2) as r:
            st = json.loads(r.read().decode('utf-8'))
        say('  running     yes, build %s, model %s (%s)' % (st['build'], st['brain']['model'], st['brain']['phase']))
    except Exception:
        say('  running     no')
    say('ALL IN PLACE' if ok else 'SOMETHING IS MISSING (above)')
    return 0 if ok else 1


def plist_text():
    py = sys.executable or '/usr/bin/python3'
    return '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>%s</string>
  <key>ProgramArguments</key><array><string>%s</string><string>%s</string><string>run</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>WorkingDirectory</key><string>%s</string>
  <key>StandardOutPath</key><string>%s</string>
  <key>StandardErrorPath</key><string>%s</string>
</dict></plist>
''' % (LABEL, py, Path(__file__).resolve(), HOME, HOME / 'logs' / 'service.out', HOME / 'logs' / 'service.err')


def cmd_autostart(state):
    agents = Path.home() / 'Library' / 'LaunchAgents'
    plist = agents / (LABEL + '.plist')
    uid = str(os.getuid())
    subprocess.run(['launchctl', 'bootout', 'gui/' + uid, str(plist)], capture_output=True)
    if state == 'off':
        if plist.exists():
            plist.unlink()
        say('Vithoba no longer starts by itself.')
        return 0
    agents.mkdir(parents=True, exist_ok=True)
    (HOME / 'logs').mkdir(parents=True, exist_ok=True)
    plist.write_text(plist_text())
    r = subprocess.run(['launchctl', 'bootstrap', 'gui/' + uid, str(plist)], capture_output=True, text=True)
    if r.returncode != 0:
        say('Could not start it: ' + (r.stderr.strip() or 'launchctl said no'))
        return 1
    say('Vithoba starts whenever you are logged in, and is starting now.')
    return 0


def cmd_status():
    try:
        with urllib.request.urlopen('http://127.0.0.1:%d/api/state' % PORT, timeout=2) as r:
            st = json.loads(r.read().decode('utf-8'))
        b = st['brain']
        say('Vithoba %s is running. Model %s: %s. %d answers, %d things remembered.' % (st['build'], b['model'], b['phase'], b['answered'], b['memories']))
        return 0
    except Exception:
        say('Vithoba is not running.')
        return 1


def cmd_mail():
    """Ask Mail for the last day's inbox, right here in Terminal, and say what came back (changes nothing)."""
    say('VITHOBA %s · MAIL CHECK (reads the last day of your inboxes; changes nothing)' % BUILD)
    t = time.time()
    try:
        found = MAIL.read_mail_app(t - 86400, HOME, bodies=False)
    except MAIL.NotAllowed as e:
        say('  NOT ALLOWED: macOS has not let this Terminal control Mail. Click OK/Allow if asked, then try again.')
        say('  (' + str(e)[:200] + ')'); return 1
    except MAIL.NotRunning:
        say('  MAIL IS CLOSED: open the Mail app, then try again.'); return 1
    except Exception as e:
        say('  TROUBLE: ' + str(e)[:400]); return 1
    say('  Mail answered in %.0f seconds with %d message(s) from the last day:' % (time.time() - t, len(found)))
    accounts = {}
    for m in found:
        accounts[m['account'] or '?'] = accounts.get(m['account'] or '?', 0) + 1
    for a, n in sorted(accounts.items()):
        say('    %-30s %d' % (a[:30], n))
    for m in sorted(found, key=lambda m: -m['at'])[:5]:
        say('  - %s · %s' % (MAIL._sender_name(m['sender'])[:30], m['subject'][:60]))
    return 0


def cmd_history(days):
    """Read the last months of every inbox into Vithoba's archive, for the docket (nothing goes on the plate)."""
    say('VITHOBA %s · MAIL HISTORY (reads the last %d days of your inboxes into the archive; takes a while)' % (BUILD, days))
    t = time.time()
    try:
        app = App(HOME, threaded=False)
        n = app.act.history(days, say=say)
    except MAIL.NotAllowed as e:
        say('  NOT ALLOWED: macOS has not let this Terminal control Mail. Click OK/Allow if asked, then try again.')
        say('  (' + str(e)[:200] + ')'); return 1
    except MAIL.NotRunning:
        say('  MAIL IS CLOSED: open the Mail app, then try again.'); return 1
    except Exception as e:
        say('  TROUBLE: ' + str(e)[:400]); return 1
    say('  Done in %.0f minutes: %d new message(s) kept on this Mac.' % ((time.time() - t) / 60, n))
    return 0


def main(argv):
    cmd = argv[1] if len(argv) > 1 else 'run'
    if cmd == 'history':
        return cmd_history(int(argv[2]) if len(argv) > 2 and argv[2].isdigit() else 90)
    if cmd == 'run':
        return cmd_run()
    if cmd == 'check':
        return cmd_check()
    if cmd == 'status':
        return cmd_status()
    if cmd == 'mail':
        return cmd_mail()
    if cmd == 'autostart' and len(argv) > 2 and argv[2] in ('on', 'off'):
        return cmd_autostart(argv[2])
    say(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
