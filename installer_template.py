#!/usr/bin/env python3
"""VITHOBA ON THE MAC MINI · installer for build {BUILD}

    python3 install_vithoba_mini_{SLUG}.py            install (or update) Vithoba on this Mac mini
    python3 install_vithoba_mini_{SLUG}.py rollback   go back to the build installed before this one
    python3 install_vithoba_mini_{SLUG}.py remove     take Vithoba off (your conversations and memory are kept)

What it does: tests this build first (nothing is touched if a test fails), puts the program in ~/Vithoba/app
(your data stays in ~/Vithoba/data), builds Vithoba.app in your Applications folder, and starts both whenever you
log in. No password is asked for and nothing outside your own folders is changed.
"""
import base64
import gzip
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

BUILD = '{BUILD}'
PAYLOAD = '{PAYLOAD}'
HOME = Path.home() / 'Vithoba'
APP_DIR = HOME / 'app'
PREVIOUS = HOME / 'app.previous'
DECK = Path.home() / 'Applications' / 'Vithoba.app'
DECK_PREVIOUS = HOME / 'deck.previous' / 'Vithoba.app'      # the app before this one, for rollback
AGENTS = Path.home() / 'Library' / 'LaunchAgents'
DECK_LABEL = 'in.vithoba.deck'
SERVICE_LABEL = 'in.vithoba.mini'


def say(msg=''):
    print(msg, flush=True)


def step(n, msg):
    say('\n%d. %s' % (n, msg))


def unpack(dest):
    files = json.loads(gzip.decompress(base64.b64decode(PAYLOAD)).decode('utf-8'))
    for name, b64 in files.items():
        p = Path(dest) / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(base64.b64decode(b64))
    return sorted(files)


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def uid():
    return str(os.getuid())


def stop_agent(label):
    run(['launchctl', 'bootout', 'gui/%s/%s' % (uid(), label)])


def start_agent(plist):
    r = run(['launchctl', 'bootstrap', 'gui/' + uid(), str(plist)])
    return r.returncode == 0, r.stderr.strip()


def quit_deck():
    run(['osascript', '-e', 'tell application id "%s" to quit' % DECK_LABEL])
    time.sleep(1)


def numpy_ready():
    """BUFFER's engine needs numpy. Install it for this user if it is missing (no password; pip's own download)."""
    if run([sys.executable, '-c', 'import numpy']).returncode == 0:
        return True, 'numpy is here'
    r = run([sys.executable, '-m', 'pip', 'install', '--user', '--disable-pip-version-check', 'numpy'], timeout=900)
    if run([sys.executable, '-c', 'import numpy']).returncode == 0:
        return True, 'numpy installed for you'
    return False, (r.stderr or r.stdout).strip()[-400:]


def test(stage):
    env = dict(os.environ, VITHOBA_HOME=str(Path(stage) / '_testhome'), PYTHONDONTWRITEBYTECODE='1')
    r = subprocess.run([sys.executable, 'test_vithoba_mini.py'], cwd=str(stage), capture_output=True, text=True, env=env, timeout=300)
    tail = (r.stderr or r.stdout).strip().splitlines()
    return r.returncode == 0, tail[-12:]


def build_deck(stage):
    """Vithoba.app, built here from its source (so macOS knows it was made on this Mac)."""
    swiftc = shutil.which('swiftc')
    if not swiftc:
        return False, 'swiftc is missing: run   xcode-select --install   then this installer again'
    work = Path(stage) / '_deck' / 'Vithoba.app' / 'Contents'
    (work / 'MacOS').mkdir(parents=True, exist_ok=True)
    (work / 'Resources').mkdir(parents=True, exist_ok=True)
    r = run([swiftc, '-O', str(Path(stage) / 'deck' / 'main.swift'), '-o', str(work / 'MacOS' / 'Vithoba'),
             '-framework', 'Cocoa', '-framework', 'WebKit'], timeout=600)
    if r.returncode != 0:
        return False, 'the deck did not build:\n' + (r.stderr or r.stdout).strip()[-1500:]
    icon_ok = run(['iconutil', '-c', 'icns', str(Path(stage) / 'icon' / 'Vithoba.iconset'), '-o',
                   str(work / 'Resources' / 'Vithoba.icns')]).returncode == 0
    (work / 'Info.plist').write_text('''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleExecutable</key><string>Vithoba</string>
  <key>CFBundleIdentifier</key><string>%s</string>
  <key>CFBundleName</key><string>Vithoba</string>
  <key>CFBundleDisplayName</key><string>Vithoba</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>%s</string>
  <key>CFBundleVersion</key><string>%s</string>
  %s
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>NSHighResolutionCapable</key><true/>
  <key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
''' % (DECK_LABEL, BUILD, BUILD, '<key>CFBundleIconFile</key><string>Vithoba</string>' if icon_ok else ''))
    run(['codesign', '--force', '--sign', '-', str(work.parent)])         # a local signature, so it opens cleanly
    return True, work.parent


def deck_plist():
    return '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>%s</string>
  <key>ProgramArguments</key><array><string>/usr/bin/open</string><string>-a</string><string>%s</string></array>
  <key>RunAtLoad</key><true/>
</dict></plist>
''' % (DECK_LABEL, DECK)


def wait_for_vithoba(seconds=20):
    until = time.time() + seconds
    while time.time() < until:
        try:
            with urllib.request.urlopen('http://127.0.0.1:7700/api/state', timeout=2) as r:
                return json.loads(r.read().decode('utf-8'))
        except Exception:
            time.sleep(1)
    return None


def install():
    say('VITHOBA ON THE MAC MINI · INSTALLING %s' % BUILD)
    if platform.system() != 'Darwin':
        say('This is for the Mac mini (macOS). Nothing was changed.'); return 1
    stage = Path(tempfile.mkdtemp(prefix='vithoba-'))
    try:
        step(1, 'Unpacking and testing the new build (about a minute; the first time it also fetches numpy for BUFFER)...')
        has_np, why = numpy_ready()
        say('   ' + (why if has_np else 'numpy could not be installed, so BUFFER will say so and the rest works:\n     ' + why))
        names = unpack(stage)
        ok, tail = test(stage)
        if not ok:
            say('   A TEST FAILED. Nothing was installed; the Mac is as it was. Send me this:')
            for line in tail:
                say('     ' + line)
            return 1
        say('   all tests passed (%d files)' % len(names))

        step(2, 'Building the Vithoba app (the full-screen deck)...')
        built, info = build_deck(stage)
        if built:
            say('   built')
        else:
            say('   ' + str(info))
            say('   (the brain is still installed; the deck can be opened in Safari at http://127.0.0.1:7700 for now)')

        step(3, 'Putting it in place (your conversations and memory in ~/Vithoba/data are not touched)...')
        quit_deck()
        stop_agent(SERVICE_LABEL)
        if APP_DIR.exists():
            if PREVIOUS.exists():
                shutil.rmtree(PREVIOUS)
            APP_DIR.rename(PREVIOUS)
        APP_DIR.mkdir(parents=True)
        for name in ('vithoba_mini.py', 'river.py', 'work.py', 'mail.py', 'act.py', 'test_vithoba_mini.py', 'web', 'buffer', 'BUILD'):
            src = stage / name
            if src.is_dir():
                shutil.copytree(str(src), str(APP_DIR / name))
            elif src.exists():
                shutil.copy2(str(src), str(APP_DIR / name))
        (HOME / 'data').mkdir(parents=True, exist_ok=True)
        seed = stage / 'docket.seed.md'                     # the docket Claude wrote: read once, only if there is none yet
        if seed.exists() and not (HOME / 'data' / 'docket.seed.md').exists():
            shutil.copy2(str(seed), str(HOME / 'data' / 'docket.seed.md'))
        if built:
            DECK.parent.mkdir(parents=True, exist_ok=True)
            if DECK.exists():
                if DECK_PREVIOUS.exists():
                    shutil.rmtree(str(DECK_PREVIOUS))
                DECK_PREVIOUS.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(DECK), str(DECK_PREVIOUS))
            shutil.copytree(str(info), str(DECK), symlinks=True)
        say('   program: ~/Vithoba/app · data: ~/Vithoba/data' + (' · app: Applications (in your home folder)' if built else ''))

        step(4, 'Starting the brain, now and whenever you log in...')
        r = run([sys.executable, str(APP_DIR / 'vithoba_mini.py'), 'autostart', 'on'])
        say('   ' + (r.stdout.strip() or r.stderr.strip()))
        st = wait_for_vithoba()
        if st is None:
            say('   It did not answer yet. Look in ~/Vithoba/logs/service.err, or send me what   python3 ~/Vithoba/app/vithoba_mini.py check   says.')
        else:
            b = st['brain']
            say('   running: build %s, model %s (%s)' % (st['build'], b['model'], b['phase']))
            if not b['ollama']:
                say('   NOTE: Ollama is not running. Open the Ollama app; the brain wakes by itself once it is.')
            elif b['phase'] == 'missing':
                say('   NOTE: no model yet. In Terminal:   ollama pull qwen4:35b-a3b')

        if built:
            step(5, 'Opening the deck, and opening it whenever you log in...')
            AGENTS.mkdir(parents=True, exist_ok=True)
            plist = AGENTS / (DECK_LABEL + '.plist')
            stop_agent(DECK_LABEL)
            plist.write_text(deck_plist())
            start_agent(plist)
            run(['open', '-a', str(DECK)])
            say('   Vithoba is on the screen. MINIMISE, WINDOW and CLOSE are at the right of the tabs; open it again from Applications or Launchpad.')
        elif DECK.exists():
            run(['open', '-a', str(DECK)])
            say('   The new app could not be built, so your earlier Vithoba app is kept and opened again.')
        say('\nINSTALLED %s.' % BUILD)
        return 0
    finally:
        shutil.rmtree(str(stage), ignore_errors=True)


def rollback():
    if not PREVIOUS.exists():
        say('There is no earlier build to go back to.'); return 1
    quit_deck(); stop_agent(SERVICE_LABEL)
    if APP_DIR.exists():
        shutil.rmtree(str(APP_DIR))
    PREVIOUS.rename(APP_DIR)
    r = run([sys.executable, str(APP_DIR / 'vithoba_mini.py'), 'autostart', 'on'])
    say(r.stdout.strip() or r.stderr.strip())
    if DECK_PREVIOUS.exists():
        if DECK.exists():
            shutil.rmtree(str(DECK))
        shutil.move(str(DECK_PREVIOUS), str(DECK))
        say('Vithoba.app is back to the one before, too.')
    if DECK.exists():
        wait_for_vithoba(10)
        run(['open', '-a', str(DECK)])
    say('Back to the build before.')
    return 0


def remove():
    quit_deck()
    for label in (DECK_LABEL, SERVICE_LABEL):
        stop_agent(label)
        p = AGENTS / (label + '.plist')
        if p.exists():
            p.unlink()
    for p in (DECK, APP_DIR, PREVIOUS, DECK_PREVIOUS.parent):
        if p.exists():
            shutil.rmtree(str(p))
    say('Vithoba is off this Mac. Your conversations and memory are still in ~/Vithoba/data.')
    return 0


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'install'
    sys.exit({'install': install, 'rollback': rollback, 'remove': remove}.get(cmd, lambda: (say(__doc__), 2)[1])())
