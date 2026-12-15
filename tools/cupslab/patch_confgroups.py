"""Claude for Bern, 5 Dec 2026. Select Team menu like the old FL27 menu: confederation -> league directly;
a country row only for countries with two or more leagues in that confederation (England, Germany, Portugal...).
Removes the single-league entries from `countries=` of the world file's confgroups line (fl26confgroups.lua: a grouped
slot with no country is a row of its own in its confederation). Run after every Mod Studio build. --apply to write."""
import os, sys, re, time, shutil, collections
SA = os.path.expanduser('~/mnt/SP Football Life 2027/SiderAddons/')
FILES = [SA + 'modules/fl26world.txt', SA + 'livecpk/_FL26Megapack/fl26world.txt']
APPLY = '--apply' in sys.argv
stamp = time.strftime('%Y%m%d-%H%M')
for p in FILES:
    b = open(p, 'rb').read(); nl = b'\r\n' if b'\r\n' in b else b'\n'
    lines = b.split(nl); out = []; names = {}
    for l in lines:
        if l.startswith(b'confnames '):
            for part in l[10:].decode('utf-8').split('|'):
                k, _, v = part.partition(':'); names[k] = v
    for l in lines:
        if l.startswith(b'confgroups '):
            s = l.decode('utf-8')
            slots = dict(x.split(':') for x in re.search(r'slots=(\S+)', s).group(1).split(','))
            ctry = [x.split(':') for x in re.search(r'countries=(\S+)', s).group(1).split(',')]
            n = collections.Counter((slots.get(sl), c) for sl, c in ctry)
            CONT = {'406', '407', '408', '409', '410', '42', '28', '49', '40', '41'}   # world continental leagues (CAF, AFC, OFC): never under a fake country row
            ok = lambda sl, c: n[(slots.get(sl), c)] >= 2 and sl not in CONT
            keep = [(sl, c) for sl, c in ctry if ok(sl, c)]
            drop = [(sl, c) for sl, c in ctry if not ok(sl, c)]
            print(os.path.basename(os.path.dirname(p)), 'country rows kept:', sorted({names.get(c, c) for _, c in keep}))
            print('  leagues now directly in their confederation:', len(drop), sorted({names.get(c, c) for _, c in drop}))
            s = re.sub(r'countries=\S+', 'countries=' + ','.join(f'{a}:{b}' for a, b in keep), s)
            l = s.encode('utf-8')
        out.append(l)
    if APPLY:
        shutil.copy2(p, p + '.before-confgroups-' + stamp)
        open(p + '.tmp', 'wb').write(nl.join(out)); os.replace(p + '.tmp', p)
print('applied' if APPLY else 'dry run (add --apply)')
