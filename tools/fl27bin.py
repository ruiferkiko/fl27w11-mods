"""FL27 / PES 2021 menu .bin helper (Konami 'afp' package with a TXP2 texture table).

   load(path)            -> (data, wesys_head or None)   handles the zlib 'WESYS' wrapper
   wrap(data, head)      -> wrapped bytes (zlib level 9, like the packs do)
   textures(data)        -> (txp2_offset, [texture entries])
   get_raw / to_image    -> decode one texture (ARGB8 or DXT5)
   replace_pixels_same_size(data, tex, argb_bytes)
                         -> put new pixels into an ARGB8 texture that is stored 'all-literal'
                            (flag byte 0xFF + 8 raw bytes). Nothing else in the file moves.
   Checked 2026-11-27: re-packing Touchline's own pixels reproduces its file byte for byte."""
import struct, zlib, ctypes, os, subprocess
import numpy as np

_lib = None
def _load_lib():
    global _lib
    if _lib is not None: return _lib
    here = os.path.dirname(os.path.abspath(__file__))
    home = os.path.expanduser('~/tools')
    for cand in (os.path.join(here, 'liblzss.dll'), os.path.join(home, 'liblzss.dll'), os.path.join(here, 'liblzss.so'), os.path.join(home, 'liblzss.so')):
        if os.path.exists(cand):
            try:
                _lib = ctypes.CDLL(cand); return _lib
            except OSError: pass
    src = os.path.join(here, 'lzss.c'); out = os.path.join(home, 'liblzss.so')
    os.makedirs(home, exist_ok=True)
    subprocess.run(['gcc', '-O2', '-shared', '-fPIC', '-o', out, src], check=True)
    _lib = ctypes.CDLL(out); return _lib

def unwrap(raw):
    if raw[3:8] == b'WESYS':
        csize, usize = struct.unpack('<II', raw[8:16])
        data = zlib.decompress(raw[16:16+csize])
        assert len(data) == usize, (len(data), usize)
        return data, raw[:8]
    return raw, None

def wrap(data, head, level=9):
    z = zlib.compress(data, level)
    return head + struct.pack('<II', len(z), len(data)) + z

def load(path):
    with open(path, 'rb') as f: return unwrap(f.read())

class Tex: pass

def textures(d):
    i = d.find(b'TXP2'); assert i >= 0, 'no TXP2 table'
    n = struct.unpack('>I', d[i+0x18:i+0x1c])[0]
    out = []
    for k in range(n):
        e = i + 0x6c + 12*k
        no, sz, off = struct.unpack('>III', d[e:e+12])
        t = Tex(); t.index = k; t.entry = e
        t.name = d[i+no:d.index(b'\0', i+no)].decode('latin1')
        t.size = sz; t.off = i + off
        t.ulen, t.clen = struct.unpack('>II', d[t.off:t.off+8])
        out.append(t)
    return i, out

def is_all_literal(d, t):
    if t.clen != t.ulen + (t.ulen + 7)//8: return False
    body = np.frombuffer(d, np.uint8, count=t.clen, offset=t.off+8)
    return bool((body[0::9] == 0xFF).all())

def literal_encode(raw):
    a = np.frombuffer(raw, np.uint8); full = len(a)//8
    body = np.empty((full, 9), np.uint8); body[:, 0] = 0xFF; body[:, 1:] = a[:full*8].reshape(full, 8)
    res = body.tobytes(); tail = a[full*8:]
    if len(tail): res += b'\xff' + tail.tobytes()
    return res

import numba
@numba.njit(cache=True)
def _lzss_nb(src, out):
    L = len(src); outlen = len(out); buf = np.zeros(4096, np.uint8); r = 4078; i = 0; o = 0
    while o < outlen and i < L:
        flags = src[i]; i += 1
        for b in range(8):
            if o >= outlen or i >= L: break
            if flags & (1 << b):
                c = src[i]; i += 1; out[o] = c; o += 1; buf[r] = c; r = (r + 1) & 4095
            else:
                if i + 1 >= L: break
                p = src[i] | ((src[i+1] & 0xF0) << 4); n = (src[i+1] & 15) + 3; i += 2
                for k in range(n):
                    if o >= outlen: break
                    c = buf[(p + k) & 4095]; out[o] = c; o += 1; buf[r] = c; r = (r + 1) & 4095
    return o

def lzss_decode(src, ulen):
    a = np.frombuffer(src, np.uint8)
    if len(a) == ulen + (ulen + 7)//8 and (a[0::9] == 0xFF).all():      # all-literal: just drop the flag bytes
        full = ulen//8
        out = a[:full*9].reshape(full, 9)[:, 1:].tobytes() + a[full*9+1:].tobytes()
        return out[:ulen]
    out = np.zeros(ulen, np.uint8); n = _lzss_nb(a, out); assert n == ulen, (n, ulen)
    return out.tobytes()

def get_raw(d, t):
    return lzss_decode(d[t.off+8:t.off+8+t.clen], t.ulen)

def header_info(raw):
    w, h = struct.unpack('>HH', raw[16:20]); return w, h, raw[23]

def to_image(raw):
    from PIL import Image
    import io
    w, h, fmt = header_info(raw); px = raw[64:]
    if fmt == 0x15:
        return Image.frombuffer('RGBA', (w, h), px[:w*h*4], 'raw', 'ARGB', 0, 1)
    bw = (w+3)//4; bh = (h+3)//4; n = bw*bh*16
    data = np.frombuffer(px[:n], np.uint8).reshape(-1, 2)[:, ::-1].reshape(-1).tobytes()
    hdr = b'DDS ' + struct.pack('<7I', 124, 0x1|0x2|0x4|0x1000|0x80000, h, w, n, 0, 1) + b'\0'*44 + struct.pack('<2I', 32, 4) + b'DXT5' + b'\0'*20 + struct.pack('<I', 0x1000) + b'\0'*16
    im = Image.open(io.BytesIO(hdr+data)); im.load(); im = im.convert('RGBA')
    r, g, b, a = im.split()
    return Image.merge('RGBA', (b, g, r, a))

def replace_pixels_same_size(d, t, new_px):
    assert isinstance(d, bytearray)
    assert is_all_literal(d, t), 'texture is not stored all-literal'
    hdr = bytes(d[t.off+8+1:t.off+8+9]) + b''                       # first 8 raw bytes (not used, sanity only)
    raw_hdr = get_raw(d, t)[:64]
    w, h, fmt = header_info(raw_hdr)
    assert fmt == 0x15, 'texture is not ARGB8'
    assert len(new_px) == w*h*4 and t.ulen == 64 + w*h*4, (len(new_px), w, h, t.ulen)
    enc = literal_encode(raw_hdr + bytes(new_px))
    assert len(enc) == t.clen
    d[t.off+8:t.off+8+t.clen] = enc
