import sys, os, fl27bin as B, txp2
from PIL import Image
pk, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True)
d, h = B.load(os.path.join(pk, 'common/menu/licence/licenceTextureAcl.bin')); R = txp2.parse(bytearray(d)); im = B.to_image(B.get_raw(d, R.textures[0]))
b = Image.new('RGBA', im.size, (70, 70, 90, 255)); b.alpha_composite(im); b.resize((1500, 616)).convert('RGB').save(os.path.join(out, 'preview_licenceTextureAcl.png'))
