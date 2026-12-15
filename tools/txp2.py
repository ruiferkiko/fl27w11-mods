"""Parser for the Konami TXP2 container used by PES 2021 / FL27 menu .bin files (header tables only)."""
import struct
class Entry: pass
def cstr(d, off):
    e = d.index(b'\0', off); return d[off:e].decode('latin1')
def pman(d, base, off):
    if off == 0: return []
    o = base + off
    magic, zero, f1, f2, n, f3, dataoff = struct.unpack('>4sIIIIII', d[o:o+28])
    assert magic in (b'PMAN', b'NAMP'), (magic, hex(o))
    names = [None]*n
    for i in range(n):
        e = base + dataoff + 12*i
        crc, no, noff = struct.unpack('>III', d[e:e+12])
        names[no] = cstr(d, base+noff)
    return names
def parse(d):
    base = d.find(b'TXP2'); assert base >= 0
    u = lambda o, n=1: struct.unpack('>%dI' % n, d[base+o:base+o+4*n])
    R = Entry(); R.base = base
    R.length = u(12)[0]; R.header_len = u(16)[0]; R.mask = u(20)[0]
    h = 24; m = R.mask
    R.textures=[]; R.tex_names=[]; R.regions=[]; R.region_names=[]; R.swfs=[]; R.swf_names=[]; R.shapes=[]; R.shape_names=[]; R.notes={}
    if m & 0x01:
        n, off = u(h, 2); h += 8; R.tex_table = (n, off)
        for k in range(n):
            e = base+off+12*k; no, sz, o2 = struct.unpack('>III', d[e:e+12])
            t = Entry(); t.index=k; t.entry=e; t.name=cstr(d, base+no); t.size=sz; t.off=base+o2
            t.ulen, t.clen = struct.unpack('>II', d[t.off:t.off+8]); R.textures.append(t)
    if m & 0x02:
        off = u(h)[0]; h += 4; R.tex_names = pman(d, base, off); R.notes['pman_tex']=off
    if m & 0x08:
        n, off = u(h, 2); h += 8; R.region_table = (n, off)
        for k in range(n):
            e = base+off+10*k; tn, l, t_, r, b = struct.unpack('>HHHHH', d[e:e+10])
            g = Entry(); g.index=k; g.entry=e; g.tex=tn; g.box=(l/2, t_/2, r/2, b/2); g.raw=(l,t_,r,b); R.regions.append(g)
    if m & 0x10:
        off = u(h)[0]; h += 4; R.region_names = pman(d, base, off); R.notes['pman_regions']=off
        for g, nm in zip(R.regions, R.region_names): g.name = nm
    if m & 0x40:
        n, off = u(h, 2); h += 8; R.notes['x40']=(n, off)
    if m & 0x80:
        off = u(h)[0]; h += 4; R.notes['pman_x80']=off; R.x80_names = pman(d, base, off)
    if m & 0x100:
        n, off = u(h, 2); h += 8; R.notes['x100']=(n, off)
    if m & 0x200:
        off = u(h)[0]; h += 4; R.notes['pman_x200']=off; R.x200_names = pman(d, base, off)
    if m & 0x400:
        off = u(h)[0]; h += 4; R.notes['x400']=off
    if m & 0x800:
        n, off = u(h, 2); h += 8; R.swf_table = (n, off)
        for k in range(n):
            e = base+off+12*k; no, sz, o2 = struct.unpack('>III', d[e:e+12])
            s = Entry(); s.index=k; s.entry=e; s.name=cstr(d, base+no); s.size=sz; s.off=base+o2; R.swfs.append(s)
    if m & 0x1000:
        off = u(h)[0]; h += 4; R.swf_names = pman(d, base, off); R.notes['pman_swf']=off
    if m & 0x2000:
        n, off = u(h, 2); h += 8; R.shape_table = (n, off)
        for k in range(n):
            e = base+off+12*k; no, sz, o2 = struct.unpack('>III', d[e:e+12])
            s = Entry(); s.index=k; s.entry=e; s.name=cstr(d, base+no); s.size=sz; s.off=base+o2; R.shapes.append(s)
    if m & 0x4000:
        off = u(h)[0]; h += 4; R.shape_names = pman(d, base, off); R.notes['pman_shapes']=off
    if m & 0x8000:
        off = u(h)[0]; h += 4; R.notes['x8000']=off
    if m & 0x10000:
        off = u(h)[0]; h += 4; R.notes['x10000_font']=off
    if m & 0x20000:
        off = u(h)[0]; h += 4; R.notes['x20000']=off
    R.header_end = h
    return R
def summary(d, R, maxn=400):
    print('TXP2 @%#x len %#x header_len %#x mask %#x header parsed to %#x' % (R.base, R.length, R.header_len, R.mask, R.header_end))
    print('notes:', {k:(hex(v) if isinstance(v,int) else tuple(hex(x) for x in v)) for k,v in R.notes.items()})
    print('textures:', [(t.name, hex(t.off), t.size) for t in R.textures])
    print('regions (%d):' % len(R.regions))
    for g in R.regions[:maxn]: print('   %-34s tex %d box %s  entry@%#x' % (getattr(g,'name','?'), g.tex, g.box, g.entry))
    print('swfs (%d):' % len(R.swfs), [(s.name, hex(s.off), s.size) for s in R.swfs][:maxn])
    print('shapes (%d):' % len(R.shapes), [(s.name, hex(s.off), s.size) for s in R.shapes][:maxn])
