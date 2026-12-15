"""Claude 9 Dec 2026 (rewritten for Windows): rebuild(d, R, {tex_index: new_raw}) -> bytes. new_raw = 64-byte header + pixels.
Textures are stored all-literal (LZSS flag 0xFF per 8 bytes). Following textures are shifted and the table entries (size, offset) fixed."""
import struct
import fl27bin as B
WESYS_HEAD = b'\x00\x10\x01WESYS'

def rebuild(d, R, new):
    d = bytes(d); base = R.base
    ts = sorted(R.textures, key=lambda t: t.off)
    out = bytearray(d[:ts[0].off]); entries = {}
    pos = ts[0].off
    for t in ts:
        if t.index in new:
            raw = new[t.index]; enc = B.literal_encode(raw)
            blob = struct.pack('>II', len(raw), len(enc)) + enc
        else:
            blob = d[t.off:t.off + 8 + t.clen]
        entries[t.index] = (len(blob), pos - base)
        out += blob; pos += len(blob)
    tail_start = ts[-1].off + 8 + ts[-1].clen
    out += d[tail_start:]
    for t in R.textures:
        sz, off = entries[t.index]
        out[t.entry + 4:t.entry + 8] = struct.pack('>I', sz)
        out[t.entry + 8:t.entry + 12] = struct.pack('>I', off)
    # 12 Dec 2026: container header keeps the payload size at 0x0C; a stale value crashes the game
    u1, u8, hdr = struct.unpack_from('<III', out, 0)          # header length varies (48, 64 in pause-menu icons)
    if (u1, u8) == (1, 8): struct.pack_into('<I', out, 12, len(out) - hdr)
    return out
