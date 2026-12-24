"""Leitor de minidumps do Windows (.dmp) sem dependencias. So leitura.

Da: excecao, registos, modulos carregados, pilha de chamadas (desenrolada com .pdata quando temos o
ficheiro do modulo; senao por varrimento verificado) e leitura de memoria guardada no dump.
"""
import os
import struct

EXC = {0xC0000005: 'violacao de acesso', 0xC000041D: 'excecao num callback', 0xC0000409: 'pilha corrompida (fail fast)',
       0xC00000FD: 'estouro da pilha', 0xC0000094: 'divisao por zero', 0xC000001D: 'instrucao ilegal',
       0x80000003: 'breakpoint', 0xE06D7363: 'excecao C++', 0xC0000374: 'heap corrompida'}
REGS = ['rax', 'rcx', 'rdx', 'rbx', 'rsp', 'rbp', 'rsi', 'rdi', 'r8', 'r9', 'r10', 'r11', 'r12', 'r13', 'r14', 'r15']


class Dump:
    def __init__(self, path):
        self.path = path
        self.f = open(path, 'rb')
        self.size = os.path.getsize(path)
        h = self._rd(0, 32)
        if h[:4] != b'MDMP':
            raise ValueError('nao e um minidump: %s' % path)
        _, _, nstreams, dir_rva, _, self.timestamp, self.flags = struct.unpack('<IIIIIIQ', h)
        self.streams = {}
        for i in range(nstreams):
            t, sz, rva = struct.unpack('<III', self._rd(dir_rva + 12 * i, 12))
            self.streams[t] = (rva, sz)
        self.modules = self._modules()
        self.mem = self._memory()          # lista ordenada (inicio, tamanho, offset no ficheiro)
        self.threads = self._threads()
        self.exc = self._exception()

    def _rd(self, off, n):
        self.f.seek(off)
        return self.f.read(n)

    def _str(self, rva):
        n = struct.unpack('<I', self._rd(rva, 4))[0]
        return self._rd(rva + 4, n).decode('utf-16le', 'replace')

    def _modules(self):
        out = []
        if 4 not in self.streams:
            return out
        rva, _ = self.streams[4]
        n = struct.unpack('<I', self._rd(rva, 4))[0]
        for i in range(n):
            d = self._rd(rva + 4 + 108 * i, 108)
            base, size, chk, ts, name_rva = struct.unpack_from('<QIIII', d, 0)
            ver = struct.unpack_from('<13I', d, 24)
            out.append({'base': base, 'size': size, 'timestamp': ts, 'path': self._str(name_rva),
                        'version': '%d.%d.%d.%d' % (ver[2] >> 16, ver[2] & 0xffff, ver[3] >> 16, ver[3] & 0xffff)})
        for m in out:
            m['name'] = m['path'].replace('/', '\\').split('\\')[-1]
        out.sort(key=lambda m: m['base'])
        return out

    def _memory(self):
        out = []
        if 9 in self.streams:
            rva, _ = self.streams[9]
            n, base = struct.unpack('<QQ', self._rd(rva, 16))
            blob = self._rd(rva + 16, 16 * n)
            off = base
            for i in range(n):
                start, sz = struct.unpack_from('<QQ', blob, 16 * i)
                out.append((start, sz, off))
                off += sz
        if 5 in self.streams:
            rva, _ = self.streams[5]
            n = struct.unpack('<I', self._rd(rva, 4))[0]
            blob = self._rd(rva + 4, 16 * n)
            for i in range(n):
                start, sz, off = struct.unpack_from('<QII', blob, 16 * i)
                out.append((start, sz, off))
        out.sort()
        return out

    def _threads(self):
        out = []
        if 3 not in self.streams:
            return out
        rva, _ = self.streams[3]
        n = struct.unpack('<I', self._rd(rva, 4))[0]
        for i in range(n):
            tid, _, _, _, teb, sstart, ssz, srva, csz, crva = struct.unpack('<IIIIQQIIII', self._rd(rva + 4 + 48 * i, 48))
            out.append({'tid': tid, 'teb': teb, 'stack_start': sstart, 'stack_size': ssz, 'stack_off': srva,
                        'ctx_off': crva, 'ctx_size': csz})
        return out

    def _context(self, off, size):
        c = self._rd(off, max(size, 0x100))
        r = dict(zip(REGS, struct.unpack_from('<16Q', c, 0x78)))
        r['rip'] = struct.unpack_from('<Q', c, 0xf8)[0]
        r['eflags'] = struct.unpack_from('<I', c, 0x44)[0]
        return r

    def _exception(self):
        if 6 not in self.streams:
            return None
        rva, _ = self.streams[6]
        d = self._rd(rva, 168)
        tid = struct.unpack_from('<I', d, 0)[0]
        code, flags, rec, addr, nparams = struct.unpack_from('<IIQQI', d, 8)
        params = struct.unpack_from('<15Q', d, 40)[:min(nparams, 15)]
        csz, crva = struct.unpack_from('<II', d, 160)
        e = {'tid': tid, 'code': code, 'name': EXC.get(code, ''), 'address': addr, 'params': list(params),
             'regs': self._context(crva, csz)}
        if code == 0xC0000005 and len(params) >= 2:
            e['access'] = {0: 'leitura', 1: 'escrita', 8: 'execucao'}.get(params[0], '?')
            e['bad_address'] = params[1]
        return e

    # ---- memoria
    def read(self, addr, n):
        """Bytes guardados no dump, ou b'' se essa memoria nao foi guardada."""
        import bisect
        i = bisect.bisect_right(self.mem, (addr, 1 << 62, 0)) - 1
        if i < 0:
            return b''
        start, sz, off = self.mem[i]
        if not (start <= addr < start + sz):
            return b''
        return self._rd(off + addr - start, min(n, start + sz - addr))

    def u64(self, addr):
        b = self.read(addr, 8)
        return struct.unpack('<Q', b)[0] if len(b) == 8 else None

    def module_of(self, addr):
        for m in self.modules:
            if m['base'] <= addr < m['base'] + m['size']:
                return m
        return None

    def fmt(self, addr):
        m = self.module_of(addr)
        return '%s+0x%x' % (m['name'], addr - m['base']) if m else '0x%x' % addr

    def search(self, pat, limit=8):
        """Procura bytes na memoria guardada no dump. Devolve lista de (endereco, contexto)."""
        import bisect
        import mmap
        out = []
        offs = sorted((off, start, sz) for start, sz, off in self.mem)
        keys = [o[0] for o in offs]
        with open(self.path, 'rb') as f:
            mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            i = mm.find(pat)
            while i >= 0 and len(out) < limit:
                k = bisect.bisect_right(keys, i) - 1
                if k >= 0 and offs[k][0] <= i < offs[k][0] + offs[k][2]:
                    lo = max(offs[k][0], i - 96)
                    hi = min(offs[k][0] + offs[k][2], i + len(pat) + 96)
                    out.append((offs[k][1] + i - offs[k][0], i - lo, bytes(mm[lo:hi])))
                i = mm.find(pat, i + 1)
            mm.close()
        return out

    def memory_total(self):
        return sum(s for _, s, _ in self.mem)


# ---------------------------------------------------------------- desenrolar a pilha (x64)
def _unwind_frame(pe, func, rip_rva, regs, read_u64):
    """Aplica o UNWIND_INFO de uma funcao. regs e alterado; devolve o endereco de retorno ou None."""
    begin, end, uw = func
    depth = 0
    while depth < 8:
        hdr = pe.read(uw, 4)
        if len(hdr) < 4:
            return None
        ver_flags, prolog, ncodes, frame = struct.unpack('<BBBB', hdr)
        flags = ver_flags >> 3
        codes = pe.read(uw + 4, 2 * ncodes)
        in_prolog = depth == 0 and rip_rva - begin < prolog
        freg, foff = frame & 0xf, (frame >> 4) * 16
        i = 0
        while i < ncodes:
            off, b = codes[2 * i], codes[2 * i + 1]
            op, info = b & 0xf, b >> 4
            skip = in_prolog and off > rip_rva - begin
            if op == 0:                                     # PUSH_NONVOL
                if not skip:
                    v = read_u64(regs['rsp'])
                    if v is None:
                        return None
                    regs[REGS[info]] = v
                    regs['rsp'] += 8
                i += 1
            elif op == 1:                                   # ALLOC_LARGE
                if info == 0:
                    sz = struct.unpack_from('<H', codes, 2 * i + 2)[0] * 8
                    i += 2
                else:
                    sz = struct.unpack_from('<I', codes, 2 * i + 2)[0]
                    i += 3
                if not skip:
                    regs['rsp'] += sz
            elif op == 2:                                   # ALLOC_SMALL
                if not skip:
                    regs['rsp'] += info * 8 + 8
                i += 1
            elif op == 3:                                   # SET_FPREG
                if not skip:
                    regs['rsp'] = regs[REGS[freg]] - foff
                i += 1
            elif op == 4:                                   # SAVE_NONVOL
                if not skip:
                    v = read_u64(regs['rsp'] + struct.unpack_from('<H', codes, 2 * i + 2)[0] * 8)
                    if v is not None:
                        regs[REGS[info]] = v
                i += 2
            elif op == 5:                                   # SAVE_NONVOL_FAR
                if not skip:
                    v = read_u64(regs['rsp'] + struct.unpack_from('<I', codes, 2 * i + 2)[0])
                    if v is not None:
                        regs[REGS[info]] = v
                i += 3
            elif op == 8:                                   # SAVE_XMM128
                i += 2
            elif op == 9:                                   # SAVE_XMM128_FAR
                i += 3
            elif op == 10:                                  # PUSH_MACHFRAME
                if not skip:
                    regs['rsp'] += 8 if info else 0
                    rip = read_u64(regs['rsp'])
                    rsp = read_u64(regs['rsp'] + 24)
                    if rip is None or rsp is None:
                        return None
                    regs['rsp'] = rsp
                    return rip
                i += 1
            else:                                           # 6/7 (epilogo v2) e desconhecidos
                i += 1
        if flags & 4:                                       # CHAININFO
            o = uw + 4 + 2 * ((ncodes + 1) & ~1)
            c = pe.read(o, 12)
            if len(c) < 12:
                return None
            _, _, uw = struct.unpack('<III', c)
            depth += 1
            continue
        break
    ret = read_u64(regs['rsp'])
    if ret is None:
        return None
    regs['rsp'] += 8
    return ret


def _is_call_before(pe, rva):
    """A instrucao antes de rva e um CALL? (valida um endereco de retorno encontrado na pilha)"""
    b = pe.read(rva - 7, 7)
    if len(b) < 7:
        return False
    if b[2] == 0xE8:
        return True
    if b[5] == 0xFF and (b[6] >> 3) & 7 == 2:                               # call reg / [reg]
        return True
    if b[4] == 0xFF and (b[5] >> 3) & 7 == 2 and (b[5] >> 6) in (0, 1):     # call [reg+d8] / sib
        return True
    if b[3] == 0xFF and (b[4] >> 3) & 7 == 2:
        return True
    if b[1] == 0xFF and (b[2] >> 3) & 7 == 2:                               # call [rip+d32] / [reg+d32]
        return True
    if b[0] == 0xFF and (b[1] >> 3) & 7 == 2:
        return True
    if b[4] == 0x41 and b[5] == 0xFF:
        return True
    return False


def stack_trace(dump, images, max_frames=48):
    """images: {nome_do_modulo_minusculas: PE}. Devolve lista de frames:
    {'addr', 'mod', 'off', 'how': 'crash'|'unwind'|'scan'|'scan?'}"""
    e = dump.exc
    if not e:
        return []
    regs = dict(e['regs'])
    frames = []
    rip = regs['rip']
    how = 'crash'
    funcs_cache = {}

    def pe_for(addr):
        m = dump.module_of(addr)
        if not m:
            return None, None
        return m, images.get(m['name'].lower())

    def find_func(pe, rva):
        key = pe.path
        if key not in funcs_cache:
            fn = pe.functions()
            funcs_cache[key] = (fn, [f[0] for f in fn])
        fn, starts = funcs_cache[key]
        import bisect
        i = bisect.bisect_right(starts, rva) - 1
        if i >= 0 and rva < fn[i][1]:
            return fn[i]
        return None

    thr = next((t for t in dump.threads if t['tid'] == e['tid']), None)
    stack_top = (thr['stack_start'] + thr['stack_size']) if thr else regs['rsp'] + 0x8000
    while len(frames) < max_frames:
        m, pe = pe_for(rip)
        frames.append({'addr': rip, 'mod': m['name'] if m else None, 'off': rip - m['base'] if m else None,
                       'how': how, 'rsp': regs['rsp']})
        nxt = None
        if pe is not None:
            rva = rip - m['base']
            f = find_func(pe, rva)
            if f:
                nxt = _unwind_frame(pe, f, rva, regs, dump.u64)
            else:                                   # funcao folha sem .pdata: o retorno esta em [rsp]
                nxt = dump.u64(regs['rsp'])
                regs['rsp'] += 8
            how = 'unwind'
        if nxt is None or dump.module_of(nxt) is None:
            # varrimento: proximo valor da pilha que aponta para logo depois de um CALL
            sp = regs['rsp'] & ~7
            found = None
            while sp < stack_top:
                v = dump.u64(sp)
                if v is None:
                    break
                mm, pp = pe_for(v)
                if mm is not None:
                    if pp is not None:
                        if _is_call_before(pp, v - mm['base']):
                            found = (v, 'scan')
                    else:
                        found = (v, 'scan?')
                    if found:
                        regs['rsp'] = sp + 8
                        break
                sp += 8
            if not found:
                break
            nxt, how = found
        if nxt == rip and how == 'unwind':
            break
        rip = nxt
    return frames


def stack_strings(dump, nslots=768, minlen=6, images=None):
    """Textos apontados por valores na pilha da thread que crashou (pistas: ficheiro, evento, modulo).
    Os dumps normais nao guardam a heap nem as zonas so de leitura dos modulos; essas ultimas leem-se
    do proprio ficheiro do modulo quando o temos (images)."""
    e = dump.exc
    if not e:
        return []
    images = images or {}

    def rd(addr, n):
        b = dump.read(addr, n)
        if b:
            return b
        m = dump.module_of(addr)
        if m:
            pe = images.get(m['name'].lower())
            if pe is not None:
                try:
                    return bytes(pe.read(addr - m['base'], n))
                except Exception:
                    return b''
        return b''

    sp = e['regs']['rsp'] & ~7
    seen, out = set(), []
    for i in range(nslots):
        v = dump.u64(sp + 8 * i)
        if v is None:
            break
        if v < 0x10000 or v in seen:
            continue
        seen.add(v)
        b = rd(v, 96)
        if len(b) < minlen:
            continue
        j = 0
        while j < len(b) and 0x20 <= b[j] < 0x7f:
            j += 1
        if j >= minlen and (j == len(b) or b[j] == 0):
            t = b[:j].decode('ascii')
            if len(set(t)) > 3:
                out.append((8 * i, v, t))
            continue
        j = 0
        while j + 1 < len(b) and 0x20 <= b[j] < 0x7f and b[j + 1] == 0:
            j += 2
        if j >= 2 * minlen:
            out.append((8 * i, v, b[:j].decode('utf-16le')))
    return out
