# Claude 12 Dec 2026: OFC Champions League / Pro League v3 on the FIFA Club World Cup pack, all CWC/FIFA/DAZN marks replaced.
import os, shutil, glob, numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
import fl27bin as B, txp2, sb_make as M
from namebar import rebuild, WESYS_HEAD
C = "C:/Program Files (x86)/SP Football Life 2027/SiderAddons/content/"
BASE = C + "scoreboards/FIFA/FIFA Club World Cup"; CUR = C + "scoreboards/FL27 World/"; ICON = C + "matchday-loading/icons/"
OUT = "C:/FL27Tools/_staging_scoreboards_ofc/"
def symbol(path, l, t, r, b):
    im = Image.open(path).convert('RGBA'); im = im.crop(im.getbbox()); im = im.crop((int(im.width*l), int(im.height*t), int(im.width*r), int(im.height*b))); return im.crop(im.getbbox())
PACKS = {
 'OFC Champions League': dict(title='OFC CHAMPIONS LEAGUE', title_rgb=(255,255,255), accent=(132,192,56), navy=(6,20,60), disc=(255,255,255), sym=symbol(ICON+'ofccl_logo.png',0,0,1,0.60)),
 'OFC Pro League':       dict(title='OFC PRO LEAGUE', title_rgb=(240,192,112), accent=(240,192,112), navy=(8,14,40), disc=(8,14,40), sym=symbol(ICON+'ofcpl_logo.png',0,0,0.36,1)),
}
# element: (name, bin, texture, box, mirrored too, threshold)
EL = [('title','licence/game2dPes.bin',1,(562,205,982,241),True,0.80), ('badge','licence/game2dPes.bin',1,(703,86,841,126),False,0.78),
      ('dazn','licence/game2dPes.bin',1,(266,724,360,818),False,0.80), ('ring','licence/game2dPes.bin',1,(677,721,749,793),False,0.80),
      ('ring','licence/game2dPesEnter.bin',1,(1048,878,1202,1022),False,0.75),
      ('title','general/pauseMenu.bin',1,(538,1025,1392,1078),False,0.80), ('title','licence/resultTeamRecordPes.bin',0,(603,250,1242,288),False,0.80),
      ('ring','general/pauseMenu.bin',1,(432,1010,520,1094),False,0.80), ('ring','general/pauseMenu.bin',1,(1408,1010,1496,1094),False,0.80)]
CACHE = {}
COARSE = M.SCALES
DENSE = tuple(round(float(v), 3) for v in np.arange(0.44, 1.5, 0.02))
def templates():
    out = []
    for name, f, i, box, mir, thr in EL:
        d, _ = B.load(BASE + '/common/menu/' + f); R = txp2.parse(bytearray(d))
        t = M.flat(B.to_image(B.get_raw(d, R.textures[i])).convert('RGBA').crop(box))
        out.append((name, t, thr, False))
        if mir: out.append((name, cv2.flip(t, 1), thr, True))
    return out
def text_img(w, h, text, rgba, fill=0.62):
    for size in range(int(h*1.3), 5, -1):
        f = ImageFont.truetype(M.FONT, size); bb = f.getbbox(text)
        if bb[2]-bb[0] <= w*0.95 and bb[3]-bb[1] <= h*fill: break
    im = Image.new('RGBA', (w, h), (0,0,0,0)); ImageDraw.Draw(im).text(((w-(bb[2]-bb[0]))//2-bb[0], (h-(bb[3]-bb[1]))//2-bb[1]), text, font=f, fill=rgba); return im
def draw(img, name, box, mirrored, c):
    x, y, w, h = box; a = np.asarray(img).copy()
    if name == 'title':
        L = a[y:y+h, max(0, x-3)].astype(np.float32); Rr = a[y:y+h, min(a.shape[1]-1, x+w+2)].astype(np.float32); t = np.linspace(0, 1, w)[None, :, None]
        a[y:y+h, x:x+w] = (L[:, None, :]*(1-t) + Rr[:, None, :]*t).astype(np.uint8); out = Image.fromarray(a, 'RGBA')
        tx = text_img(w, h, c['title'], c['title_rgb'] + (255,), 0.66)
        out.alpha_composite(tx.transpose(Image.FLIP_LEFT_RIGHT) if mirrored else tx, (x, y)); return out
    if name == 'badge':
        col = tuple(int(v) for v in a[y+h//2, x+4][:3]) + (255,); out = Image.fromarray(a, 'RGBA'); ImageDraw.Draw(out).rectangle((x, y, x+w-1, y+h-1), fill=col)
        out.alpha_composite(text_img(w, h, 'OFC', c['navy'] + (255,), 0.7), (x, y)); return out
    k4 = np.array([a[y, x], a[y, x+w-1], a[y+h-1, x], a[y+h-1, x+w-1]])
    a[y:y+h, x:x+w] = np.median(k4, axis=0).astype(np.uint8) if (k4[:, 3] > 200).all() else 0; out = Image.fromarray(a, 'RGBA')   # opaque backdrop: repaint it, no hole
    if name == 'dazn': out.alpha_composite(text_img(w, h, 'FIFA+', (255,255,255,210), 0.5), (x, y)); return out
    m = Image.new('L', (w*4, h*4), 0); ImageDraw.Draw(m).ellipse((0, 0, w*4-1, h*4-1), fill=255)
    disc = Image.new('RGBA', (w, h), c['disc'] + (255,)); disc.putalpha(m.resize((w, h), Image.LANCZOS))
    s = c['sym']; k = min(w*0.76/s.width, h*0.76/s.height); s = s.resize((max(1, int(s.width*k)), max(1, int(s.height*k))), Image.LANCZOS)
    disc.alpha_composite(s, ((w-s.width)//2, (h-s.height)//2)); out.alpha_composite(disc, (x, y)); return out
def tint(img, accent, navy):   # like M.tint, but also the dim gold stripes (r 20..60)
    a = np.asarray(img).astype(np.float32); c = a[..., :3]; mx = c.max(-1); sat = (mx - c.min(-1)) / (mx + 1e-3)
    r, g, b = c[..., 0], c[..., 1], c[..., 2]; gold = (sat > 0.25) & (r >= g) & (g > b) & (r > 18)
    t = np.clip((0.3*r + 0.59*g + 0.11*b) / 255.0 / 0.75, 0, 1.25)[..., None]
    out = c.copy(); dark = (mx < 40) & ~gold; k = (1 - mx / 40.0)[..., None]; out[dark] = (c*(1-k) + np.array(navy, np.float32)*k)[dark]
    base = np.array(navy, np.float32) * np.clip(1 - t / 0.35, 0, 1)
    out[gold] = np.clip(np.array(accent, np.float32)*t + base, 0, 255)[gold]
    a[..., :3] = out; return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA')
def build(pk, c, tpls):
    dst = OUT + pk + ' v3'; cur = CUR + pk + ' v2'
    if os.path.exists(dst): raise SystemExit('DST exists: ' + dst)
    skip = shutil.ignore_patterns('flag_teams', 'movie', 'gamePlan.bin', '*.claude', 'preview.dds')
    shutil.copytree(BASE, dst, ignore=skip)
    for p in glob.glob(dst + '/common/**/*.bin', recursive=True):
        if 'matchMenuIcon_tex' in p: continue   # pause-menu button icons stay exactly as the base ships them
        d, head = B.load(p)
        try: R = txp2.parse(bytearray(d))
        except Exception: continue
        new = {}
        for t in R.textures:
            raw = B.get_raw(d, t); w, hh, fmt = B.header_info(raw[:64])
            if fmt not in (0x15, 0x1a): continue
            img = B.to_image(raw).convert('RGBA'); orig = np.asarray(img).copy(); spots = []
            if w >= 200:
                g = M.flat(img)
                key = (os.path.relpath(p, dst), t.index)
                for name, tpl, thr, mir in ([] if key in CACHE else tpls):
                    M.SCALES = DENSE if name in ('title', 'badge') else COARSE
                    for s in M.find(g, tpl, thr):
                        x, y, ww, h2 = s
                        if not any(abs(x+ww/2-(q[0]+q[2]/2)) < ww/2 and abs(y+h2/2-(q[1]+q[3]/2)) < h2/2 for _, q, _m in spots): spots.append((name, s, mir))
                spots = CACHE.setdefault(key, spots)
            img = tint(img, c['accent'], c['navy'])
            for name, s, mir in spots: img = draw(img, name, s, mir, c)
            if np.array_equal(np.asarray(img), orig): continue
            new[t.index] = raw[:64] + M.enc(img, fmt)
            if spots: print(pk, os.path.basename(p), t.name, sorted(n + ('~' if m else '') for n, _, m in spots), flush=True)
        if new:
            data = B.wrap(bytes(M.fix_size(rebuild(d, R, new))), WESYS_HEAD, level=6); open(p, 'wb').write(data)
    # club crests of the current pack, and its contrast_names slots filled with the NEW bins (never the AFC ones)
    for p in glob.glob(cur + '/common/render/**/*.png', recursive=True):
        q = os.path.join(dst, os.path.relpath(p, cur)); os.makedirs(os.path.dirname(q), exist_ok=True); shutil.copy2(p, q)
    for p in glob.glob(cur + '/contrast_names/**/*.bin', recursive=True):
        rel = os.path.relpath(p, cur); inner = os.path.join(*rel.split(os.sep)[2:]); q = os.path.join(dst, rel)
        os.makedirs(os.path.dirname(q), exist_ok=True); shutil.copy2(os.path.join(dst, inner), q)
    open(dst + '/_claude.txt', 'w').write('Made by Claude 12 Dec 2026 (sb_ofc.py) from FIFA Club World Cup: %s\n' % c['title'])
    previews(dst)
def previews(dst):
    out = dst + '_previews'; os.makedirs(out, exist_ok=True)
    for f, i, n in [('game2dPes.bin',1,'game2dPes'), ('game2dPesEnter.bin',1,'enter'), ('licenceTexturePes.bin',0,'licence')]:
        d, _ = B.load(dst + '/common/menu/licence/' + f); R = txp2.parse(bytearray(d)); im = B.to_image(B.get_raw(d, R.textures[i])).convert('RGBA')
        im = im.crop(im.getbbox()); bg = Image.new('RGBA', im.size, (110,110,120,255)); bg.alpha_composite(im); bg.thumbnail((1600,1600)); bg.convert('RGB').save(out + '/preview_%s.png' % n)
        if n == 'game2dPes':
            p = Image.open(out + '/preview_game2dPes.png').convert('RGBA'); p = p.crop((0, 0, p.width*3//10, p.width*3//10)).resize((512,512), Image.LANCZOS); p.save(dst + '/preview.dds', pixel_format='DXT5')
if __name__ == '__main__':
    tp = templates()
    for pk, c in PACKS.items(): build(pk, c, tp)
