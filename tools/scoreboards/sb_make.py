"""Claude 9 Dec 2026 (Windows): build a new scoreboard pack from a real base pack.
usage: python sb_make.py CONFIG.json     (see configs in C:\FL27Tools\scripts\sb_cfg\)
config: base, dst, title, title_box[x0,y0,x1,y1 in base game2dPes tex001], title_rgb[r,g,b] text colour,
        emblem_png, emblem_box, tint[r,g,b] or null (recolour gold-family pixels), navy[r,g,b] optional (black plates)"""
import sys, os, io, json, shutil, struct, numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fl27bin as B, txp2
from namebar import rebuild, WESYS_HEAD
from PIL import Image, ImageDraw, ImageFont
FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'InterDisplay-Bold.otf')
SCALES = (1.0, 0.78, 0.66, 0.5, 1.25, 0.9, 0.58)

def swap16(b): return np.frombuffer(b, np.uint8).reshape(-1, 2)[:, ::-1].tobytes()
def enc(img, fmt):
    img = img.convert('RGBA')
    if fmt == 0x15: return np.asarray(img)[..., [3, 0, 1, 2]].tobytes()
    r, g, b, a = img.split(); buf = io.BytesIO(); Image.merge('RGBA', (b, g, r, a)).save(buf, 'DDS', pixel_format='DXT5')
    return swap16(buf.getvalue()[128:])

def flat(img):
    bg = Image.new('RGBA', img.size, (128, 128, 128, 255)); bg.alpha_composite(img); return np.asarray(bg.convert('L'))

def find(g, tpl, thr):
    spots = []
    for s in SCALES:
        tt = cv2.resize(tpl, (max(8, int(tpl.shape[1] * s)), max(4, int(tpl.shape[0] * s))))
        if tt.shape[0] >= g.shape[0] or tt.shape[1] >= g.shape[1]: continue
        res = cv2.matchTemplate(g, tt, cv2.TM_CCOEFF_NORMED)
        while True:
            _, mv, _, ml = cv2.minMaxLoc(res)
            if mv < thr: break
            x, y = ml; h, w = tt.shape
            if not any(abs(x - a) < w // 2 and abs(y - b) < h // 2 for a, b, _, _ in spots): spots.append((x, y, w, h))
            res[max(0, y - h):y + h, max(0, x - w):x + w] = -1
    return spots

def draw_title(img, box, text, rgb):
    x, y, w, h = box; a = np.asarray(img).copy()
    L = a[y:y + h, max(0, x - 3)].astype(np.float32); R = a[y:y + h, min(a.shape[1] - 1, x + w + 2)].astype(np.float32)
    t = np.linspace(0, 1, w)[None, :, None]
    a[y:y + h, x:x + w] = (L[:, None, :] * (1 - t) + R[:, None, :] * t).astype(np.uint8)   # repaint bar background
    out = Image.fromarray(a, 'RGBA')
    f = None
    for size in range(int(h * 1.3), 6, -1):
        f = ImageFont.truetype(FONT, size); bb = f.getbbox(text)
        if bb[2] - bb[0] <= w * 0.97 and bb[3] - bb[1] <= h * 0.62: break
    bb = f.getbbox(text); m = Image.new('L', (w, h), 0)
    ImageDraw.Draw(m).text(((w - (bb[2] - bb[0])) // 2 - bb[0], (h - (bb[3] - bb[1])) // 2 - bb[1]), text, font=f, fill=255)
    out.paste(Image.new('RGBA', (w, h), tuple(rgb) + (255,)), (x, y), m)
    return out

def put_emblem(img, box, emb):
    x, y, w, h = box; a = np.asarray(img).copy(); a[y:y + h, x:x + w] = 0; out = Image.fromarray(a, 'RGBA')
    e = emb.copy(); sc = min(w * 0.92 / e.width, h * 0.92 / e.height); e = e.resize((max(1, int(e.width * sc)), max(1, int(e.height * sc))), Image.LANCZOS)
    out.alpha_composite(e, (x + (w - e.width) // 2, y + (h - e.height) // 2)); return out

def tint(img, rgb, navy, fam='gold', ref=0.75):
    a = np.asarray(img.convert('RGBA')).astype(np.float32); c = a[..., :3]; mx = c.max(-1); mn = c.min(-1); sat = (mx - mn) / (mx + 1e-3)
    r, g, b = c[..., 0], c[..., 1], c[..., 2]
    if fam == 'red': gold = (sat > 0.6) & (r > g * 2.2) & (r > b * 2.2) & (r > 50)
    elif fam == 'blue': gold = (sat > 0.35) & (b > r * 1.4) & (b >= g) & (b > 50)
    else: gold = (sat > 0.25) & (r >= g) & (g > b) & (r > 60)
    lum = (0.3 * r + 0.59 * g + 0.11 * b) / 255.0; t = np.clip(lum / ref, 0, 1.25)[..., None]
    out = c.copy(); out[gold] = np.clip((np.array(rgb, np.float32) * t)[gold], 0, 255)
    if navy is not None:
        dark = (mx < 40) & ~gold; k = (1 - mx / 40.0)[..., None]; out[dark] = (c * (1 - k) + np.array(navy, np.float32) * k)[dark]
    a[..., :3] = out; return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'RGBA')

def fix_size(out):
    out = bytearray(out)
    u1, u8, hdr = struct.unpack_from('<III', out, 0)
    if (u1, u8) == (1, 8): struct.pack_into('<I', out, 12, len(out) - hdr); assert struct.unpack_from('<I', out, 12)[0] == len(out) - hdr
    return out

def main(cfg):
    base, dst = cfg['base'], cfg['dst']
    if os.path.exists(dst): raise SystemExit('DST exists: ' + dst)
    for root, dirs, files in os.walk(base):
        if 'flag_teams' in root.split(os.sep): continue
        rel = os.path.relpath(root, base); os.makedirs(os.path.join(dst, rel), exist_ok=True)
        for f in files: shutil.copy2(os.path.join(root, f), os.path.join(dst, rel, f))
    d0, _ = B.load(os.path.join(base, 'common/menu/licence/' + cfg.get('ref_bin', 'game2dPes.bin'))); R0 = txp2.parse(bytearray(d0))
    t1 = B.to_image(B.get_raw(d0, R0.textures[cfg.get('ref_tex', 1)])).convert('RGBA')
    tb = cfg.get('title_box'); ttpl = flat(t1.crop(tuple(tb))) if tb else None
    ebs = cfg.get('emblem_boxes') or ([cfg['emblem_box']] if cfg.get('emblem_box') else []); etpls = [flat(t1.crop(tuple(e))) for e in ebs]
    emb = None
    if cfg.get('emblem_png'): emb = Image.open(cfg['emblem_png']).convert('RGBA'); emb = emb.crop(emb.getbbox())
    log = []
    for root, dirs, files in os.walk(dst):
        for f in files:
            if not f.endswith('.bin'): continue
            p = os.path.join(root, f)
            try: d, h = B.load(p); R = txp2.parse(bytearray(d))
            except Exception: continue
            new = {}
            for t in R.textures:
                raw = B.get_raw(d, t); w, hh, fmt = B.header_info(raw[:64])
                if fmt not in (0x15, 0x1a): continue
                img = B.to_image(raw).convert('RGBA'); orig = np.asarray(img).copy(); nt = ne = 0
                if w >= 200:
                    g = flat(img)
                    for (x, y, ww, h2) in (find(g, ttpl, 0.82) if ttpl is not None else []): img = draw_title(img, (x, y, ww, h2), cfg['title'], cfg['title_rgb']); nt += 1
                    for etpl in (etpls if emb is not None else []):
                        g = flat(img)
                        for (x, y, ww, h2) in find(g, etpl, 0.8): img = put_emblem(img, (x, y, ww, h2), emb); ne += 1
                if cfg.get('tint'): img = tint(img, cfg['tint'], cfg.get('navy'), cfg.get('fam', 'gold'), cfg.get('ref', 0.75))
                if np.array_equal(np.asarray(img), orig): continue
                new[t.index] = raw[:64] + enc(img, fmt); log.append((os.path.relpath(p, dst), t.name, nt, ne)); print(log[-1], flush=True)
            if new:
                body = fix_size(rebuild(d, R, new))   # header size must match the final payload (crash of 12 Dec)
                data = B.wrap(bytes(body), WESYS_HEAD, level=6)
                open(p + '.tmp', 'wb').write(data); os.replace(p + '.tmp', p)
    open(os.path.join(dst, '_claude.txt'), 'w').write('Made by Claude 9 Dec 2026 (sb_make.py) from %s: %s\n' % (os.path.basename(base), cfg.get('title', '(emblem only)')))
if __name__ == '__main__': main(json.load(open(sys.argv[1])))
