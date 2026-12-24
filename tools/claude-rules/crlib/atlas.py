"""Atlas: indice estatico de uma imagem PE (exe, sider.dll, DLL de mod) em SQLite.

Dois niveis:
  leve   (segundos, sem capstone): seccoes, funcoes (.pdata), strings, ponteiros, classes RTTI, imports, exports
  xrefs  (1-2 min no exe, precisa de capstone): chamadas e referencias a dados, por funcao. Retomavel.

O indice e derivado: pode apagar-se e refazer-se. A fonte de verdade do conhecimento esta em kb/.
Todos os enderecos na base sao RVA.
"""
import os
import re
import sqlite3
import struct
import sys
import time

from .pe import PE

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

SCHEMA = '''
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS funcs(start INTEGER PRIMARY KEY, end INTEGER, unwind INTEGER);
CREATE TABLE IF NOT EXISTS strings(rva INTEGER PRIMARY KEY, enc TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS ptrs(at INTEGER PRIMARY KEY, target INTEGER);
CREATE TABLE IF NOT EXISTS vt(vtable INTEGER PRIMARY KEY, cls TEXT, off INTEGER);
CREATE TABLE IF NOT EXISTS vfunc(func INTEGER, cls TEXT, slot INTEGER, vtable INTEGER);
CREATE TABLE IF NOT EXISTS imports(dll TEXT, name TEXT, iat INTEGER);
CREATE TABLE IF NOT EXISTS exports(name TEXT, rva INTEGER, ord INTEGER);
CREATE TABLE IF NOT EXISTS calls(func INTEGER, site INTEGER, target INTEGER, kind TEXT);
CREATE TABLE IF NOT EXISTS refs(func INTEGER, site INTEGER, target INTEGER, kind TEXT);
CREATE TABLE IF NOT EXISTS progress(chunk INTEGER PRIMARY KEY);
'''
INDEXES = '''
CREATE INDEX IF NOT EXISTS i_ptr_t ON ptrs(target);
CREATE INDEX IF NOT EXISTS i_vf_f ON vfunc(func);
CREATE INDEX IF NOT EXISTS i_vf_c ON vfunc(cls);
CREATE INDEX IF NOT EXISTS i_imp_n ON imports(name);
CREATE INDEX IF NOT EXISTS i_imp_i ON imports(iat);
'''
XINDEXES = '''
CREATE INDEX IF NOT EXISTS i_c_t ON calls(target);
CREATE INDEX IF NOT EXISTS i_c_f ON calls(func);
CREATE INDEX IF NOT EXISTS i_r_t ON refs(target);
CREATE INDEX IF NOT EXISTS i_r_f ON refs(func);
'''
CHUNK = 3000            # funcoes por bloco de xrefs
BIG = 96 << 20          # seccoes maiores que isto nao sao varridas (blob de protecao do exe)


def get_capstone():
    """capstone instalado ou o que vem em vendor/. Devolve o modulo ou None."""
    try:
        import capstone
        return capstone
    except ImportError:
        pass
    plat = 'win' if os.name == 'nt' else 'linux'
    v = os.path.join(ROOT, 'vendor', plat)
    if os.path.isdir(v) and v not in sys.path:
        sys.path.insert(0, v)
    try:
        import capstone
        return capstone
    except Exception:
        return None


def demangle(raw):
    """'.?AVFoo@bar@@' -> 'bar::Foo' (so o caso simples; modelos ficam como estao)."""
    s = raw
    if s.startswith('.?A') and len(s) > 4:
        s = s[4:]
    if s.endswith('@@'):
        s = s[:-2]
    if '?' in s or '$' in s:
        return s
    return '::'.join(reversed([p for p in s.split('@') if p]))


class Image:
    """Uma imagem PE + o seu indice."""

    def __init__(self, path, datadir, label=None, sha=None):
        self.pe = PE(path)
        self.label = label or os.path.splitext(self.pe.name)[0].lower()
        self.sha = sha or self.pe.sha256()      # sha= so para copias parciais do exe (analise fora do PC)
        self.pe._sha = self.sha
        os.makedirs(datadir, exist_ok=True)
        self.dbpath = os.path.join(datadir, '%s-%s.db' % (self.label, self.sha[:8]))
        self.db = sqlite3.connect(self.dbpath)
        self.db.executescript(SCHEMA)
        self._starts = None

    # ------------------------------------------------------------ construcao
    def meta(self, k, v=None):
        if v is None:
            r = self.db.execute('SELECT v FROM meta WHERE k=?', (k,)).fetchone()
            return r[0] if r else None
        self.db.execute('INSERT OR REPLACE INTO meta VALUES (?,?)', (k, str(v)))
        self.db.commit()

    def data_sections(self):
        return [s for s in self.pe.sections
                if s['rawsize'] and s['rawsize'] < BIG and not s['chars'] & 0x20000000] or \
               [s for s in self.pe.sections if s['rawsize'] and s['rawsize'] < BIG]

    def scan_sections(self):
        """Seccoes onde procurar strings e ponteiros. No exe o codigo esta em .trace e os dados em
        .rdata/.data/.data1; as seccoes do protetor (.impdata, enormes) ficam de fora."""
        out = []
        for s in self.pe.sections:
            if not s['rawsize'] or s['rawsize'] >= BIG:
                continue
            if s['name'] in ('.pdata', '.reloc', '.rsrc'):
                continue
            out.append(s)
        return out

    def code_section(self, fn=None):
        """Seccao do codigo = a que contem a maioria das funcoes de .pdata (no exe e .trace; as flags
        das seccoes do exe nao sao de fiar)."""
        if getattr(self, '_code', None) is None:
            fn = fn if fn is not None else self.pe.functions()
            cnt = {}
            for b, _, _ in fn[::max(1, len(fn) // 2000)]:
                s = self.pe.section_of(b)
                if s:
                    cnt[s['name']] = cnt.get(s['name'], 0) + 1
            name = max(cnt, key=cnt.get) if cnt else None
            self._code = next((s for s in self.pe.sections if s['name'] == name), None) or \
                next((s for s in self.pe.sections if s['chars'] & 0x20000000), None)
        return self._code

    def is_code(self, rva):
        c = self.code_section()
        return bool(c and c['rva'] <= rva < c['rva'] + c['vsize'])

    def build_light(self, log=print):
        pe, db = self.pe, self.db
        t0 = time.time()
        for t in ('funcs', 'strings', 'ptrs', 'vt', 'vfunc', 'imports', 'exports'):
            db.execute('DELETE FROM ' + t)
        fn = pe.functions()
        db.executemany('INSERT OR IGNORE INTO funcs VALUES (?,?,?)', fn)
        imps = pe.imports()
        db.executemany('INSERT INTO imports VALUES (?,?,?)', imps)
        exps = pe.exports()
        db.executemany('INSERT INTO exports VALUES (?,?,?)', exps)
        lo, hi = pe.base, pe.base + pe.size_of_image
        S, P = [], {}
        code = self.code_section(fn)
        for s in self.scan_sections():
            if s is code:
                continue
            blob = pe.mm[s['raw']:s['raw'] + s['rawsize']]
            for m in re.finditer(rb'[\x20-\x7e]{5,}\x00', blob):
                S.append((s['rva'] + m.start(), 'a', m.group()[:-1].decode('ascii')))
            for m in re.finditer(rb'(?:[\x20-\x7e]\x00){5,}\x00\x00', blob):
                if m.start() % 2 == 0:
                    S.append((s['rva'] + m.start(), 'w', m.group()[:-2].decode('utf-16le')))
            n = len(blob) // 8
            for i, v in enumerate(struct.unpack_from('<%dQ' % n, blob, 0)):
                if lo < v < hi:
                    P[s['rva'] + 8 * i] = v - lo
        db.executemany('INSERT OR IGNORE INTO strings VALUES (?,?,?)', S)
        db.executemany('INSERT OR IGNORE INTO ptrs VALUES (?,?)', P.items())
        # ---- RTTI (MSVC x64)
        td = {}
        for s in self.scan_sections():
            blob = pe.mm[s['raw']:s['raw'] + s['rawsize']]
            for m in re.finditer(rb'\.\?A[VU][\x21-\x7e]{1,400}?@@\x00', blob):
                td[s['rva'] + m.start() - 0x10] = demangle(m.group()[:-1].decode('latin1'))
        cols = {}
        if td:
            for s in self.scan_sections():
                if s is code:
                    continue
                blob = pe.mm[s['raw']:s['raw'] + s['rawsize']]
                n = len(blob) // 4
                w = struct.unpack_from('<%dI' % n, blob, 0)
                for i in range(n - 5):
                    if w[i] == 1 and w[i + 5] == s['rva'] + 4 * i and w[i + 3] in td:
                        cols[s['rva'] + 4 * i] = (td[w[i + 3]], w[i + 1])
        by_target = {}
        for at, t in P.items():
            by_target.setdefault(t, []).append(at)
        V, F = [], []
        colptr_at = set()
        for col in cols:
            for at in by_target.get(col, ()):
                colptr_at.add(at)
        for col, (cls, off) in cols.items():
            for at in by_target.get(col, ()):
                vtab = at + 8
                V.append((vtab, cls, off))
                k = 0
                while k < 600:
                    a = vtab + 8 * k
                    t = P.get(a)
                    if t is None or a in colptr_at or not (code and code['rva'] <= t < code['rva'] + code['vsize']):
                        break
                    F.append((t, cls, k, vtab))
                    k += 1
        db.executemany('INSERT OR IGNORE INTO vt VALUES (?,?,?)', V)
        db.executemany('INSERT INTO vfunc VALUES (?,?,?,?)', F)
        db.executescript(INDEXES)
        db.commit()
        d = pe.describe()
        for k in ('name', 'path', 'size', 'sha256', 'base', 'size_of_image', 'built'):
            self.meta(k, d[k])
        self.meta('light', time.strftime('%Y-%m-%d %H:%M:%S'))
        self._starts = None
        log('%s: %d funcoes, %d strings, %d ponteiros, %d classes (%d vtables, %d funcoes virtuais), '
            '%d imports, %d exports [%.1f s]' % (self.label, len(fn), len(S), len(P), len(set(c for c, _ in cols.values())),
                                                 len(V), len(F), len(imps), len(exps), time.time() - t0))

    def build_xrefs(self, budget=150, workers=None, log=print):
        """Chamadas e referencias. Retomavel: corre ate 'budget' segundos e continua na proxima vez."""
        if get_capstone() is None:
            log('capstone em falta: xrefs nao construidos (ver LEIA-ME, pasta vendor).')
            return False
        db = self.db
        # so funcoes da seccao de codigo: as entradas de .pdata do protetor cobrem centenas de MB de dados
        fn = [r for r in db.execute('SELECT start,end FROM funcs ORDER BY start')
              if self.is_code(r[0]) and r[1] - r[0] < 0x400000]
        done = set(r[0] for r in db.execute('SELECT chunk FROM progress'))
        todo = [i for i in range(0, (len(fn) + CHUNK - 1) // CHUNK) if i not in done]
        if not todo:
            if self.meta('xrefs') is None:
                db.executescript(XINDEXES)
                self.meta('xrefs', time.strftime('%Y-%m-%d %H:%M:%S'))
            return True
        import multiprocessing as mp
        workers = workers or max(1, min(4, (os.cpu_count() or 2)))
        t0 = time.time()
        jobs = [(self.pe.path, i, fn[i * CHUNK:(i + 1) * CHUNK]) for i in todo]
        n = 0
        with mp.Pool(workers) as pool:
            for i, C, R in pool.imap_unordered(_xref_chunk, jobs):
                db.executemany('INSERT INTO calls VALUES (?,?,?,?)', C)
                db.executemany('INSERT INTO refs VALUES (?,?,?,?)', R)
                db.execute('INSERT OR IGNORE INTO progress VALUES (?)', (i,))
                db.commit()
                n += 1
                if time.time() - t0 > budget:
                    pool.terminate()
                    break
        left = len(todo) - n
        log('%s: xrefs %d/%d blocos [%.0f s]%s' % (self.label, len(done) + n, len(done) + len(todo), time.time() - t0,
                                                   '' if not left else ' - faltam %d, volta a correr' % left))
        if not left:
            db.executescript(XINDEXES)
            self.meta('xrefs', time.strftime('%Y-%m-%d %H:%M:%S'))
            return True
        return False

    # ------------------------------------------------------------ consultas
    def has_xrefs(self):
        return self.meta('xrefs') is not None

    def func_of(self, rva):
        r = self.db.execute('SELECT start,end FROM funcs WHERE start<=? ORDER BY start DESC LIMIT 1', (rva,)).fetchone()
        return r if r and rva < r[1] else None

    def string_at(self, rva):
        r = self.db.execute('SELECT text FROM strings WHERE rva=?', (rva,)).fetchone()
        return r[0] if r else None

    def classes_of(self, func):
        return self.db.execute('SELECT cls,slot,vtable FROM vfunc WHERE func=?', (func,)).fetchall()

    def import_at(self, rva):
        r = self.db.execute('SELECT dll,name FROM imports WHERE iat=?', (rva,)).fetchone()
        return r

    def fmt(self, rva):
        if self.label in ('exe', 'fl_2027'):
            return '0x%x' % (self.pe.base + rva)
        return '%s+0x%x' % (self.label, rva)

    def disasm(self, rva, count=None, nbytes=None):
        """Lista de (rva, tamanho, mnemonica, operandos). Enderecos nos operandos ja em RVA."""
        cs = get_capstone()
        if cs is None:
            return None
        md = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
        f = self.func_of(rva)
        n = nbytes or ((f[1] - rva) if f and count is None else (count or 40) * 15)
        out = []
        for a, sz, mn, ops in md.disasm_lite(bytes(self.pe.read(rva, n)), rva):
            out.append((a, sz, mn, ops))
            if count and len(out) >= count:
                break
        return out

    def on_boundary(self, rva):
        """(True, insn) se rva e inicio de instrucao; (False, insn_que_o_contem) se aponta para dentro de
        uma (operando: normal em remendos de constantes, errado para ganchos); (None, None) se nao se sabe."""
        f = self.func_of(rva)
        if not f:
            return None, None
        ins = self.disasm(f[0], nbytes=rva - f[0] + 16)
        if ins is None:
            return None, None
        prev = None
        for i in ins:
            if i[0] == rva:
                return True, i
            if i[0] > rva:
                return False, prev
            prev = i
        return None, None

    def operand_field(self, rva, ins):
        """rva aponta para o campo de deslocamento ou de valor imediato da instrucao ins? (remendo
        legitimo de uma constante). None se nao se sabe."""
        cs = get_capstone()
        if cs is None or not ins:
            return None
        md = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
        md.detail = True
        for i in md.disasm(bytes(self.pe.read(ins[0], 16)), ins[0]):
            e = i.encoding if hasattr(i, 'encoding') else i.x86.encoding
            off = rva - ins[0]
            if (e.disp_offset and off == e.disp_offset) or (e.imm_offset and off == e.imm_offset):
                return True
            return False
        return None

    def insn_at(self, rva):
        d = self.disasm(rva, count=1)
        return d[0] if d else None

    def find_bytes(self, pat, limit=50, exec_only=False):
        """Procura bytes exatos nas seccoes uteis. Devolve lista de RVA."""
        out = []
        for s in self.pe.sections:
            if not s['rawsize'] or s['rawsize'] >= BIG:
                continue
            if exec_only and not s['chars'] & 0x20000000:
                continue
            lo, hi = s['raw'], s['raw'] + s['rawsize']
            i = self.pe.mm.find(pat, lo, hi)
            while i >= 0:
                out.append(s['rva'] + i - lo)
                if len(out) >= limit:
                    return out
                i = self.pe.mm.find(pat, i + 1, hi)
        return out


_RIP = re.compile(r'\[rip ([+-]) (0x[0-9a-f]+|\d+)\]')


def _xref_chunk(job):
    path, idx, fns = job
    cs = get_capstone()
    md = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    pe = PE(path)
    C, R = [], []
    for start, end in fns:
        code = bytes(pe.read(start, end - start))
        for a, sz, mn, ops in md.disasm_lite(code, start):
            c0 = mn[0]
            if c0 == 'c' and mn == 'call' or c0 == 'j':
                if ops[:2] == '0x':
                    try:
                        t = int(ops, 16)
                    except ValueError:
                        continue
                    if not 0 <= t < 1 << 40:
                        continue
                    if mn == 'call':
                        C.append((start, a, t, 'call'))
                    elif not (start <= t < end):
                        C.append((start, a, t, 'jmp'))
                elif 'rip' in ops:
                    m = _RIP.search(ops)
                    if m:
                        d = int(m.group(2), 0)
                        C.append((start, a, a + sz + (d if m.group(1) == '+' else -d), 'icall' if mn == 'call' else 'ijmp'))
            elif 'rip' in ops:
                m = _RIP.search(ops)
                if m:
                    d = int(m.group(2), 0)
                    R.append((start, a, a + sz + (d if m.group(1) == '+' else -d), mn))
    return idx, C, R
