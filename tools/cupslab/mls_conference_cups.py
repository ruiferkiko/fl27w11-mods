"""CupsLab stage 4 (Claude for Bern, 4 Dec 2026): MLS Eastern and Western Conference Cups, 15 clubs each.

Run AFTER every Mod Studio Build and AFTER patch_ccups.py:  python3 mls_conference_cups.py [--apply]
(needs Mod Studio's own code: run it with Python 3.14 as the README says)

How (all from Mod Studio's own code, extracted from FL26ModStudio.exe):
1. mkcup.py (Mod Studio's tool "Add one knockout cup, the same way mkleague.py adds a league") adds each cup to the
   world's tables: a copy of the game's Belgian Cup rows (a knockout), bracket 15, the 15 clubs entered, region USA (23).
2. A 'ccup' line per cup in fl26world.txt (both copies), the same kind of line Mod Studio writes for its single-match
   league cups (Carabao Cup, Taca da Liga: like=23 draw=byes), with the 15 clubs invited (clubs=) every season and
   cal=1 because MLS plays February-December. Days are day-of-year (as in the Carabao line): 4 rounds,
   first round 7 matches + 1 bye.
Not seen running yet. A cup that cannot be filled is simply not started (fl26swiss), the rest of the world is untouched.
Undo: the three table files and fl26world.txt are kept beside the originals as *.before-mlsconf-<time>.
"""
import os, sys, re, shutil, time, subprocess
HOME = os.path.expanduser('~')
SA = HOME + '/mnt/SP Football Life 2027/SiderAddons/'
WORLD = SA + 'livecpk/_FL26Megapack/'
DB = WORLD + 'common/etc/pesdb/'
FILES = [SA + 'modules/fl26world.txt', WORLD + 'fl26world.txt']
MS = HOME + '/msx/FL26ModStudio.exe_extracted/PYZ.pyz_extracted'
TABLES = ('Competition.bin', 'CompetitionRegulation.bin', 'CompetitionEntry.bin')
# real 2026 MLS conferences (FL27 team ids)
EAST = [5736, 5832, 4148, 5737, 4151, 4152, 5738, 4156, 5739, 4157, 5061, 4158, 5062, 4159, 4165]
WEST = [5740, 4150, 4153, 4154, 4155, 5741, 5063, 4160, 4161, 6084, 4162, 4163, 4164, 5072, 4166]
CUPS = [  # (competition id, regulation id, code, name, clubs)
    (150, 290, 'FL_MLS_EAST', 'MLS Eastern Conference Cup', EAST),
    (151, 291, 'FL_MLS_WEST', 'MLS Western Conference Cup', WEST),
]
FILL, DAYS = 95, [98, 161, 238, 272]   # filled 5 April; rounds 8 Apr, 10 Jun, 26 Aug, 29 Sep
APPLY = '--apply' in sys.argv
sys.path.insert(0, MS)
os.environ.setdefault('GAME', 'fl27')
import mkleague as M
import leaguebuilder as LB

def regs_in(db):
    d = M.load(db, 'CompetitionRegulation.bin')
    return {int.from_bytes(d[i * M.REG + 2:i * M.REG + 4], 'little') for i in range(len(d) // M.REG)}

have_regs = regs_in(DB)
have_cids = {c[0] for c in LB.competition_ids(DB)}
todo = []
for cid, reg, code, name, clubs in CUPS:
    assert len(clubs) == 15 and len(set(clubs)) == 15
    if reg in have_regs:
        names = [c[2] for c in LB.competition_ids(DB) if reg in c[1]]
        if names == [name]:
            print('%s already in the tables (competition %d, regulation %d)' % (name, cid, reg)); continue
        raise SystemExit('regulation %d is taken by %s: pick other ids in CUPS' % (reg, names))
    if cid in have_cids:
        raise SystemExit('competition %d is taken: pick other ids in CUPS' % cid)
    todo.append((cid, reg, code, name, clubs))

stamp = time.strftime('%Y%m%d-%H%M')
if todo and APPLY:
    tmp = HOME + '/mlsconf_tmp'
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp + '/common/etc/pesdb')
    for f in TABLES:
        shutil.copy2(DB + f, tmp + '/common/etc/pesdb/' + f)
        if not os.path.exists(DB + f + '.before-mlsconf-' + stamp):
            shutil.copy2(DB + f, DB + f + '.before-mlsconf-' + stamp)
    for cid, reg, code, name, clubs in todo:
        cmd = [sys.executable, '-c', 'import sys; sys.path.insert(0, %r); import mkcup; mkcup.main()' % MS,
               '--base', tmp + '/common/etc/pesdb', '--out', tmp, '--teams', ','.join(map(str, clubs)),
               '--cid', str(cid), '--reg', str(reg), '--region', '23', '--name', name, '--code', code]
        r = subprocess.run(cmd, capture_output=True, text=True, env=dict(os.environ, GAME='fl27'))
        print(r.stdout.strip()[-600:], r.stderr.strip()[-600:])
        if r.returncode:
            raise SystemExit('mkcup failed; the world was not changed')
    for f in TABLES:   # new files over the old (os.replace: a hardlinked copy elsewhere keeps its old content)
        shutil.copy2(tmp + '/common/etc/pesdb/' + f, DB + f + '.tmp')
        os.replace(DB + f + '.tmp', DB + f)
    print('tables now:', [c for c in LB.competition_ids(DB) if c[0] in (150, 151)])
elif todo:
    print('dry run: would add', [t[3] for t in todo])

def line(cid, reg, name, clubs):
    entry = ','.join('166:%d' % k for k in range(1, 16))
    return ('ccup %d ko=%d groups=0 entry=%s fill=%d national=1 days=%s cal=1 like=23 draw=byes clubs=%s name=%s'
            % (reg, reg, entry, FILL, ','.join(map(str, DAYS)), ','.join(map(str, clubs)), name))

for f in FILES:
    raw = open(f, 'rb').read().decode('utf-8')
    eol = '\r\n' if '\r\n' in raw else '\n'
    lines = [l for l in raw.split(eol) if not re.match(r'ccup (290|291) ', l)]
    last = max(i for i, l in enumerate(lines) if l.startswith('ccup '))
    new = [line(cid, reg, name, clubs) for cid, reg, code, name, clubs in CUPS]
    lines[last + 1:last + 1] = new
    out = eol.join(lines)
    print(os.path.relpath(f, SA), 'ccup lines for 290/291', 'written' if APPLY else '(dry run)')
    if APPLY and out != raw:
        if not os.path.exists(f + '.before-mlsconf-' + stamp):
            shutil.copy2(f, f + '.before-mlsconf-' + stamp)
        open(f + '.tmp', 'wb').write(out.encode('utf-8'))
        os.replace(f + '.tmp', f)
print(new[0][:220])
