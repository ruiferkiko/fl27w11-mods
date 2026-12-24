"""Leitor PE64 minimo (sem dependencias). So leitura: nunca escreve no ficheiro analisado.

Usado para FL_2027.exe, sider.dll e as DLL dos mods. Trabalha por RVA; VA = base + RVA.
"""
import hashlib
import mmap
import os
import struct


class PE:
    def __init__(self, path):
        self.path = path
        self.name = os.path.basename(path)
        self.fsize = os.path.getsize(path)
        self._f = open(path, 'rb')
        self.mm = mmap.mmap(self._f.fileno(), 0, access=mmap.ACCESS_READ)
        m = self.mm
        if m[:2] != b'MZ':
            raise ValueError('nao e um PE: %s' % path)
        pe = struct.unpack_from('<I', m, 0x3c)[0]
        if m[pe:pe + 4] != b'PE\0\0':
            raise ValueError('cabecalho PE invalido: %s' % path)
        self.machine, nsec, self.timestamp = struct.unpack_from('<HHI', m, pe + 4)
        optsz = struct.unpack_from('<H', m, pe + 20)[0]
        opt = pe + 24
        magic = struct.unpack_from('<H', m, opt)[0]
        self.is64 = magic == 0x20b
        if not self.is64:
            raise ValueError('so PE de 64 bits: %s' % path)
        self.entry = struct.unpack_from('<I', m, opt + 16)[0]
        self.base = struct.unpack_from('<Q', m, opt + 24)[0]
        self.size_of_image = struct.unpack_from('<I', m, opt + 56)[0]
        self.checksum = struct.unpack_from('<I', m, opt + 64)[0]
        ndirs = struct.unpack_from('<I', m, opt + 108)[0]
        self.dirs = [struct.unpack_from('<II', m, opt + 112 + 8 * i) for i in range(min(ndirs, 16))]
        self.sections = []
        o = opt + optsz
        for i in range(nsec):
            nm, vs, va, rs, rp, _, _, _, _, ch = struct.unpack_from('<8sIIIIIIHHI', m, o + 40 * i)
            self.sections.append({'name': nm.rstrip(b'\0').decode('latin1'), 'rva': va, 'vsize': vs,
                                  'raw': rp, 'rawsize': rs, 'chars': ch})
        self._sha = None

    # ---- enderecos
    def sha256(self):
        if self._sha is None:
            h = hashlib.sha256()
            for i in range(0, self.fsize, 1 << 24):
                h.update(self.mm[i:i + (1 << 24)])
            self._sha = h.hexdigest()
        return self._sha

    def section_of(self, rva):
        """Seccao que contem o RVA. Conta a folga ate ao fim da pagina (em memoria existe, a zeros;
        ha mods que poem la codigo)."""
        for s in self.sections:
            if s['rva'] <= rva < s['rva'] + ((max(s['vsize'], s['rawsize']) + 0xfff) & ~0xfff):
                return s
        return None

    def rva2off(self, rva):
        s = self.section_of(rva)
        if s is None:
            return rva if rva < 0x1000 else None      # cabecalhos
        d = rva - s['rva']
        return s['raw'] + d if d < s['rawsize'] else None

    def off2rva(self, off):
        for s in self.sections:
            if s['raw'] <= off < s['raw'] + s['rawsize']:
                return s['rva'] + off - s['raw']
        return off if off < 0x1000 else None

    def read(self, rva, n):
        """Bytes como estariam em memoria logo apos o carregamento: o que esta no ficheiro, e zeros
        na parte da seccao que so existe em memoria."""
        s = self.section_of(rva)
        if s is None:
            return self.mm[rva:min(rva + n, 0x1000)] if rva < 0x1000 else b''
        d = rva - s['rva']
        vend = (max(s['vsize'], s['rawsize']) + 0xfff) & ~0xfff
        n = min(n, vend - d)
        got = self.mm[s['raw'] + d:s['raw'] + min(d + n, s['rawsize'])] if d < s['rawsize'] else b''
        return got + b'\0' * (n - len(got))

    def u32(self, rva):
        b = self.read(rva, 4)
        return struct.unpack('<I', b)[0] if len(b) == 4 else None

    def u64(self, rva):
        b = self.read(rva, 8)
        return struct.unpack('<Q', b)[0] if len(b) == 8 else None

    def cstr(self, rva, maxlen=512):
        b = self.read(rva, maxlen)
        i = b.find(b'\0')
        return (b if i < 0 else b[:i]).decode('latin1')

    def is_exec(self, rva):
        s = self.section_of(rva)
        return bool(s and s['chars'] & 0x20000000)

    def to_rva(self, addr):
        """Aceita VA (>= base) ou RVA."""
        return addr - self.base if addr >= self.base else addr

    def va(self, rva):
        return self.base + rva

    # ---- tabelas
    def functions(self):
        """(inicio, fim, unwind) de .pdata (RUNTIME_FUNCTION)."""
        rva, size = self.dirs[3] if len(self.dirs) > 3 else (0, 0)
        if not rva:
            return []
        blob = self.read(rva, size)
        out = []
        for i in range(0, len(blob) - 11, 12):
            b, e, u = struct.unpack_from('<III', blob, i)
            if b and e > b:
                out.append((b, e, u))
        out.sort()
        return out

    def imports(self):
        """[(dll, nome, rva_da_ranhura_IAT)]"""
        rva, size = self.dirs[1] if len(self.dirs) > 1 else (0, 0)
        out = []
        if not rva:
            return out
        i = 0
        while True:
            d = self.read(rva + 20 * i, 20)
            if len(d) < 20:
                break
            oft, _, _, name, ft = struct.unpack('<IIIII', d)
            if not name and not ft:
                break
            dll = self.cstr(name)
            thunk = oft or ft
            k = 0
            while True:
                v = self.u64(thunk + 8 * k)
                if not v:
                    break
                if v >> 63:
                    nm = '#%d' % (v & 0xffff)
                else:
                    nm = self.cstr((v & 0x7fffffff) + 2)
                out.append((dll, nm, ft + 8 * k))
                k += 1
                if k > 20000:
                    break
            i += 1
            if i > 2000:
                break
        return out

    def exports(self):
        """[(nome, rva, ordinal)]"""
        rva, size = self.dirs[0] if self.dirs else (0, 0)
        out = []
        if not rva:
            return out
        d = self.read(rva, 40)
        if len(d) < 40:
            return out
        base_ord, nfunc, nname, afunc, aname, aord = struct.unpack_from('<IIIIII', d, 16)
        if nfunc > 200000:
            return out
        named = {}
        for i in range(nname):
            nm = self.cstr(self.u32(aname + 4 * i) or 0)
            o = struct.unpack('<H', self.read(aord + 2 * i, 2))[0]
            named[o] = nm
        for i in range(nfunc):
            f = self.u32(afunc + 4 * i)
            if f:
                out.append((named.get(i, '#%d' % (base_ord + i)), f, base_ord + i))
        return out

    def describe(self):
        import time
        return {'name': self.name, 'path': self.path, 'size': self.fsize, 'sha256': self.sha256(),
                'base': self.base, 'size_of_image': self.size_of_image, 'entry': self.entry,
                'timestamp': self.timestamp,
                'built': time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(self.timestamp)),
                'sections': self.sections}
