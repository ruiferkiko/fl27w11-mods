"""Claude 9 Dec 2026: write sb_cfg/*.json for the CAF family (base AFCON 2025) and run them. usage: python sb_batch.py name [name...]"""
import json, sys, subprocess, os
C = "C:/Program Files (x86)/SP Football Life 2027/SiderAddons/content/"; SB = C + "scoreboards/"; IC = C + "matchday-loading/icons/"; ST = "C:/FL27Tools/_staging_scoreboards/"
CAF = dict(base=SB + "AFCON 2025", title_box=[776, 22, 1026, 42], title_rgb=[255, 255, 255], fam='red', ref=0.18,
           emblem_boxes=[[556, 784, 630, 832], [850, 46, 888, 114], [780, 788, 804, 830]])
P = {
 'caf_cl': dict(CAF, name='CAF Champions League v2', title='CAF CHAMPIONS LEAGUE', tint=[22, 72, 152], emblem_png=IC + 'cafcl_logo.png'),
 'caf_cc': dict(CAF, name='CAF Confederation Cup v2', title='CAF CONFEDERATION CUP', tint=[226, 108, 22], emblem_png=IC + 'cafcc_logo.png'),
 'caf_cup': dict(CAF, name='CAF Cup v2', title='CAF CUP', tint=[0, 128, 120], emblem_png=IC + 'cafcup_logo.png'),
 'caf_sc': dict(CAF, name='CAF Super Cup v2', title='CAF SUPER CUP', tint=[170, 130, 30], emblem_png=IC + 'cafsuper_logo.png'),
}
AFC = dict(base=SB + "AFC/Champions League", title_box=[892, 214, 1034, 238], title_rgb=[255, 255, 255], fam='blue', ref=0.5,
           emblem_boxes=[[96, 434, 218, 574], [926, 256, 994, 326], [2130, 480, 2174, 528]])
P.update({
 'acl2': dict(AFC, name='AFC Champions League Two v2', title='AFC CHAMPIONS LEAGUE TWO', tint=[74, 62, 170], emblem_png=IC + 'acl2_logo.png'),
 'aclc': dict(AFC, name='AFC Challenge League v2', title='AFC CHALLENGE LEAGUE', tint=[46, 96, 176], emblem_png=IC + 'aclchallenge_logo.png'),
 'ofccl': dict(AFC, name='OFC Champions League v2', title='OFC CHAMPIONS LEAGUE', tint=[0, 122, 170], emblem_png=IC + 'ofccl_logo.png'),
 'ofcpl': dict(AFC, name='OFC Pro League v2', title='OFC PRO LEAGUE', tint=[24, 140, 84], emblem_png=IC + 'ofcpl_logo.png'),
})
MLS = dict(base=SB + "USA/MLS", title_box=None, emblem_boxes=[[700, 114, 792, 210], [44, 760, 120, 840]])
PT = dict(base=SB + "Portugal/Liga Betclic/Sport TV", title_box=[2150, 36, 2426, 96], title_rgb=[255, 255, 255], fam='red', ref=0.3,
          emblem_boxes=[[724, 428, 836, 462]])
P.update({
 'lc': dict(MLS, name='Leagues Cup v2', emblem_png=IC + 'leaguescup_logo.png'),
 'lp2': dict(PT, name='Liga Portugal 2 v2', title='LIGA PORTUGAL 2', tint=[0, 140, 72], emblem_png=IC + 'ligapt2_logo.png'),
 'tdl': dict(PT, name='Taca da Liga v2', title="TACA DA LIGA", tint=[22, 74, 160], emblem_png=IC + 'tacadaliga_logo.png'),
})
CC = dict(base=SB + "CONCACAF/CONCACAF Champions League/ESPN", ref_bin='licenceTextureAcl.bin', ref_tex=0, fam='blue', ref=0.45, emblem_boxes=[[2566, 774, 2666, 926], [848, 84, 898, 154], [1040, 84, 1090, 154]])
LIC = "C:/FL27Tools/_staging_scoreboards/_work/"
def cc(name, key, title, tint):
    return dict(CC, name=name, title=title, tint=tint, emblem_png='C:/FL27Tools/scripts/emb/%s.png' % key)
P.update({'cac': cc('Central American Cup v2', 'central_american_cup', 'CENTRAL AMERICAN CUP', [200, 40, 40]),
          'vyv': cc('Coupe VYV v2', 'coupe_vyv', 'COUPE VYV', [0, 130, 140]),
          'car': cc('Caribbean Cup v2', 'caribbean_cup', 'CARIBBEAN CUP', [230, 130, 20]),
          'cfu': cc('CFU Club Shield v2', 'cfu_club_shield', 'CFU CLUB SHIELD', [40, 150, 80])})
if __name__ == '__main__':
    for k in sys.argv[1:]:
        c = dict(P[k]); c['dst'] = ST + c.pop('name'); n = os.path.basename(c['dst'])
        json.dump(c, open('sb_cfg/%s.json' % k, 'w'), indent=1)
        subprocess.run([sys.executable, 'sb_make.py', 'sb_cfg/%s.json' % k], check=True)
        subprocess.run([sys.executable, ('sb_preview_acl.py' if 'ref_bin' in c else 'sb_preview.py'), c['dst'], c['dst'] + '_previews'], check=True)
