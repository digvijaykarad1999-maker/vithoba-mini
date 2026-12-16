import base64, gzip, json, sys
from pathlib import Path
BUILD = 'MM-8.3'; SLUG = 'mm8_3'   # change both for each new build
root = Path(__file__).parent
files = {}
for rel in ['vithoba_mini.py', 'river.py', 'work.py', 'mail.py', 'test_vithoba_mini.py', 'deck/main.swift'] + \
           [str(p.relative_to(root)) for p in sorted((root / 'buffer').glob('*.py'))] + \
           [str(p.relative_to(root)) for p in sorted((root / 'web').rglob('*')) if p.is_file()] + \
           [str(p.relative_to(root)) for p in sorted((root / 'icon' / 'Vithoba.iconset').glob('*.png'))]:
    files[rel] = base64.b64encode((root / rel).read_bytes()).decode()
files['BUILD'] = base64.b64encode(BUILD.encode()).decode()
payload = base64.b64encode(gzip.compress(json.dumps(files).encode(), 9)).decode()
t = (root / 'installer_template.py').read_text()
out = root / 'out' / ('install_vithoba_mini_%s.py' % SLUG)
out.parent.mkdir(exist_ok=True)
out.write_text(t.replace('{BUILD}', BUILD).replace('{SLUG}', SLUG).replace('{PAYLOAD}', payload))
print(out, out.stat().st_size // 1024, 'KB', len(files), 'files')
