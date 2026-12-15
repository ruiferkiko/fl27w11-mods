# Claude 12 Dec 2026: check every .bin of a pack: container size header vs real payload, and every texture's size fields vs the real image.
# usage: python sb_validate.py REPORT.txt PACK [PACK...]
import sys, os, glob, struct, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fl27bin as B, txp2
def main(report, packs):
    rows, bad = [], 0
    for pk in packs:
        for p in sorted(glob.glob(os.path.join(pk, '**', '*.bin'), recursive=True)):
            raw = open(p, 'rb').read(); rel = os.path.basename(pk) + '/' + os.path.relpath(p, pk).replace(os.sep, '/')
            def row(item, said, real):
                nonlocal bad
                ok = said == real; bad += not ok; rows.append('%s\t%s\t%s\t%s\t%s' % (rel, item, said, real, 'OK' if ok else 'ERRO'))
            if raw[3:8] == b'WESYS':
                csize, usize = struct.unpack('<II', raw[8:16]); d = zlib.decompress(raw[16:16 + csize])
                row('WESYS comprimido', csize, len(raw) - 16); row('WESYS descomprimido', usize, len(d))
            else: d = raw
            if len(d) >= 16 and struct.unpack_from('<II', d, 0) == (1, 8): row('contentor 0x0C', struct.unpack_from('<I', d, 12)[0], len(d) - struct.unpack_from('<I', d, 8)[0])
            if b'TXP2' not in d: continue
            R = txp2.parse(bytearray(d))
            for t in R.textures:
                px = B.get_raw(d, t); w, h, fmt = B.header_info(px[:64])
                row(t.name + ' entrada', t.size, 8 + t.clen); row(t.name + ' descomprimido', t.ulen, len(px))
                need = {0x15: w * h * 4, 0x1a: ((w + 3) // 4) * ((h + 3) // 4) * 16}.get(fmt)
                if need is not None:   # pixel data may carry mipmaps after level 0
                    row('%s %dx%d pixeis' % (t.name, w, h), need, need if len(px) - 64 >= need else len(px) - 64)
    open(report, 'w', encoding='utf-8').write('ficheiro\titem\tno cabecalho/esperado\treal\tresultado\n' + '\n'.join(rows) + '\n\nTOTAL: %d verificacoes, %d ERRO\n' % (len(rows), bad))
    print('%d checks, %d errors' % (len(rows), bad))
if __name__ == '__main__': main(sys.argv[1], sys.argv[2:])
