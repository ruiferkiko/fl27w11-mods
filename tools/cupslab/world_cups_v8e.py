"""CupsLab (Claude for Bern, 8 Dec 2026): cups added after the Build, the same way as mls_conference_cups.py.
Run AFTER every Mod Studio Build, after patch_ccups.py and mls_conference_cups.py, with Python 3.14:
    python3.14 world_cups_v8e.py [--apply]
- Argentina Torneo Apertura (292) and Torneo Clausura (293): knockouts of all 30 Liga Profesional clubs
  (the game's league stays the yearly table). Argentina plays February-December (cal=1).
  Apertura: filled 9 Feb, rounds 14 Feb - 14 Jun. Clausura: filled 9 Jul, rounds 19 Jul - 16 Nov.
  Seeding = last season's table (entry=30:1..30), season one = the clubs in the game's order (clubs=).
- CAF Super Cup (294, 4 clubs, late July): CAF Champions League 1 v CAF Confederation Cup 2,
  Confederation Cup 1 v Champions League 2 (last season's tables). Season one: Al Ahly, Simba, Mazembe, Sundowns.
Tables: mkcup.py (Mod Studio's own tool) copies the Belgian Cup rows (a knockout) for each cup.
Undo: *.before-v8ecups-<time> beside the three tables and both fl26world.txt.
"""
import os, sys, re, shutil, time, subprocess
HOME = os.path.expanduser('~')
SA = HOME + '/mnt/SP Football Life 2027/SiderAddons/'
WORLD = SA + 'livecpk/_FL26Megapack/'
DB = WORLD + 'common/etc/pesdb/'
FILES = [SA + 'modules/fl26world.txt', WORLD + 'fl26world.txt']
MS = HOME + '/msx/FL26ModStudio.exe_extracted/PYZ.pyz_extracted'
TABLES = ('Competition.bin', 'CompetitionRegulation.bin', 'CompetitionEntry.bin')
ARG = [2717, 1236, 2719, 1927, 5657, 2536, 139, 4995, 2722, 5366, 5659, 1238, 1239, 4997, 1922, 1240, 2726, 2727,
       1929, 1241, 5454, 1237, 138, 1242, 1243, 2730, 5046, 1926, 2538, 1244]   # Liga Profesional, the game's entry order
CAF_FIRST = [9029, 73059, 72791, 73029]
ARG_ENTRY = ['30:%d' % k for k in range(1, 31)]
CUPS = [  # cid, reg, code, name, region, mkcup clubs, line extras
    (152, 292, 'FL_ARG_APERTURA', 'Torneo Apertura', 17, ARG,
     dict(entry=ARG_ENTRY, fill=40, days=[45, 75, 105, 135, 165], cal=1, like=17, draw='byes', clubs=ARG)),
    (153, 293, 'FL_ARG_CLAUSURA', 'Torneo Clausura', 17, ARG,
     dict(entry=ARG_ENTRY, fill=190, days=[200, 230, 260, 290, 320], cal=1, like=17, draw='byes', clubs=ARG)),
    (154, 294, 'FL_CAF_SUPER4', 'CAF Super Cup', 29, CAF_FIRST,
     dict(entry=['964:1', '965:2', '965:1', '964:2'], fill=200, days=[205, 210], first=CAF_FIRST)),
]
APPLY = '--apply' in sys.argv
sys.path.insert(0, MS)
os.environ.setdefault('GAME', 'fl27')
import mkleague as M
import leaguebuilder as LB

def regs_in(db):
    d = M.load(db, 'CompetitionRegulation.bin')
    return {int.from_bytes(d[i * M.REG + 2:i * M.REG + 4], 'little') for i in range(len(d) // M.REG)}

have_regs = regs_in(DB)
comps = LB.competition_ids(DB)
have_cids = {c[0] for c in comps}
todo = []
for cup in CUPS:
    cid, reg, code, name = cup[:4]
    if reg in have_regs:
        names = [c[2] for c in comps if reg in c[1]]
        if names == [name]:
            print('%s already in the tables (competition %d, regulation %d)' % (name, cid, reg)); continue
        raise SystemExit('regulation %d is taken by %s' % (reg, names))
    if cid in have_cids:
        raise SystemExit('competition %d is taken' % cid)
    todo.append(cup)

stamp = time.strftime('%Y%m%d-%H%M')
if todo and APPLY:
    tmp = HOME + '/v8ecups_tmp'
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp + '/common/etc/pesdb')
    for f in TABLES:
        shutil.copy2(DB + f, tmp + '/common/etc/pesdb/' + f)
        if not os.path.exists(DB + f + '.before-v8ecups-' + stamp):
            shutil.copy2(DB + f, DB + f + '.before-v8ecups-' + stamp)
    for cid, reg, code, name, region, clubs, _ in todo:
        cmd = [sys.executable, '-c', 'import sys; sys.path.insert(0, %r); import mkcup; mkcup.main()' % MS,
               '--base', tmp + '/common/etc/pesdb', '--out', tmp, '--teams', ','.join(map(str, clubs)),
               '--cid', str(cid), '--reg', str(reg), '--region', str(region), '--name', name, '--code', code]
        r = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ, GAME='fl27'))
        print(r.stdout.strip()[-500:], r.stderr.strip()[-500:])
        if r.returncode:
            raise SystemExit('mkcup failed; the world was not changed')
    for f in TABLES:
        shutil.copy2(tmp + '/common/etc/pesdb/' + f, DB + f + '.tmp')
        os.replace(DB + f + '.tmp', DB + f)
    print('tables now:', [c for c in LB.competition_ids(DB) if c[0] in (152, 153, 154)])
elif todo:
    print('dry run: would add', [t[3] for t in todo])

def line(cid, reg, code, name, region, clubs, x):
    s = 'ccup %d ko=%d groups=0 entry=%s fill=%d national=1 days=%s' % (reg, reg, ','.join(x['entry']), x['fill'],
                                                                         ','.join(map(str, x['days'])))
    for k in ('cal', 'like', 'draw'):
        if k in x: s += ' %s=%s' % (k, x[k])
    if 'clubs' in x: s += ' clubs=' + ','.join(map(str, x['clubs']))
    if 'first' in x: s += ' first=' + ','.join(map(str, x['first']))
    return s + ' name=' + name

new = [line(*c) for c in CUPS]
for f in FILES:
    raw = open(f, 'rb').read().decode('utf-8')
    eol = '\r\n' if '\r\n' in raw else '\n'
    lines = [l for l in raw.split(eol) if not re.match(r'ccup (292|293|294) ', l)]
    last = max(i for i, l in enumerate(lines) if l.startswith('ccup '))
    lines[last + 1:last + 1] = new
    out = eol.join(lines)
    print(os.path.relpath(f, SA), 'ccup 292/293/294', 'written' if APPLY else '(dry run)')
    if APPLY and out != raw:
        if not os.path.exists(f + '.before-v8ecups-' + stamp):
            shutil.copy2(f, f + '.before-v8ecups-' + stamp)
        open(f + '.tmp', 'wb').write(out.encode('utf-8'))
        os.replace(f + '.tmp', f)
for l in new: print(l[:200])
