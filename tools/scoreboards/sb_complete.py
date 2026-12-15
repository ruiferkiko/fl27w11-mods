# Claude 9 Dec 2026: complete every X v2 pack from the current pack / base (copies only missing files, unchanged)
import os, shutil, json, sys
C = "C:/Program Files (x86)/SP Football Life 2027/SiderAddons/content/scoreboards/"; ST = "C:/FL27Tools/_staging_scoreboards/"
def files(root):
    out = set()
    for r, d, f in os.walk(root):
        if 'flag_teams' in os.path.normpath(r).split(os.sep): continue
        for x in f: out.add(os.path.relpath(os.path.join(r, x), root).replace(os.sep, '/'))
    return out
CUR = {'Recopa Sudamericana': 'Recopa Sudamericana', 'CAF Champions League': 'CAF Champions League', 'CAF Confederation Cup': 'CAF Confederation Cup', 'CAF Cup': 'CAF Cup', 'CAF Super Cup': 'CAF Super Cup',
       'AFC Champions League Two': 'AFC Champions League Two', 'AFC Challenge League': 'AFC Challenge League', 'OFC Champions League': 'OFC Champions League', 'OFC Pro League': 'OFC Pro League',
       'Leagues Cup': 'Leagues Cup', 'Liga Portugal 2': 'Liga Portugal 2', 'Taca da Liga': 'Taca da Liga'}
BASE = {k: json.load(open('sb_cfg/%s.json' % v))['base'] for k, v in {}.items()}
cfgs = {}
for f in os.listdir('sb_cfg'):
    c = json.load(open('sb_cfg/' + f)); cfgs[os.path.basename(c['dst'])] = c['base']
lines = []
for pk in sorted(x for x in os.listdir(ST) if x.endswith(' v2')):
    name = pk[:-3]; v2 = ST + pk; have = files(v2); srcs = []
    if name in CUR and os.path.isdir(C + 'FL27 World/' + name): srcs.append(C + 'FL27 World/' + name)
    if pk in cfgs: srcs.append(cfgs[pk])
    copied = []
    for s in srcs:
        for rel in sorted(files(s) - have):
            if rel.endswith('.tmp'): continue
            dst = os.path.join(v2, rel); os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copy2(os.path.join(s, rel), dst); have.add(rel); copied.append(rel)
    miss = []
    for s in srcs: miss += sorted(files(s) - have)
    lines.append('%s: %d ficheiros; copiados sem alterar: %d; em falta vs %s: %d' % (pk, len(have), len(copied), [os.path.basename(s) for s in srcs], len(miss)))
    for r in copied[:40]: lines.append('    + ' + r)
open(ST + 'comparacao_v2_vs_atual.txt', 'w', encoding='utf-8').write('\n'.join(lines) + '\n'); print('\n'.join(l for l in lines if not l.startswith('    ')))
