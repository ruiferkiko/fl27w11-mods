import sys, os, fl27bin as B, txp2
from PIL import Image
pk, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True)
def tex(rel, i):
    d, h = B.load(os.path.join(pk, rel)); R = txp2.parse(bytearray(d)); return B.to_image(B.get_raw(d, R.textures[i]))
def flat(im, bgc=(70, 70, 90)):
    b = Image.new('RGBA', im.size, bgc + (255,)); b.alpha_composite(im); return b
a = flat(tex('common/menu/licence/game2dPes.bin', 1)).crop((0, 0, 2500, 900)); a.resize((1250, 450)).save(os.path.join(out, 'preview_game2dPes.png'))
l = flat(tex('common/menu/licence/licenceTexturePes.bin', 0)); l.crop((0, 0, 2000, 1100)).resize((1000, 550)).save(os.path.join(out, 'preview_licence.png'))
