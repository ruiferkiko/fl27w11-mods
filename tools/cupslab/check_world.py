"""Read-only check of the FL27 world setup (Claude for Bern, 4 Dec 2026). Changes nothing.
Usage: python3 check_world.py"""
import os, re, glob, collections
H = os.path.expanduser('~')
SA = H + '/mnt/SP Football Life 2027/SiderAddons/'
C = SA + 'content/'
out = []
def say(*a): out.append(' '.join(str(x) for x in a))

def lines(p):
    return open(p, 'rb').read().decode('utf-8', 'replace').replace('\r\n', '\n').split('\n')

# 1. map files: blocks, ids, folders
for rel, base in (('scoreboards/map_competitions.txt', C + 'scoreboards/'), ('compe-menus/map.txt', C + 'compe-menus/'),
                  ('menu-server/map_competitions.txt', None), ('omb/map_competitions.txt', None),
                  ('referee/map_competitions.txt', None)):
    L = lines(C + rel)
    blocks = sum(1 for l in L if 'FL27 world (Mod Studio' in l and 'BEGIN' in l)
    ms = sum(1 for l in L if 'FL26 Mod Studio' in l)
    missing, ids, inblock = [], collections.Counter(), False
    for l in L:
        if 'FL27 world (Mod Studio' in l: inblock = True
        if 'FL27 world - END' in l: inblock = False
        m = re.match(r'^\s*(\d+)\s*,\s*([^#;]+?)\s*(#.*)?$', l)
        if not m or l.lstrip().startswith(('#', ';')): continue
        ids[int(m.group(1))] += 1
        if base and inblock:
            target = m.group(2).strip().replace('\\', '/')
            if not os.path.isdir(base + target): missing.append(target)
    say('%-34s world blocks %d | Mod Studio tagged lines %d | ids %d | block folders missing %d %s'
        % (rel, blocks, ms, len(ids), len(set(missing)), sorted(set(missing))[:5]))

# 2. fl26world.txt
W = [SA + 'modules/fl26world.txt', SA + 'livecpk/_FL26Megapack/fl26world.txt']
same = open(W[0], 'rb').read() == open(W[1], 'rb').read()
wl = lines(W[0])
cc = [l for l in wl if l.startswith('ccup ')]
say('fl26world.txt: both copies identical:', same, '| ccup lines', len(cc), '| gsuper', sum(l.startswith('gsuper') for l in wl),
    '| Liga MX cup=166:', any(l.startswith('league 221 ') and ' cup=166' in l for l in wl),
    '| 290/291:', [l.split()[1] for l in cc if l.split()[1] in ('290', '291')],
    '| July cups patched:', all(' alt=' in l for l in cc if ' name=Leagues Cup' in l or 'Intercontinental' in l))

# 3. emblems of the world competitions
WL = SA + 'livecpk/World Logos Claude/common/render/symbol/emblemLc/'
KO = C + 'kickoff-looks/emblemLc/'
need = [130, 131, 132, 133, 135, 136, 770, 771, 772, 773, 774, 775]
say('emblems missing in World Logos Claude:', [c for c in need if not os.path.exists(WL + 'emb_%04d_ll.png' % c)],
    '| in kickoff-looks:', [c for c in need if not os.path.exists(KO + 'emb_%04d_ll.png' % c)])

# 4. own scoreboard and menu folders
sb = sorted(os.listdir(C + 'scoreboards/FL27 World'))
cm_map = '\n'.join(lines(C + 'compe-menus/map.txt'))
sb_map = '\n'.join(lines(C + 'scoreboards/map_competitions.txt'))
say('FL27 World scoreboard packs:', len(sb), '| not mapped:', [f for f in sb if 'FL27 World\\' + f not in sb_map])
for f in ('CAF Cup', 'CAF Super Cup', 'Leagues Cup', 'FIFA Intercontinental Cup', 'Copa MX', 'Campeones Cup',
          'Supporters Shield', 'MLS Eastern Conference Cup', 'MLS Western Conference Cup'):
    d = C + 'compe-menus/' + f
    say('  menus %-28s folder %s crossfade %s tile %s gamePlan %s mapped %s' % (f, os.path.isdir(d), os.path.exists(d + '/crossfade.bin'),
        os.path.exists(d + '/tile.bin'), os.path.exists(d + '/common/menu/general/gamePlan.bin'), (', ' + f) in cm_map))

# 5. KickoffLooks + cinematics
ko = open(SA + 'modules/KickoffLooks.lua', encoding='utf-8', errors='replace').read()
cin = open(SA + 'modules/common/cinematics.lua', encoding='utf-8', errors='replace').read()
say('KickoffLooks version:', re.search(r'version = "([\d.]+)"', ko).group(1), '| cinematics world block:', cin.count('FL27 world (Mod Studio'),
    '| entrance groups:', len(re.findall(r'COMP\[id\] = \{', cin.split('FL27 world (Mod Studio')[1] if 'FL27 world (Mod Studio' in cin else '')))

# 6. stadium map: new clubs (team ids > 70000 or world clubs) with a stadium line
mt = '\n'.join(lines(C + 'stadiums/map_teams.txt'))
st_ids = set(int(x) for x in re.findall(r'(?m)^\s*(\d+)\s*,', mt))
say('stadium map_teams lines:', len(st_ids))
print('\n'.join(out))
