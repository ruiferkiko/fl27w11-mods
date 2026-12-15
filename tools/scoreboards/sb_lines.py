import re
m=open("C:/Program Files (x86)/SP Football Life 2027/SiderAddons/content/scoreboards/map_competitions.txt",encoding='utf-8',errors='replace').read().splitlines()
names=["Recopa Sudamericana","CAF Champions League","CAF Confederation Cup","CAF Cup","CAF Super Cup","AFC Champions League Two","AFC Challenge League","OFC Champions League","OFC Pro League","Leagues Cup","Liga Portugal 2","Taca da Liga"]
BS="\\"
out=["# Linhas para content"+BS+"scoreboards"+BS+"map_competitions.txt (Claude 9 Dec 2026). Cada bloco SUBSTITUI as linhas atuais 'FL27 World"+BS+"<nome>' pelas do pack '<nome> v2'.",
"# Copiar as pastas '<nome> v2' de C:"+BS+"FL27Tools"+BS+"_staging_scoreboards para content"+BS+"scoreboards"+BS+"FL27 World"+BS+" (as pastas *_previews nao se copiam)."]
for n in names:
    ids=[]
    for l in m:
        mm=re.match(r'^\s*(\d+),\s*FL27 World'+re.escape(BS)+re.escape(n)+r'\s*(#.*)?$',l)
        if mm: ids.append(mm.group(1))
    out.append("# %s -> FL27 World%s%s v2" % (n,BS,n))
    out+=["%s, FL27 World%s%s v2" % (i,BS,n) for i in ids]
    print(n,len(ids))
open("C:/FL27Tools/_staging_scoreboards/linhas_para_mestre.txt","w",encoding='utf-8').write("\n".join(out)+"\n")

# --- CONCACAF leagues (blocks borrow CONCACAF CCL ESPN/Fox in the map) ---
blocks = {"CONCACAF Central American Cup": "Central American Cup", "Coupe VYV": "Coupe VYV", "CONCACAF Caribbean Cup": "Caribbean Cup", "CFU Club Shield": "CFU Club Shield"}
extra = []
for hdr, pk in blocks.items():
    ids = []; on = False
    for l in m:
        if l.startswith('#'): on = l.startswith('# ' + hdr + ' (from'); continue
        if on:
            mm = re.match(r'^\s*(\d+),', l)
            if mm and mm.group(1) not in ids: ids.append(mm.group(1))
    extra.append("# %s (hoje usa CONCACAF%sCONCACAF Champions League) -> FL27 World%s%s v2 (substituir as linhas desse bloco)" % (hdr, BS, BS, pk))
    extra += ["%s, FL27 World%s%s v2" % (i, BS, pk) for i in ids]; print(pk, len(ids))
open("C:/FL27Tools/_staging_scoreboards/linhas_para_mestre.txt", "a", encoding="utf-8").write("\n".join(extra) + "\n")
