"""dds_audit.py - find the textures that waste VRAM and disk in a game or mod folder.

Reads only the header of every .dds file under a folder (nothing is changed) and reports:
  format (DXT1/BC1, DXT5/BC3, BC7, uncompressed RGBA ...), size, mip count, bytes in VRAM,
  and how much a block-compressed copy would take (BC1 for opaque, BC7 for alpha/quality).
Uncompressed textures and textures without mipmaps are the usual suspects in mods.

Works for any DirectX-era game that loads .dds (PES 2021 / Football Life, and many others).
Usage:  python dds_audit.py <folder> [--csv out.csv] [--top 30]
License: MIT (part of fl27w11-mods).
"""
import os, sys, struct, csv, argparse

# DXGI_FORMAT -> (name, bits per pixel, block compressed)
DXGI = {
    71: ('BC1', 4, True), 72: ('BC1_SRGB', 4, True), 74: ('BC2', 8, True), 75: ('BC2_SRGB', 8, True),
    77: ('BC3', 8, True), 78: ('BC3_SRGB', 8, True), 80: ('BC4', 4, True), 81: ('BC4_SNORM', 4, True),
    83: ('BC5', 8, True), 84: ('BC5_SNORM', 8, True), 95: ('BC6H_UF16', 8, True), 96: ('BC6H_SF16', 8, True),
    98: ('BC7', 8, True), 99: ('BC7_SRGB', 8, True),
    28: ('RGBA8', 32, False), 29: ('RGBA8_SRGB', 32, False), 87: ('BGRA8', 32, False), 91: ('BGRA8_SRGB', 32, False),
    88: ('BGRX8', 32, False), 10: ('RGBA16F', 64, False), 2: ('RGBA32F', 128, False), 61: ('R8', 8, False),
}
FOURCC = {b'DXT1': ('DXT1/BC1', 4, True), b'DXT2': ('DXT2', 8, True), b'DXT3': ('DXT3/BC2', 8, True),
          b'DXT4': ('DXT4', 8, True), b'DXT5': ('DXT5/BC3', 8, True), b'ATI1': ('BC4', 4, True),
          b'BC4U': ('BC4', 4, True), b'ATI2': ('BC5', 8, True), b'BC5U': ('BC5', 8, True)}

def surface_bytes(w, h, bpp, block, mips, faces=1, depth=1):
    total = 0
    for _ in range(max(mips, 1)):
        if block:
            total += max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * (bpp * 2) * depth
        else:
            total += w * h * bpp // 8 * depth
        w, h, depth = max(1, w // 2), max(1, h // 2), max(1, depth // 2)
    return total * faces

def read_header(path):
    with open(path, 'rb') as f:
        hdr = f.read(148)
    if len(hdr) < 128 or hdr[:4] != b'DDS ':
        return None
    h, w = struct.unpack_from('<II', hdr, 12)
    mips = struct.unpack_from('<I', hdr, 28)[0] or 1
    pf_flags, fourcc, rgbbits = struct.unpack_from('<I4sI', hdr, 80)
    caps2 = struct.unpack_from('<I', hdr, 112)[0]
    faces = 6 if caps2 & 0x200 else 1
    alpha = bool(pf_flags & 0x1)
    if pf_flags & 0x4:  # DDPF_FOURCC
        if fourcc == b'DX10' and len(hdr) >= 148:
            fmt = struct.unpack_from('<I', hdr, 128)[0]
            name, bpp, block = DXGI.get(fmt, ('DXGI_%d' % fmt, 32, False))
            alpha = alpha or name.startswith(('BC2', 'BC3', 'BC7', 'RGBA', 'BGRA'))
        else:
            name, bpp, block = FOURCC.get(fourcc, (fourcc.decode('latin1', 'replace'), 32, False))
            alpha = alpha or fourcc in (b'DXT3', b'DXT5')
    else:
        bpp = rgbbits or 32
        name, block = 'RGB%s%d' % ('A' if alpha else '', bpp), False
    return dict(w=w, h=h, mips=mips, faces=faces, fmt=name, bpp=bpp, block=block, alpha=alpha)

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('folder'); ap.add_argument('--csv'); ap.add_argument('--top', type=int, default=30)
    a = ap.parse_args()
    rows, bad = [], 0
    for root, _, files in os.walk(a.folder):
        for fn in files:
            if not fn.lower().endswith('.dds'):
                continue
            p = os.path.join(root, fn)
            try:
                t = read_header(p)
            except OSError:
                t = None
            if not t:
                bad += 1; continue
            full_mips = max(t['w'], t['h']).bit_length()
            now = surface_bytes(t['w'], t['h'], t['bpp'], t['block'], t['mips'], t['faces'])
            # what a block-compressed copy with a full mip chain would take
            target_bpp = 8 if t['alpha'] else 4
            target = surface_bytes(t['w'], t['h'], target_bpp, True, full_mips, t['faces'])
            saving = max(0, now - target) if not t['block'] else 0
            rows.append(dict(path=os.path.relpath(p, a.folder), fmt=t['fmt'], size='%dx%d' % (t['w'], t['h']),
                             mips=t['mips'], no_mips=t['mips'] == 1 and max(t['w'], t['h']) > 64,
                             vram_mb=round(now / 2**20, 2), bc_mb=round(target / 2**20, 2),
                             saving_mb=round(saving / 2**20, 2)))
    if not rows:
        print('no .dds files found'); return
    tot = sum(r['vram_mb'] for r in rows); sav = sum(r['saving_mb'] for r in rows)
    unc = [r for r in rows if r['saving_mb'] > 0]; nomip = [r for r in rows if r['no_mips']]
    print('%d textures, %.0f MB in VRAM if all loaded (%d unreadable)' % (len(rows), tot, bad))
    print('%d uncompressed: block-compressing them would save about %.0f MB' % (len(unc), sav))
    print('%d without mipmaps (shimmer at distance, no saving from lower mips)' % len(nomip))
    print('\nbiggest savings:')
    for r in sorted(unc, key=lambda r: -r['saving_mb'])[:a.top]:
        print('  %8.2f MB -> %6.2f MB  %-10s %-10s %s' % (r['vram_mb'], r['bc_mb'], r['fmt'], r['size'], r['path']))
    if a.csv:
        with open(a.csv, 'w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
        print('\nfull list:', a.csv)

if __name__ == '__main__':
    main()
