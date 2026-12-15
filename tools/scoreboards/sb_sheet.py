import sys, glob, os, fl27bin as B, txp2
from PIL import Image
pk, out = sys.argv[1], sys.argv[2]; tiles = []
for p in sorted(glob.glob(pk + "/common/**/*.bin", recursive=True)):
    if 'matchMenuIcon' in p: continue
    d, h = B.load(p)
    try: R = txp2.parse(bytearray(d))
    except Exception: continue
    for t in R.textures:
        raw = B.get_raw(d, t); w, hh, f = B.header_info(raw[:64])
        if w < 600: continue
        im = B.to_image(raw).convert('RGBA'); bb = im.getbbox()
        if not bb: continue
        im = im.crop(bb); bg = Image.new('RGBA', im.size, (110, 110, 120, 255)); bg.alpha_composite(im); bg.thumbnail((790, 520)); tiles.append(bg)
sheet = Image.new('RGB', (1600, 530 * ((len(tiles) + 1) // 2)), (60, 0, 60))
for i, t in enumerate(tiles): sheet.paste(t.convert('RGB'), ((i % 2) * 800, (i // 2) * 530))
sheet.save(out); print(len(tiles))
