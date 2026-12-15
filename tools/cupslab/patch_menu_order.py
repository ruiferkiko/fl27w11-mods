"""Claude for Bern, 5 Dec 2026. Select Team: the game's "AFC Champions League" row (region 25) and
"Outros Clubes (Asia)" (slot 70, region 24) go to the very bottom of the list, below the national teams.
- confgroups line: slot 70 taken out of the AFC folder (slots=70:3 removed);
- order line (fl26catlist sorts Select Team by it): every region 1..127 listed, 24 and 25 last.
Run after every Mod Studio build. --apply to write."""
import os, sys, re, time, shutil
SA = os.path.expanduser('~/mnt/SP Football Life 2027/SiderAddons/')
FILES = [SA + 'modules/fl26world.txt', SA + 'livecpk/_FL26Megapack/fl26world.txt']
LAST = [24, 25]
# inside the folders (Bern 5 Dec 03:53): CONCACAF = MLS 23, Liga MX 89, CAC/VYV 32, Caribbean/CFU 33;
# AFC = Saudi 28, China+Japan 21 (one region, the game orders those two), ACL Two/Challenge 30
BLOCK = [23, 89, 32, 33, 28, 21, 30]
stamp = time.strftime('%Y%m%d-%H%M')
for p in FILES:
    b = open(p, 'rb').read(); nl = b'\r\n' if b'\r\n' in b else b'\n'
    out = []
    for l in b.split(nl):
        s = l.decode('utf-8')
        if s.startswith('order '):
            cur = [int(x) for x in s[6:].split(',') if x]
            ids = [i for i in cur if i not in LAST]
            at = min(ids.index(b) for b in BLOCK if b in ids)
            ids = [i for i in ids if i not in BLOCK]
            ids[at:at] = BLOCK
            ids += [i for i in range(1, 128) if i not in ids and i not in LAST]
            s = 'order ' + ','.join(map(str, ids + LAST))
        elif s.startswith('confgroups '):
            s = re.sub(r'(slots=\S*?)(?:,70:3|70:3,)', r'\1', s)
        out.append(s.encode('utf-8'))
    if '--apply' in sys.argv:
        shutil.copy2(p, p + '.before-menuorder-' + stamp)
        open(p + '.tmp', 'wb').write(nl.join(out)); os.replace(p + '.tmp', p)
    print(p.split('SiderAddons/')[1], [x.decode()[:60] for x in out if x.startswith(b'order')], b'70:3' in nl.join(out))
