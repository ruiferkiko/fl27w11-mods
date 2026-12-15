"""CupsLab (Claude for Bern, 4 Dec 2026): give the world's new clubs the commentary (name speech) id their club had
in FL26. Team.bin u32 at offset 0 is the id the commentary uses for the club name (FL26: Tondela 55, AVS 446,
Leicester 101902; GigaPack's new records carry 266000+ numbers that no speech has). Matched by name.
Run after every Mod Studio Build, with Python 3.14:  python3.14 commentary_ids_from_fl26.py [--apply]
Not verified in game yet. Undo: Team.bin.before-commentary-<time> beside the world's Team.bin."""
import os, sys, struct, zlib, shutil, time, unicodedata, json
H = os.path.expanduser('~')
sys.path.insert(0, H + '/msx/FL26ModStudio.exe_extracted/PYZ.pyz_extracted')
os.environ.setdefault('GAME', 'fl27')
import pesdb as P
FL26 = H + '/fl26tables/common/etc/pesdb'     # Team.bin taken out of FL26's data_s2526d.cpk
WDB = H + '/mnt/SP Football Life 2027/SiderAddons/livecpk/_FL26Megapack/common/etc/pesdb'
GAME = H + '/mnt/FL27Tools/ModStudio/FL27-tables-newest/common/etc/pesdb'
APPLY = '--apply' in sys.argv
SKIP = {'fc', 'cf', 'cd', 'sc', 'ac', 'club', 'de', 'sad', 'futebol', 'football', 'clube', 'sporting', 'sport', 'the'}

def key(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    w = [x for x in ''.join(c if c.isalnum() else ' ' for c in s).split() if x not in SKIP]
    return ' '.join(w)

F = P.team_rows(P.load('Team', FL26))
W = P.team_rows(P.load('Team', WDB))
G = P.team_rows(P.load('Team', GAME))
fl26 = {}
for t, r in F.items():
    fl26.setdefault(key(r.get('name')), []).append(t)
fl26 = {k: v[0] for k, v in fl26.items() if len(v) == 1 and k}
raw = open(WDB + '/Team.bin', 'rb').read()
data = bytearray(zlib.decompress(raw[16:]))
REC = 1532
idx = {struct.unpack_from('<I', data, i + 8)[0]: i for i in range(0, len(data), REC)}
changes = []
for t, r in W.items():
    if t in G or t in (73282, 73584):   # game clubs keep theirs; homonyms (Independiente PAN, Liverpool URU)
        continue
    f = fl26.get(key(r.get('name')))
    if f is None:
        continue
    new = struct.unpack_from('<I', bytes(F[f]['raw']), 0)[0]
    old = struct.unpack_from('<I', data, idx[t])[0]
    if new != old:
        changes.append((t, r.get('name'), f, F[f].get('name'), old, new))
        struct.pack_into('<I', data, idx[t], new)
for c in changes:
    print('%6d %-32s <- FL26 %5d %-28s  %d -> %d' % c)
print(len(changes), 'clubs', 'changed' if APPLY else 'would change (dry run)')
if APPLY and changes:
    stamp = time.strftime('%Y%m%d-%H%M')
    shutil.copy2(WDB + '/Team.bin', WDB + '/Team.bin.before-commentary-' + stamp)
    z = zlib.compress(bytes(data), 9)
    open(WDB + '/Team.bin.tmp', 'wb').write(raw[:8] + struct.pack('<II', len(z), len(data)) + z)
    os.replace(WDB + '/Team.bin.tmp', WDB + '/Team.bin')
    json.dump([list(c) for c in changes], open(H + '/mnt/FL27Tools/CupsLab/commentary_ids_' + stamp + '.json', 'w'),
              ensure_ascii=False, indent=0)
