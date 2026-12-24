#!/usr/bin/env python3
"""Claude Rules - bancada de analise do FL27 (exe, Sider, modulos, crashes, logs).

So leitura por omissao: nenhum comando altera o jogo. O unico comando que produz algo instalavel
(patch emit) escreve para a pasta staging da propria ferramenta.

  python cr.py status
  python cr.py atlas build [--xrefs] [--image exe|sider|CAMINHO]
  python cr.py where 0x14044d59f            o que e este endereco (funcao, classe, instrucao, quem la mexe)
  python cr.py dis 0x14044d59e -n 12        desmontar
  python cr.py str "texto" [--refs]         procurar textos do exe e quem os usa
  python cr.py cls Nome                     classes (RTTI) e as suas funcoes virtuais
  python cr.py callers 0x140a43c80          quem chama esta funcao
  python cr.py refs 0x14252f2f0             quem le/escreve este endereco de dados
  python cr.py iat MoveFileExW              onde esta um import e quem o usa
  python cr.py find "48 8b c4 ?? 57"        procurar bytes (?? = qualquer)
  python cr.py mods scan                    mapa de ganchos de todos os modulos + relatorio
  python cr.py mods show NOME               ficha de um modulo
  python cr.py chain set_teams              ordem dos handlers de um evento
  python cr.py dump FICHEIRO.dmp            analisar um crash
  python cr.py log ingest [sider.log]       guardar e resumir uma sessao (antes de o Sider a apagar)
  python cr.py log mod NOME                 historial de um modulo nos logs guardados
  python cr.py snap take [-m "nota"] | snap diff [A B]
  python cr.py patch check|emit FICHEIRO.json
  python cr.py sym add ADDR NOME [...] | sym list [FILTRO]
  python cr.py note add ASSUNTO "texto" | note list [FILTRO]
  python cr.py live status                  a sonda esta a correr? FPS, jogo em curso, caixa negra
  python cr.py live r 0x14252f2f0 8         ler memoria do jogo a correr
  python cr.py live t f32 0x1436f3dc8 0x10  seguir ponteiros e ler um valor com tipo
  python cr.py live whois 0x7ff9a7120000    a que DLL pertence um endereco
  python cr.py live watch NOME u32 ADDR 1   vigiar um valor (regista cada mudanca);  live watches NOME
  python cr.py live frames 20 [NOME]        medir tempos de frame durante 20 s
  python cr.py live rec [N] [TEXTO]         gravador: ultimas linhas de live/rec.log (vigias "rec" de live/auto.txt)
  python cr.py report                       relatorio geral do estado
"""
import argparse
import gzip
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from crlib import pe as pemod            # noqa: E402
from crlib import atlas, dump as dumpmod, hookmap, kb as kbmod, logs, luascan, patch, report   # noqa: E402

VERSION = '0.1.0'
EXE_NAME = 'FL_2027.exe'
DEFAULT_GAME = [os.path.expanduser('~/mnt/SP Football Life 2027'),
                r'C:\Program Files (x86)\SP Football Life 2027']


class Ctx:
    def __init__(self, args):
        self.home = os.environ.get('CR_HOME') or HERE
        self.cfg = {}
        p = os.path.join(self.home, 'cr.json')
        if os.path.exists(p):
            with open(p, encoding='utf-8') as f:
                self.cfg = json.load(f)
        self.data = os.environ.get('CR_DATA') or os.path.join(self.home, 'data')   # CR_DATA: construir o indice num disco local
        self.reports = os.path.join(self.home, 'reports')
        self.staging = os.path.join(self.home, 'staging')
        for d in (self.data, self.reports):
            os.makedirs(d, exist_ok=True)
        self.kb = kbmod.KB(self.home)
        cands = ([args.game] if getattr(args, 'game', None) else []) + \
                ([os.environ['CR_GAME']] if os.environ.get('CR_GAME') else []) + \
                [os.path.expanduser(g) for g in self.cfg.get('game', [])] + DEFAULT_GAME
        self.game = next((g for g in cands if os.path.isdir(g)), None)
        self._img = {}

    # ---- caminhos do jogo
    @property
    def addons(self):
        if not self.game:
            return None
        p = os.path.join(self.game, 'SiderAddons')
        return p if os.path.isdir(p) else self.game

    @property
    def modules_dir(self):
        return os.path.join(self.addons, 'modules') if self.addons else None

    @property
    def ini(self):
        return os.path.join(self.addons, 'sider.ini') if self.addons else None

    def need_game(self):
        if not self.game:
            sys.exit('Pasta do jogo nao encontrada. Usa --game CAMINHO ou poe "game" no cr.json.')

    # ---- imagens
    def image(self, which='exe', build=True):
        if which in self._img:
            return self._img[which]
        if which == 'exe':
            self.need_game()
            path = self.cfg.get('exe') or os.path.join(self.game, EXE_NAME)
            sha = os.environ.get('CR_EXE_SHA') or self.cfg.get('exe_sha256_override')
            cached = self._cached_sha(path) if not sha else sha
            img = atlas.Image(path, self.data, label='exe', sha=cached)
            self._remember_sha(path, img.sha)
        elif which == 'sider':
            self.need_game()
            img = atlas.Image(os.path.join(self.addons, 'sider.dll'), self.data, label='sider')
        else:
            img = atlas.Image(which, self.data)
        if build and img.meta('light') is None:
            print('(a indexar %s pela primeira vez...)' % img.pe.name, file=sys.stderr)
            img.build_light(log=lambda s: print(s, file=sys.stderr))
        self._img[which] = img
        return img

    def _sha_cache_path(self):
        return os.path.join(self.data, 'sha-cache.json')

    def _cached_sha(self, path):
        """O exe tem 461 MB: o SHA-256 so se recalcula quando o tamanho ou a data mudam."""
        try:
            st = os.stat(path)
            with open(self._sha_cache_path(), encoding='utf-8') as f:
                c = json.load(f)
            e = c.get(os.path.abspath(path))
            if e and e['size'] == st.st_size and e['mtime'] == int(st.st_mtime):
                return e['sha']
        except (OSError, ValueError):
            pass
        return None

    def _remember_sha(self, path, sha):
        try:
            st = os.stat(path)
            c = {}
            if os.path.exists(self._sha_cache_path()):
                with open(self._sha_cache_path(), encoding='utf-8') as f:
                    c = json.load(f)
            c[os.path.abspath(path)] = {'size': st.st_size, 'mtime': int(st.st_mtime), 'sha': sha}
            with open(self._sha_cache_path(), 'w', encoding='utf-8') as f:
                json.dump(c, f)
        except OSError:
            pass

    def hookmap(self):
        return self.kb.load('hookmap', 'latest')

    def write_report(self, name, text):
        p = os.path.join(self.reports, name)
        with open(p, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        return p


# ------------------------------------------------------------------ utilitarios
def parse_addr(img, s):
    """Aceita VA (0x14...), RVA (0x44d59f) ou modulo+0xNN."""
    s = s.strip().lower()
    if '+' in s:
        s = s.split('+', 1)[1]
    v = int(s, 16) if s.startswith('0x') or re.search(r'[a-f]', s) else int(s, 0)
    return v - img.pe.base if v >= img.pe.base else v


def sym_names(c, img, rva):
    return [s['name'] for s in c.kb.symbols_at(img.label, rva)]


def describe(c, img, rva, hm=None, deep=True):
    """Linhas de texto com tudo o que se sabe sobre um endereco."""
    L = []
    sec = img.pe.section_of(rva)
    L.append('%s  (RVA 0x%x, seccao %s)' % (img.fmt(rva), rva, sec['name'] if sec else '?'))
    for s in c.kb.symbols_at(img.label, rva):
        L.append('  nome nosso: %s [%s; %s] %s' % (s['name'], s['how'], s['source'], s['note']))
    if img.is_code(rva):
        f = img.func_of(rva)
        if not f:
            L.append('  codigo fora de qualquer funcao conhecida')
            return L
        names = sym_names(c, img, f[0])
        L.append('  funcao %s..%s (%d bytes), +0x%x%s' % (img.fmt(f[0]), img.fmt(f[1]), f[1] - f[0], rva - f[0],
                                                           ('  = ' + ', '.join(names)) if names else ''))
        for cls, slot, vt in img.classes_of(f[0])[:4]:
            L.append('  metodo virtual: %s [slot %d da vtable %s]' % (cls, slot, img.fmt(vt)))
        b, ins = img.on_boundary(rva)
        if ins:
            if b:
                L.append('  instrucao: %s %s' % (ins[2], ins[3]))
            else:
                L.append('  ATENCAO: aponta para DENTRO da instrucao em %s: %s %s' % (img.fmt(ins[0]), ins[2], ins[3]))
        if deep and img.has_xrefs():
            n = img.db.execute('SELECT COUNT(*) FROM calls WHERE target=?', (f[0],)).fetchone()[0]
            L.append('  chamada por %d sitios' % n)
            strs = img.db.execute('SELECT DISTINCT s.text FROM refs r JOIN strings s ON s.rva=r.target WHERE r.func=? LIMIT 8',
                                  (f[0],)).fetchall()
            if strs:
                L.append('  textos usados: ' + ' | '.join(repr(t[0][:50]) for t in strs))
    else:
        s = img.string_at(rva)
        imp = img.import_at(rva)
        vt = img.db.execute('SELECT cls FROM vt WHERE vtable=?', (rva,)).fetchone()
        if s is not None:
            L.append('  texto: %r' % s[:120])
        if imp:
            L.append('  import: %s!%s' % imp)
        if vt:
            L.append('  vtable de %s' % vt[0])
        p = img.db.execute('SELECT target FROM ptrs WHERE at=?', (rva,)).fetchone()
        if p:
            L.append('  contem ponteiro para %s' % img.fmt(p[0]))
        raw = bytes(img.pe.read(rva, 16))
        if raw:
            L.append('  bytes no ficheiro: %s' % raw.hex(' '))
        if deep and img.has_xrefs():
            rows = img.db.execute('SELECT kind, COUNT(*) FROM refs WHERE target=? GROUP BY kind', (rva,)).fetchall()
            rows += img.db.execute('SELECT kind, COUNT(*) FROM calls WHERE target=? GROUP BY kind', (rva,)).fetchall()
            L.append('  referencias no codigo: ' + (', '.join('%s x%d' % r for r in rows) if rows else 'nenhuma'))
    if hm and img.label == 'exe':
        f = img.func_of(rva) if img.is_code(rva) else None
        for rel, rec in sorted(hm['modules'].items()):
            for s in rec['sites']:
                hit = s['rva'] == rva or (f and f[0] <= s['rva'] < f[1])
                if hit:
                    act = rec.get('ini') and rec['ini']['active']
                    L.append('  %s `%s` L%d %s: %s' % ('mod' if not s['comment'] else 'doc', rel, s['line'],
                                                       '' if act else '(inativo)', s['ctx'][:110]))
    return L


def fmt_ops(img, mn, ops):
    """Destinos de saltos e chamadas (RVA na desmontagem) passam a endereco do jogo."""
    if mn and mn[0] in 'cj' and ops.startswith('0x'):
        try:
            return img.fmt(int(ops, 16))
        except ValueError:
            pass
    return ops


def annotate_insn(c, img, a, sz, mn, ops):
    note = ''
    m = re.search(r'\[rip ([+-]) (0x[0-9a-f]+|\d+)\]', ops)
    t = None
    if m:
        d = int(m.group(2), 0)
        t = a + sz + (d if m.group(1) == '+' else -d)
    elif mn in ('call', 'jmp') and ops.startswith('0x'):
        t = int(ops, 16)
    if t is not None and 0 <= t < img.pe.size_of_image:
        names = sym_names(c, img, t)
        s = img.string_at(t)
        imp = img.import_at(t)
        if names:
            note = names[0]
        elif s is not None:
            note = repr(s[:50])
        elif imp:
            note = '%s!%s' % imp
        else:
            cl = img.classes_of(t)
            if cl:
                note = '%s::v%d' % (cl[0][0], cl[0][1])
        if m:
            note = ('%s  %s' % (img.fmt(t), note)).strip()
    return note


# ------------------------------------------------------------------ comandos
def cmd_status(c, a):
    print('Claude Rules %s' % VERSION)
    print('pasta da ferramenta: %s' % c.home)
    print('pasta do jogo:       %s' % (c.game or 'NAO ENCONTRADA'))
    cs = atlas.get_capstone()
    print('capstone:            %s' % (('ok ' + cs.__version__) if cs else 'em falta (so o nivel leve funciona)'))
    if c.game:
        try:
            img = c.image('exe', build=False)
            print('exe:                 %s  %d bytes  sha256 %s' % (img.pe.name, img.pe.fsize, img.sha))
            for t in ('funcs', 'strings', 'vt', 'calls', 'refs'):
                n = img.db.execute('SELECT COUNT(*) FROM ' + t).fetchone()[0]
                print('  %-8s %d' % (t, n))
            print('  indice leve: %s; xrefs: %s' % (img.meta('light') or 'por fazer', img.meta('xrefs') or 'por fazer'))
            known = c.cfg.get('exe_sha256')
            if known and known != img.sha:
                print('  ATENCAO: o exe mudou! esperado %s' % known)
        except OSError as e:
            print('exe: erro: %s' % e)
        ini = luascan.parse_ini(c.ini) if os.path.exists(c.ini) else None
        if ini:
            act = [m for m in ini['modules'] if m['active']]
            print('sider.ini:           %d linhas de modulo, %d ativas; 1.o = %s' % (len(ini['modules']), len(act), act[0]['name'] if act else '-'))
            bad = [m for m in act if m['trailing']]
            if bad:
                print('  ATENCAO: linhas ativas com texto depois do nome: ' + ', '.join('L%d' % m['line'] for m in bad))
            if act and act[0]['name'].lower() != 'memwrite-fix.lua':
                print('  ATENCAO: memwrite-fix.lua nao e o primeiro modulo')
    print('memoria: %d simbolos, %d notas, %d sessoes de log, %d crashes, %d retratos, %d mapas de ganchos' % (
        len(c.kb.symbols()), len(c.kb.notes()), len(c.kb.list('sessions')), len(c.kb.list('dumps')),
        len(c.kb.list('snapshots')), len(c.kb.list('hookmap'))))


def cmd_atlas(c, a):
    img = c.image(a.image, build=False)
    log = print
    if a.rebuild or img.meta('light') is None:
        img.build_light(log=log)
    else:
        log('%s: indice leve ja existe (%s)' % (img.label, img.meta('light')))
    if a.xrefs:
        if a.rebuild:
            for t in ('calls', 'refs', 'progress'):
                img.db.execute('DELETE FROM ' + t)
            img.db.execute("DELETE FROM meta WHERE k='xrefs'")
            img.db.commit()
        done = img.build_xrefs(budget=a.budget, workers=a.workers, log=log)
        if done:
            n = img.db.execute('SELECT COUNT(*) FROM calls').fetchone()[0]
            r = img.db.execute('SELECT COUNT(*) FROM refs').fetchone()[0]
            log('%s: xrefs completos (%d chamadas, %d referencias a dados)' % (img.label, n, r))


def cmd_where(c, a):
    img = c.image(a.image)
    hm = c.hookmap() if a.image == 'exe' else None
    for s in a.addr:
        print('\n'.join(describe(c, img, parse_addr(img, s), hm)))
        print()


def cmd_dis(c, a):
    img = c.image(a.image)
    rva = parse_addr(img, a.addr)
    if a.func:
        f = img.func_of(rva)
        if not f:
            sys.exit('sem funcao nesse endereco')
        ins = img.disasm(f[0])
    else:
        ins = img.disasm(rva, count=a.n)
    if ins is None:
        sys.exit('capstone em falta')
    for x, sz, mn, ops in ins:
        note = annotate_insn(c, img, x, sz, mn, ops)
        raw = bytes(img.pe.read(x, sz)).hex()
        print('%s  %-22s %-8s %-40s %s' % (img.fmt(x), raw[:22], mn, fmt_ops(img, mn, ops), ('; ' + note) if note else ''))


def cmd_str(c, a):
    img = c.image(a.image)
    rows = img.db.execute('SELECT rva, enc, text FROM strings WHERE text LIKE ? LIMIT ?', ('%' + a.text + '%', a.limit)).fetchall()
    for rva, enc, text in rows:
        print('%s  %s  %r' % (img.fmt(rva), enc, text[:140]))
        if a.refs and img.has_xrefs():
            for func, site, kind in img.db.execute('SELECT func, site, kind FROM refs WHERE target=? LIMIT 12', (rva,)):
                names = sym_names(c, img, func)
                print('      usado em %s (funcao %s%s) %s' % (img.fmt(site), img.fmt(func), (' ' + names[0]) if names else '', kind))
    print('%d resultado(s)' % len(rows))


def cmd_cls(c, a):
    img = c.image(a.image)
    rows = img.db.execute('SELECT cls, COUNT(*) FROM vt WHERE cls LIKE ? GROUP BY cls ORDER BY cls LIMIT ?',
                          ('%' + a.name + '%', a.limit)).fetchall()
    for cls, n in rows:
        print('%s  (%d vtable%s)' % (cls, n, 's' if n > 1 else ''))
        if len(rows) <= 3 or a.full:
            for vt, off in img.db.execute('SELECT vtable, off FROM vt WHERE cls=? ORDER BY vtable', (cls,)):
                fs = img.db.execute('SELECT slot, func FROM vfunc WHERE vtable=? ORDER BY slot', (vt,)).fetchall()
                print('  vtable %s (offset %d): %d funcoes' % (img.fmt(vt), off, len(fs)))
                for slot, func in fs[:a.slots]:
                    names = sym_names(c, img, func)
                    print('    [%2d] %s %s' % (slot, img.fmt(func), names[0] if names else ''))
                if len(fs) > a.slots:
                    print('    ... (+%d; usa --slots)' % (len(fs) - a.slots))
    print('%d classe(s)' % len(rows))


def cmd_callers(c, a):
    img = c.image(a.image)
    rva = parse_addr(img, a.addr)
    f = img.func_of(rva)
    t = f[0] if f and not a.exact else rva
    if not img.has_xrefs():
        sys.exit('xrefs por construir: python cr.py atlas build --xrefs')
    rows = img.db.execute('SELECT func, site, kind FROM calls WHERE target=? ORDER BY site LIMIT ?', (t, a.limit)).fetchall()
    for func, site, kind in rows:
        names = sym_names(c, img, func)
        cl = img.classes_of(func)
        print('%s  %-5s na funcao %s %s%s' % (img.fmt(site), kind, img.fmt(func), names[0] if names else '',
                                              (' [%s::v%d]' % (cl[0][0], cl[0][1])) if cl else ''))
    vt = img.db.execute('SELECT cls, slot FROM vfunc WHERE func=?', (t,)).fetchall()
    for cls, slot in vt:
        print('(tambem chamada por vtable: %s slot %d)' % (cls, slot))
    pt = img.db.execute('SELECT at FROM ptrs WHERE target=? LIMIT 8', (t,)).fetchall()
    if pt:
        print('(ponteiros para ela em dados: %s)' % ', '.join(img.fmt(p[0]) for p in pt))
    print('%d chamada(s) direta(s) a %s' % (len(rows), img.fmt(t)))


def cmd_refs(c, a):
    img = c.image(a.image)
    rva = parse_addr(img, a.addr)
    if not img.has_xrefs():
        sys.exit('xrefs por construir: python cr.py atlas build --xrefs')
    rows = img.db.execute('SELECT func, site, kind FROM refs WHERE target=? ORDER BY site LIMIT ?', (rva, a.limit)).fetchall()
    rows += img.db.execute("SELECT func, site, kind FROM calls WHERE target=? AND kind IN ('icall','ijmp') ORDER BY site LIMIT ?",
                           (rva, a.limit)).fetchall()
    for func, site, kind in rows:
        names = sym_names(c, img, func)
        print('%s  %-6s na funcao %s %s' % (img.fmt(site), kind, img.fmt(func), names[0] if names else ''))
    print('%d referencia(s) a %s' % (len(rows), img.fmt(rva)))


def cmd_iat(c, a):
    img = c.image(a.image)
    rows = img.db.execute('SELECT dll, name, iat FROM imports WHERE name LIKE ? ORDER BY name LIMIT 60', ('%' + a.name + '%',)).fetchall()
    for dll, name, iat in rows:
        n = img.db.execute('SELECT COUNT(*) FROM calls WHERE target=?', (iat,)).fetchone()[0] if img.has_xrefs() else -1
        print('%s!%s  slot %s  %s' % (dll, name, img.fmt(iat), ('usado em %d sitios' % n) if n >= 0 else ''))
    # slots que o codigo usa mas que nao estao no diretorio de imports do cabecalho (exe protegido)
    if img.has_xrefs() and a.name:
        print('nota: num exe protegido o codigo pode usar slots que o cabecalho nao declara; ver "refs ENDERECO".')
    print('%d import(s)' % len(rows))


def cmd_find(c, a):
    img = c.image(a.image)
    toks = re.sub(r'[\s,]+', ' ', a.pattern.strip()).split(' ')
    if len(toks) == 1 and len(toks[0]) > 2:
        toks = [toks[0][i:i + 2] for i in range(0, len(toks[0]), 2)]
    rx = b''.join(b'.' if t in ('??', '?') else re.escape(bytes([int(t, 16)])) for t in toks)
    rx = re.compile(rx, re.S)
    n = 0
    for s in img.pe.sections:
        if not s['rawsize'] or s['rawsize'] >= atlas.BIG:
            continue
        if not a.all and s is not img.code_section():
            continue
        blob = img.pe.mm[s['raw']:s['raw'] + s['rawsize']]
        for m in rx.finditer(blob):
            rva = s['rva'] + m.start()
            f = img.func_of(rva)
            print('%s  %s%s' % (img.fmt(rva), s['name'], (' funcao %s +0x%x' % (img.fmt(f[0]), rva - f[0])) if f else ''))
            n += 1
            if n >= a.limit:
                break
        if n >= a.limit:
            break
    print('%d ocorrencia(s)%s' % (n, ' (limite)' if n >= a.limit else ''))


def cmd_bytes(c, a):
    img = c.image(a.image)
    rva = parse_addr(img, a.addr)
    b = bytes(img.pe.read(rva, a.n))
    for i in range(0, len(b), 16):
        print('%s  %s' % (img.fmt(rva + i), b[i:i + 16].hex(' ')))


def cmd_mods(c, a):
    c.need_game()
    if a.action == 'scan':
        img = c.image('exe')
        t0 = time.time()
        hm = hookmap.build(c.modules_dir, c.ini, img, log=lambda s: None)
        hm['taken'] = time.strftime('%Y-%m-%d %H:%M:%S')
        prev = c.kb.load('hookmap', 'latest')
        c.kb.save('hookmap', 'latest', hm)
        slim = {'taken': hm['taken'], 'exe': hm['exe'],
                'modules': {rel: {'sha256': r.get('sha256'), 'version': r.get('version'), 'active': bool(r.get('ini') and r['ini']['active']),
                                  'line': r['ini']['line'] if r.get('ini') else None,
                                  'problems': sorted(set(p['type'] for p in r['verdict']['problems'])),
                                  'pairs_ok': r['verdict']['pairs_ok'], 'n_sites': r['verdict']['n_sites']}
                            for rel, r in hm['modules'].items()}}
        c.kb.save('hookmap', 'resumo-' + time.strftime('%Y%m%d-%H%M'), slim)
        p = c.write_report('mapa-de-ganchos-%s.md' % time.strftime('%Y%m%d'), report.hookmap_md(hm, c.kb))
        act = [r for r in hm['modules'].values() if r.get('ini') and r['ini']['active']]
        print('%d ficheiros Lua (%d ativos), %d DLL, %d funcoes partilhadas [%.0f s]' % (
            len(hm['modules']), len(act), len(hm['dlls']), len(hm['shared_funcs']), time.time() - t0))
        for rel, r in sorted(hm['modules'].items()):
            if r.get('ini') and r['ini']['active'] and r['verdict']['fit'] == 'outro-exe':
                print('  FEITO PARA OUTRO EXE: %-40s %s' % (rel, r['verdict']['why']))
        if prev:
            pm = {rel: r.get('sha256') for rel, r in prev['modules'].items()}
            nm = {rel: r.get('sha256') for rel, r in hm['modules'].items()}
            ch = sorted(k for k in pm.keys() & nm.keys() if pm[k] != nm[k])
            ad, rm = sorted(nm.keys() - pm.keys()), sorted(pm.keys() - nm.keys())
            if ch or ad or rm:
                print('desde a ultima varredura (%s): %d alterados, %d novos, %d retirados' % (prev.get('taken'), len(ch), len(ad), len(rm)))
                for k in (ch + ad + rm)[:20]:
                    print('  %s %s' % ('~' if k in ch else '+' if k in ad else '-', k))
        print('relatorio: %s' % p)
    elif a.action == 'show':
        hm = c.hookmap()
        if not hm:
            sys.exit('corre primeiro: python cr.py mods scan')
        img = c.image('exe')
        key = (a.name or '').lower()
        hits = [rel for rel in hm['modules'] if key in rel.lower()]
        exact = [rel for rel in hits if os.path.splitext(os.path.basename(rel.replace('\\', '/')))[0].lower() == key or rel.lower() == key]
        hits = exact or hits
        if not hits:
            sys.exit('nenhum modulo com esse nome')
        if len(hits) > 6:
            print('\n'.join(hits))
            return
        for rel in hits:
            show_module(c, img, hm, rel, a.all)
    elif a.action == 'list':
        hm = c.hookmap()
        if not hm:
            sys.exit('corre primeiro: python cr.py mods scan')
        rows = sorted(hm['modules'].items(), key=lambda kv: (not (kv[1].get('ini') and kv[1]['ini']['active']),
                                                               (kv[1]['ini']['order'] or 0) if kv[1].get('ini') else 0, kv[0]))
        for rel, r in rows:
            ini = r.get('ini')
            print('%4s %-3s %-46s %-10s sitios=%-3d ok=%-2d %s' % (
                ini['order'] if ini and ini['active'] else '', 'ON' if ini and ini['active'] else 'off', rel[:46],
                (r.get('version') or '')[:10], r['verdict']['n_sites'], r['verdict']['pairs_ok'],
                report.FIT_PT[r['verdict']['fit']] + (': ' + r['verdict']['why'] if r['verdict']['why'] else '')))


def show_module(c, img, hm, rel, full=False):
    r = hm['modules'][rel]
    ini = r.get('ini')
    print('=' * 78)
    print('%s   versao %s   %s' % (rel, r.get('version') or '?', r['kind']))
    print('  sider.ini: %s' % (('linha %d, %s, ordem %s' % (ini['line'], 'ATIVO' if ini['active'] else 'comentado', ini.get('order'))) if ini else 'nao referido'))
    print('  ficheiro: %d bytes, %d linhas, sha256 %s' % (r['size'], r.get('lines', 0), r['sha256'][:16]))
    if r['events']:
        print('  eventos: ' + ', '.join('%s%s' % (k, ('x%d' % v) if v > 1 else '') for k, v in sorted(r['events'].items())))
    if r['anon_handlers']:
        print('  HANDLERS ANONIMOS: ' + ', '.join('%s L%d' % (h['event'], h['line']) for h in r['anon_handlers']))
    if r['api']:
        print('  memoria: ' + ', '.join('%s x%d' % kv for kv in sorted(r['api'].items())))
    if r['dlls']:
        print('  DLL: ' + ', '.join(r['dlls']))
    for h in r['hashes']:
        print('  hash aceite L%d: %s %s' % (h['line'], h['hash'][:24], {True: '= O NOSSO EXE', False: '(outro exe)', None: ''}[h['ours']]))
    for k in r['risks']:
        print('  sinal L%d: %s' % (k['line'], k['what']))
    v = r['verdict']
    print('  JUIZO: %s%s' % (report.FIT_PT[v['fit']], (' - ' + v['why']) if v['why'] else ''))
    print('  pontos: %d em codigo (%d em inicio de instrucao, %d a meio), %d so documentados; pares endereco+bytes: %d batem, %d nao' % (
        v['n_sites'], v['aligned'], v['misaligned'], v['n_doc'], v['pairs_ok'], v['pairs_bad']))
    for p in v['problems']:
        extra = ''
        if 'rva' in p:
            extra = ' @ %s' % img.fmt(p['rva'])
        if p.get('inside'):
            extra += ' dentro de "%s"' % p['inside']
        if p.get('want'):
            extra += ' quer %s, exe tem %s' % (p['want'], p.get('found'))
        if p.get('hex'):
            extra += ' %s' % p['hex']
        print('  PROBLEMA L%d %s%s' % (p['line'], p['type'], extra))
    seen = set()
    sites = [s for s in r['sites'] if not s['comment']] + ([s for s in r['sites'] if s['comment']] if full else [])
    cache = {}
    n = 0
    for s in sites:
        if s['rva'] in seen:
            continue
        seen.add(s['rva'])
        d = hookmap.describe_site(img, s['rva'], cache)
        names = sym_names(c, img, d['func']) if d['func'] is not None else []
        print('   L%-5d %s %-18s %s%s%s' % (s['line'], img.fmt(s['rva']), d['what'] or '',
                                            ('f=%s ' % img.fmt(d['func'])) if d['func'] is not None else '',
                                            (names[0] + ' ') if names else '', d['cls'] or ''))
        if d.get('insn'):
            print('           %s%s' % ('' if d['boundary'] else 'DENTRO DE: ', d['insn']))
        n += 1
        if n >= (400 if full else 40):
            print('   ... (usa --all)')
            break
    sr = [b for b in r['bytes'] if b['role'] == 'search' and 'hits' in b]
    for b in sr[:30]:
        print('   padrao L%d %s%s -> %s' % (b['line'], b['hex'][:40], '...' if len(b['hex']) > 40 else '',
                                           ('%d ocorrencia(s), 1.a em %s' % (b['hits'], img.fmt(b['first']))) if b['hits'] else 'NAO EXISTE no exe'))
    ses = latest_session(c)
    if ses:
        name = rel
        for m in ses['modules']:
            if m['name'].lower() == name.lower():
                print('  ultimo log (%s): %s' % (ses['when'], 'carregou' if m['ok'] else 'NAO carregou'))
        base = os.path.splitext(os.path.basename(rel.replace('\\', '/')))[0].lower()
        for mod, dd in ses['problems'].items():
            if base in mod.lower().replace(' ', '') or mod.lower() in base:
                for k, pv in list(dd.items())[:6]:
                    print('  log [%s] x%d: %s' % (mod, pv['n'], pv['sample'][:150]))


def cmd_chain(c, a):
    hm = c.hookmap()
    ses = latest_session(c)
    if not hm and not ses:
        sys.exit('corre primeiro: python cr.py mods scan  ou  python cr.py log ingest')
    if not a.event:
        if hm:
            for ev, lst in sorted(hm['chains'].items(), key=lambda kv: -len(kv[1])):
                print('%-28s %3d (ficheiros)%s' % (ev, len(lst), ('  %3d (log)' % len(ses['events'].get(ev, []))) if ses else ''))
        return
    if ses and a.event in ses['events']:
        print('pelo ultimo sider.log (%s) - o que o Sider registou de facto:' % ses['when'])
        for i, m in enumerate(ses['events'][a.event], 1):
            print('  %3d. %s' % (i, m))
    if hm and a.event in hm['chains']:
        print('pelos ficheiros (ordem do sider.ini):')
        for i, m in enumerate(hm['chains'][a.event], 1):
            an = [h for h in hm['modules'][m]['anon_handlers'] if h['event'] == a.event]
            print('  %3d. %s%s' % (i, m, '   <- handler anonimo L%d' % an[0]['line'] if an else ''))
        if ses and a.event in ses['events']:
            lg = set(x.lower() for x in ses['events'][a.event])
            fl = set(x.lower() for x in hm['chains'][a.event])
            if lg - fl:
                print('so no log (registo feito por codigo que a leitura estatica nao apanha): ' + ', '.join(sorted(lg - fl)))
            if fl - lg:
                print('so nos ficheiros (nao chegou a registar nesta sessao): ' + ', '.join(sorted(fl - lg)))


def latest_session(c):
    names = c.kb.list('sessions')
    return c.kb.load('sessions', names[-1]) if names else None


def frame_note(c, img, rva):
    if img is None:
        return ''
    f = img.func_of(rva)
    if not f:
        return 'sem funcao em .pdata (stub escrito a mao ou codigo gerado)'
    parts = ['funcao %s +0x%x' % (img.fmt(f[0]), rva - f[0])]
    names = sym_names(c, img, f[0])
    if names:
        parts.append('**%s**' % names[0])
    cl = img.classes_of(f[0])
    if cl:
        parts.append('%s::v%d' % (cl[0][0], cl[0][1]))
    if img.has_xrefs():
        strs = img.db.execute('SELECT DISTINCT s.text FROM refs r JOIN strings s ON s.rva=r.target WHERE r.func=? LIMIT 5', (f[0],)).fetchall()
        if strs:
            parts.append('textos: ' + ', '.join(repr(t[0][:28]) for t in strs))
    return '; '.join(parts)


def cmd_dump(c, a):
    for path in a.file:
        analyse_dump(c, path, quiet=a.quiet)


def analyse_dump(c, path, quiet=False):
    d = dumpmod.Dump(path)
    e = d.exc
    if not e:
        print('%s: sem registo de excecao' % path)
        return None
    imgs, pes = {}, {}
    if c.game:
        try:
            imgs['fl_2027.exe'] = c.image('exe')
            imgs['sider.dll'] = c.image('sider')
            if atlas.get_capstone() and not imgs['sider.dll'].has_xrefs():
                imgs['sider.dll'].build_xrefs(log=lambda s: None)
        except OSError:
            pass
        for k, im in imgs.items():
            pes[k] = im.pe
        # DLL dos mods: desenrolar com o ficheiro, quando o temos
        have = {}
        for root, _, files in os.walk(c.modules_dir):
            for fn in files:
                if fn.lower().endswith('.dll'):
                    have[fn.lower()] = os.path.join(root, fn)
        for m in d.modules:
            n = m['name'].lower()
            if n in have and n not in pes:
                try:
                    pes[n] = pemod.PE(have[n])
                except Exception:
                    pass
    frames = dumpmod.stack_trace(d, pes)
    out_frames = []
    for f in frames:
        lab = d.fmt(f['addr'])
        im = imgs.get((f['mod'] or '').lower())
        note = frame_note(c, im, f['off']) if im is not None else ''
        out_frames.append({'label': lab, 'how': f['how'], 'note': note, 'mod': f['mod'], 'off': f['off']})
    sig = ' < '.join(f['label'] for f in out_frames[:4])
    where = d.fmt(e['regs']['rip'])
    info = {'file': os.path.basename(path), 'path': path, 'when': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(d.timestamp)),
            'exc': e, 'where': where, 'func': out_frames[0]['note'] if out_frames else '', 'mem_mb': d.memory_total() >> 20,
            'regions': len(d.mem), 'nmods': len(d.modules), 'nthreads': len(d.threads), 'frames': out_frames,
            'signature': sig, 'strings': dumpmod.stack_strings(d, images=pes),
            'third_party': sorted(set(m['name'] for m in d.modules
                                      if not re.search(r'\\windows\\|\\microsoft|nvidia|\\amd\\|intel', m['path'], re.I)))}
    # ---- pistas
    hints = []
    if 'bad_address' in e:
        ba = e['bad_address']
        if ba < 0x10000:
            hints.append('Acesso a um endereco quase nulo (0x%x): um ponteiro que devia existir estava a zero.' % ba)
        elif ba >= 0xffffffffffff0000:
            hints.append('Acesso a 0x%x: valor "-1"/invalido usado como ponteiro (objeto ja libertado ou nunca criado).' % ba)
    # registos que contem texto em vez de um ponteiro: memoria pisada por uma string
    for reg, v in e['regs'].items():
        if reg in ('eflags', 'rip'):
            continue
        b = v.to_bytes(8, 'little')
        if all(0x20 <= x < 0x7f for x in b) and len(set(b)) > 3:
            txt = b.decode('ascii')
            line = 'O registo %s contem TEXTO (%r) onde devia estar um ponteiro ou um numero: memoria pisada por uma cadeia de texto.' % (reg, txt)
            ctxs = []
            for addr, pos, blob in d.search(b, limit=6):
                st = pos
                while st > 0 and (0x20 <= blob[st - 1] < 0x7f):
                    st -= 1
                en = pos
                while en < len(blob) and (0x20 <= blob[en] < 0x7f):
                    en += 1
                t = blob[st:en].decode('ascii', 'replace')
                if t not in ctxs:
                    ctxs.append(t)
            if ctxs:
                line += ' Textos na memoria do dump que o contem: ' + ' | '.join('`%s`' % t[:150] for t in ctxs[:5])
            hints.append(line)
    ses = latest_session(c)
    hm = c.hookmap()
    for f in out_frames:
        im = imgs.get((f['mod'] or '').lower())
        if im is None or f['off'] is None:
            continue
        fn = im.func_of(f['off'])
        if not fn:
            continue
        for s in c.kb.symbols_at(im.label, fn[0]):
            m = re.search(r'evento=(\w+)', s['note'])
            if m:
                ev = m.group(1)
                chain = (ses['events'].get(ev) if ses else None) or (hm['chains'].get(ev) if hm else None) or []
                hints.append('A pilha passa por %s (%s): o crash deu-se enquanto o Sider chamava os handlers do evento "%s" '
                             '(%d modulos nessa cadeia).' % (f['label'], s['name'], ev, len(chain)))
                if hm:
                    an = []
                    for rel, r in sorted(hm['modules'].items()):
                        for h in r['anon_handlers']:
                            if h['event'] == ev:
                                an.append('%s L%d (%s)' % (rel, h['line'], 'ativo hoje' if r.get('ini') and r['ini']['active'] else 'desligado hoje'))
                    if an:
                        hints.append('Modulos que registam nesse evento uma funcao anonima (o Sider pode ficar a chamar uma funcao '
                                     'que o Lua ja deitou fora): ' + '; '.join(an))
            elif 'luajit' in s['name'].lower() and f is out_frames[0]:
                hints.append('O crash e dentro do interpretador LuaJIT embutido no Sider (%s): quase sempre um valor Lua '
                             'invalido - funcao ou tabela ja recolhida pelo GC, ou estado Lua corrompido por um modulo.' % s['name'])
    for name in c.kb.list('dumps'):
        old = c.kb.load('dumps', name)
        if old and old.get('signature') == sig and old.get('file') != info['file']:
            hints.append('Mesma assinatura que o crash %s (%s).' % (old['file'], old['when']))
        elif old and old.get('file') != info['file'] and old.get('frames') and len(out_frames) > 4 and \
                [x['label'] for x in old['frames'][1:5]] == [x['label'] for x in out_frames[1:5]]:
            hints.append('Mesmo caminho de chamadas (a partir do 2.o nivel) que o crash %s (%s).' % (old['file'], old['when']))
    info['hints'] = hints
    key = time.strftime('%Y%m%d-%H%M%S', time.localtime(d.timestamp)) + '-' + re.sub(r'[^\w.-]', '_', os.path.basename(path))[:40]
    save = dict(info)
    save['exc'] = {k: v for k, v in e.items()}
    c.kb.save('dumps', key, save)
    p = c.write_report('crash-%s.md' % key, report.dump_md(info))
    if not quiet:
        print(report.dump_md(info))
    print('guardado em kb/dumps/%s.json; relatorio: %s' % (key, p))
    return info


def cmd_log(c, a):
    if a.action == 'ingest':
        paths = a.file or ([os.path.join(c.addons, 'sider.log')] if c.addons else [])
        for path in paths:
            if not os.path.exists(path):
                print('nao existe: %s' % path)
                continue
            ses = logs.parse(path)
            if a.when:
                ses['when'] = a.when
            key = ses['when'].replace('-', '').replace(':', '').replace(' ', '-') + '-' + ses['id']
            names = c.kb.list('sessions')
            if any(n.endswith(ses['id']) for n in names):
                print('%s: sessao %s ja estava guardada' % (path, ses['id']))
                if not a.force:
                    continue
            prev = None
            older = [n for n in names if n < key]
            if older:
                prev = c.kb.load('sessions', older[-1])
            d = logs.diff(prev, ses) if prev else None
            c.kb.save('sessions', key, ses)
            rawdir = os.path.join(c.kb.dir, 'sessions', 'raw')
            os.makedirs(rawdir, exist_ok=True)
            with open(path, 'rb') as f, gzip.open(os.path.join(rawdir, key + '.log.gz'), 'wb') as g:
                g.write(f.read())
            p = c.write_report('sessao-%s.md' % key, report.session_md(ses, prev, d))
            print('%s: sessao %s (%s): %d modulos ok, %d falharam, %d com mensagens de problema, %d jogos' % (
                os.path.basename(path), ses['id'], ses['when'], ses['n_ok'], ses['n_fail'], len(ses['problems']), len(ses['matches'])))
            for k, v in sorted(ses.get('lua_errors', {}).items(), key=lambda kv: kv[1]['line']):
                print('  ERRO DE LUA x%d%s: %s' % (v['n'], ' (NOVO)' if d and k in d.get('lua_new', []) else '', k[:170]))
            if d:
                print('  face a %s: %d problemas novos, %d desapareceram' % (prev['when'], len(d['new']), len(d['gone'])))
                for m, k in d['new'][:12]:
                    print('    NOVO [%s] %s' % (m, k[:120]))
            print('  relatorio: %s' % p)
    elif a.action == 'list':
        for n in c.kb.list('sessions'):
            s = c.kb.load('sessions', n)
            print('%s  %s  ok=%d falhas=%d problemas=%d errosLua=%d jogos=%d  ultimo=%s' % (
                s['id'], s['when'], s['n_ok'], s['n_fail'], len(s['problems']), sum(v['n'] for v in s.get('lua_errors', {}).values()),
                len(s['matches']), s['last_module']))
    elif a.action == 'mod':
        key = (a.name or '').lower()
        for n in c.kb.list('sessions'):
            s = c.kb.load('sessions', n)
            st = [m for m in s['modules'] if key in m['name'].lower()]
            pr = {mod: dd for mod, dd in s['problems'].items() if key in mod.lower().replace(' ', '') or key in mod.lower()}
            cnt = sum(v for k, v in s['counts'].items() if key in k.lower())
            print('%s  carregou=%s  linhas no log=%d' % (s['when'], ','.join('sim' if m['ok'] else 'NAO' for m in st) or '-', cnt))
            for k, v in s.get('lua_errors', {}).items():
                if key in (v.get('module') or '').lower():
                    print('     ERRO DE LUA x%d: %s' % (v['n'], k[:160]))
            for mod, dd in pr.items():
                for k, v in list(dd.items())[:5]:
                    print('     [%s] x%d %s' % (mod, v['n'], v['sample'][:140]))
    elif a.action == 'diff':
        names = c.kb.list('sessions')
        if len(names) < 2:
            sys.exit('preciso de pelo menos duas sessoes guardadas')
        A = c.kb.load('sessions', a.file[0] if a.file else names[-2])
        B = c.kb.load('sessions', a.file[1] if a.file and len(a.file) > 1 else names[-1])
        d = logs.diff(A, B)
        print('%s -> %s' % (A['when'], B['when']))
        for m, k in d['new']:
            print('  NOVO [%s] %s' % (m, k))
        for m, k in d['gone']:
            print('  SUMIU [%s] %s' % (m, k))
        print('  modulos novos: %s' % ', '.join(d['mods_added']))
        print('  modulos retirados: %s' % ', '.join(d['mods_removed']))


def cmd_snap(c, a):
    if a.action == 'take':
        c.need_game()
        t0 = time.time()
        snap = kbmod.snapshot(c.game, a.message or '', hash_exe=not a.fast)
        key = time.strftime('%Y%m%d-%H%M%S')
        names = c.kb.list('snapshots')
        c.kb.save('snapshots', key, snap)
        print('retrato %s: %d ficheiros, %d pastas de conteudo [%.0f s]' % (key, len(snap['files']), len(snap['trees']), time.time() - t0))
        if names:
            show_snap_diff(c.kb.load('snapshots', names[-1]), snap)
    elif a.action == 'diff':
        names = c.kb.list('snapshots')
        if len(names) < 2 and not a.names:
            sys.exit('preciso de dois retratos')
        A = c.kb.load('snapshots', a.names[0] if a.names else names[-2])
        B = c.kb.load('snapshots', a.names[1] if len(a.names) > 1 else names[-1])
        show_snap_diff(A, B)
    elif a.action == 'list':
        for n in c.kb.list('snapshots'):
            s = c.kb.load('snapshots', n)
            print('%s  %d ficheiros  %s' % (n, len(s['files']), s.get('label', '')))


def show_snap_diff(A, B):
    d = kbmod.snapshot_diff(A, B)
    print('diferencas %s -> %s:' % (A['taken'], B['taken']))
    tot = 0
    for k, title in (('added', 'novos'), ('removed', 'retirados'), ('changed', 'alterados'), ('trees_added', 'pastas novas'),
                     ('trees_removed', 'pastas retiradas'), ('trees_touched', 'pastas mexidas')):
        if d[k]:
            tot += len(d[k])
            print('  %s (%d): %s%s' % (title, len(d[k]), ', '.join(d[k][:25]), ' ...' if len(d[k]) > 25 else ''))
    if not tot:
        print('  nada mudou')


def cmd_patch(c, a):
    with open(a.file, encoding='utf-8') as f:
        spec = json.load(f)
    img = c.image('exe')
    ok, lines = patch.check(spec, img, c.hookmap())
    print('remendo "%s" %s: %s' % (spec.get('name'), spec.get('version', ''), spec.get('why', '')))
    print('\n'.join('  ' + l for l in lines))
    print('\n'.join('  ' + l for l in patch.preview(spec, img)))
    print('VERIFICACAO: %s' % ('passa' if ok else 'CHUMBA - nada foi gerado'))
    if a.action == 'emit':
        if not ok and not a.force:
            sys.exit(1)
        os.makedirs(c.staging, exist_ok=True)
        name = re.sub(r'[^\w-]', '_', spec['name'])
        out = os.path.join(c.staging, 'cr_%s.lua' % name)
        with open(out, 'w', encoding='utf-8', newline='\n') as f:
            f.write(patch.emit(spec, img))
        c.kb.save('patches', name, spec)
        print('modulo gerado em staging (NAO instalado): %s' % out)
        print('para instalar (so o mestre): copiar para SiderAddons\\modules e acrescentar ao sider.ini a linha')
        print('  lua.module = "cr_%s.lua"' % name)


def cmd_sym(c, a):
    if a.action == 'add':
        img = c.image(a.image)
        rva = parse_addr(img, a.addr)
        ok = c.kb.add_symbol(img.label, rva, a.name, kind=a.kind, source=a.source or '', how=a.how, note=a.note or '')
        print('%s %s = %s' % ('guardado' if ok else 'ja existia', img.fmt(rva), a.name))
    else:
        key = (a.addr or '').lower()
        for s in c.kb.symbols():
            line = '%-6s 0x%-9x %-44s %-22s %s' % (s['image'], s['rva'], s['name'], s['how'], s['note'][:90])
            if key in line.lower():
                print(line)


def cmd_note(c, a):
    if a.action == 'add':
        r = c.kb.add_note(a.subject, a.text, tags=a.tag or [], how=a.how)
        print('nota guardada (%s)' % r['ts'])
    else:
        key = (a.subject or '').lower()
        for n in c.kb.notes():
            if key in (n['subject'] + ' ' + n['text'] + ' ' + ' '.join(n['tags'])).lower():
                print('%s [%s] (%s) %s\n    %s' % (n['ts'], n['subject'], n['how'], ' '.join('#' + t for t in n['tags']), n['text']))


# ------------------------------------------------------------------ sonda ao vivo
def live_dir(c):
    d = os.path.join(c.home, 'live')
    os.makedirs(d, exist_ok=True)
    return d


def live_state(c):
    p = os.path.join(live_dir(c), 'state.txt')
    if not os.path.exists(p):
        return None
    st = {}
    with open(p, encoding='utf-8', errors='replace') as f:
        for line in f:
            if '=' in line:
                k, v = line.rstrip('\n').split('=', 1)
                st[k] = v
    st['_age'] = time.time() - os.path.getmtime(p)
    return st


def live_send(c, text, wait=20.0):
    """Entrega um pedido a sonda e espera pela resposta. Devolve (ok, linhas) ou (None, motivo)."""
    st = live_state(c)
    if not st or st['_age'] > 45:
        return None, 'o jogo nao esta a correr com a sonda (state.txt %s)' % ('ausente' if not st else 'parado ha %d s' % st['_age'])
    d = live_dir(c)
    outp = os.path.join(d, 'out.txt')
    last = int(st.get('last_id', 0))
    if os.path.exists(outp):
        with open(outp, encoding='utf-8', errors='replace') as f:
            for m in re.finditer(r'^#BEGIN (\d+) ', f.read(), re.M):
                last = max(last, int(m.group(1)))
    cid = max(last, int(time.time()) % 1000000000 if last == 0 else last) + 1
    tmp = os.path.join(d, 'cmd.tmp')
    with open(tmp, 'w', encoding='ascii', newline='\n') as f:
        f.write('token %s\n%d %s\n' % (st['token'], cid, text))
    os.replace(tmp, os.path.join(d, 'cmd.txt'))
    t0 = time.time()
    rx = re.compile(r'^#BEGIN %d [^\n]*\n(.*?)\n?#END %d (ok|erro)' % (cid, cid), re.S | re.M)
    while time.time() - t0 < wait:
        if os.path.exists(outp):
            with open(outp, encoding='utf-8', errors='replace') as f:
                m = rx.search(f.read())
            if m:
                return m.group(2) == 'ok', m.group(1).split('\n')
        time.sleep(0.25)
    return None, 'sem resposta em %.0f s (pedido %d entregue; o jogo pode estar num ecra de carregamento)' % (wait, cid)


def cmd_live(c, a):
    img = None
    if a.action == 'status':
        st = live_state(c)
        if not st:
            print('sonda: nunca correu (nao ha live/state.txt). Esta instalada? (staging/cr_probe.lua)')
            return
        alive = st['_age'] <= 45
        print('sonda %s  sessao %s  %s' % (st.get('version'), st.get('token'), 'A CORRER' if alive else 'parada ha %d min' % (st['_age'] / 60)))
        print('  ultima batida: %s  frame %s  %s fps  pior frame %s ms' % (st.get('time'), st.get('frame'), st.get('fps'), st.get('worst_ms')))
        print('  jogo: %s   escrita: %s   vigias: %s' % (st.get('match'), st.get('write'), st.get('watches')))
        bb = os.path.join(live_dir(c), 'blackbox.log')
        if os.path.exists(bb):
            with open(bb, encoding='utf-8', errors='replace') as f:
                tail = f.read().splitlines()[-8:]
            print('  caixa negra (ultimas linhas):')
            for l in tail:
                print('    ' + l)
        return
    if a.action == 'rec':
        # gravador da sonda: live rec [N] [TEXTO]  -> ultimas N linhas de rec.log (so as que tem TEXTO)
        rp = os.path.join(live_dir(c), 'rec.log')
        if not os.path.exists(rp):
            print('gravador: ainda nao ha live/rec.log (sonda 0.2.0+, com vigias "rec" em live/auto.txt)')
            return
        args = list(getattr(a, 'args', None) or [])
        n = 80
        if args and args[0].isdigit():
            n = int(args.pop(0))
        needle = ' '.join(args).lower()
        with open(rp, encoding='utf-8', errors='replace') as f:
            lines = [l for l in f.read().splitlines() if not needle or needle in l.lower()]
        print('gravador: %d linha(s)%s, a mostrar as ultimas %d' % (len(lines), (' com "%s"' % needle) if needle else '', min(n, len(lines))))
        for l in lines[-n:]:
            print('  ' + l)
        return
    if a.action == 'install':
        os.makedirs(c.staging, exist_ok=True)
        src = os.path.join(HERE, 'probe', 'cr_probe.lua')
        dst = os.path.join(c.staging, 'cr_probe.lua')
        with open(src, encoding='utf-8') as f:
            text = f.read()
        with open(dst, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        live_dir(c)
        print('copiado para staging (NAO instalado no jogo): %s' % dst)
        print('instalar (so o mestre): copiar para SiderAddons\\modules e por na linha imediatamente ANTES do globo_nosso.lua:')
        print('  lua.module = "cr_probe.lua"')
        return
    # ---- pedidos
    args = list(a.args)
    if a.action == 'send':
        text = ' '.join(args)
    else:
        # enderecos podem ser dados como nomes nossos (kb/symbols.tsv) ou RVA do exe com "exe+0x..."
        conv = []
        for x in args:
            m = re.match(r'^(exe|rva)\+(0x[0-9a-fA-F]+)$', x)
            if m:
                conv.append('0x%x' % (0x140000000 + int(m.group(2), 16)))
                continue
            sym = [s for s in c.kb.symbols() if s['name'] == x and s['image'] == 'exe']
            conv.append(('0x%x' % (0x140000000 + sym[0]['rva'])) if sym else x)
        text = a.action + ' ' + ' '.join(conv)
    wait = a.wait if a.wait else (float(args[0]) + 15 if a.action == 'frames' and args and re.match(r'^[\d.]+$', args[0]) else 20)
    ok, lines = live_send(c, text, wait)
    if ok is None:
        print('SEM RESPOSTA: %s' % lines)
        sys.exit(2)
    print('\n'.join(lines))
    if a.save:
        c.kb.add_note('live: ' + text, '\n'.join(lines)[:4000], tags=['live'], how='visto-em-execucao')
    if not ok:
        sys.exit(1)


def cmd_report(c, a):
    hm = c.hookmap()
    L = ['# Estado do FL27 visto pelo Claude Rules', '', 'Gerado a %s.' % time.strftime('%Y-%m-%d %H:%M'), '']
    if c.game:
        img = c.image('exe')
        L += ['## Exe', '', '- `%s`, %d bytes, SHA-256 `%s`' % (img.pe.name, img.pe.fsize, img.sha),
              '- %d funcoes, %d textos, %d classes, %d chamadas indexadas' % tuple(
                  img.db.execute(q).fetchone()[0] for q in ('SELECT COUNT(*) FROM funcs', 'SELECT COUNT(*) FROM strings',
                                                            'SELECT COUNT(DISTINCT cls) FROM vt', 'SELECT COUNT(*) FROM calls')), '']
    ses = latest_session(c)
    if ses:
        L += ['## Ultima sessao do Sider guardada (%s)' % ses['when'], '',
              '- %d modulos carregaram, %d falharam, %d jogos' % (ses['n_ok'], ses['n_fail'], len(ses['matches'])),
              ] + ['- ERRO DE LUA x%d: `%s`' % (v['n'], k) for k, v in ses.get('lua_errors', {}).items()] + ['',
              'Modulos que escreveram mensagens de falha (desligado, inativo, nao bate, falhou, erro):', '',
              '| Modulo | Tipos de mensagem | Exemplo |', '|---|---|---|']
        rows = []
        for mod, dd in ses['problems'].items():
            strong = [v for v in dd.values() if v.get('strong')]
            if strong:
                rows.append((mod, len(strong), sorted(strong, key=lambda v: v['line'])[0]['sample']))
        for mod, n, sample in sorted(rows, key=lambda r: r[0].lower())[:60]:
            L.append('| %s | %d | %s |' % (mod, n, sample[:150].replace('|', '/')))
        L.append('')
    if hm:
        act = {k: v for k, v in hm['modules'].items() if v.get('ini') and v['ini']['active']}
        ser = [(rel, r) for rel, r in sorted(act.items()) if r['verdict']['fit'] == 'outro-exe']
        L += ['## Mapa de ganchos (%s)' % hm.get('taken', ''), '',
              '- %d modulos ativos; %d feitos para outro exe; %d funcoes do jogo partilhadas (%d com choque direto possivel)' % (
                  len(act), len(ser), len(hm['shared_funcs']), sum(1 for s in hm['shared_funcs'] if s['direct'])), '']
        for rel, r in ser:
            L.append('- `%s`: %s' % (rel, r['verdict']['why']))
        L.append('')
    dn = c.kb.list('dumps')
    if dn:
        L += ['## Crashes analisados', '', '| Quando | Onde | Assinatura |', '|---|---|---|']
        for n in dn:
            d = c.kb.load('dumps', n)
            L.append('| %s | `%s` | %s |' % (d['when'], d['where'], d['signature'].replace('|', '/')))
        L.append('')
    notes = c.kb.notes()
    if notes:
        L += ['## Notas guardadas', '']
        for n in notes[-40:]:
            L.append('- %s **%s** (%s): %s' % (n['ts'], n['subject'], n['how'], n['text']))
        L.append('')
    p = c.write_report('estado-%s.md' % time.strftime('%Y%m%d'), '\n'.join(L))
    print('\n'.join(L[:60]))
    print('relatorio: %s' % p)


def main():
    ap = argparse.ArgumentParser(prog='cr', description='Claude Rules %s - bancada de analise do FL27' % VERSION)
    ap.add_argument('--game', help='pasta do jogo')
    sub = ap.add_subparsers(dest='cmd')

    def add(name, fn, **kw):
        p = sub.add_parser(name, **kw)
        p.set_defaults(fn=fn)
        return p

    def img_arg(p):
        p.add_argument('--image', '-i', default='exe', help='exe (omissao), sider, ou caminho de uma DLL')

    add('status', cmd_status)
    p = add('atlas', cmd_atlas); p.add_argument('action', choices=['build']); img_arg(p)
    p.add_argument('--xrefs', action='store_true'); p.add_argument('--rebuild', action='store_true')
    p.add_argument('--budget', type=int, default=150); p.add_argument('--workers', type=int)
    p = add('where', cmd_where); p.add_argument('addr', nargs='+'); img_arg(p)
    p = add('dis', cmd_dis); p.add_argument('addr'); p.add_argument('-n', type=int, default=24)
    p.add_argument('--func', action='store_true', help='a funcao inteira'); img_arg(p)
    p = add('str', cmd_str); p.add_argument('text'); p.add_argument('--refs', action='store_true')
    p.add_argument('--limit', type=int, default=40); img_arg(p)
    p = add('cls', cmd_cls); p.add_argument('name'); p.add_argument('--full', action='store_true')
    p.add_argument('--slots', type=int, default=24); p.add_argument('--limit', type=int, default=60); img_arg(p)
    p = add('callers', cmd_callers); p.add_argument('addr'); p.add_argument('--exact', action='store_true')
    p.add_argument('--limit', type=int, default=80); img_arg(p)
    p = add('refs', cmd_refs); p.add_argument('addr'); p.add_argument('--limit', type=int, default=120); img_arg(p)
    p = add('iat', cmd_iat); p.add_argument('name'); img_arg(p)
    p = add('find', cmd_find); p.add_argument('pattern'); p.add_argument('--all', action='store_true', help='todas as seccoes')
    p.add_argument('--limit', type=int, default=30); img_arg(p)
    p = add('bytes', cmd_bytes); p.add_argument('addr'); p.add_argument('n', type=int, nargs='?', default=64); img_arg(p)
    p = add('mods', cmd_mods); p.add_argument('action', choices=['scan', 'show', 'list']); p.add_argument('name', nargs='?')
    p.add_argument('--all', action='store_true')
    p = add('chain', cmd_chain); p.add_argument('event', nargs='?')
    p = add('dump', cmd_dump); p.add_argument('file', nargs='+'); p.add_argument('--quiet', '-q', action='store_true')
    p = add('log', cmd_log); p.add_argument('action', choices=['ingest', 'list', 'mod', 'diff']); p.add_argument('file', nargs='*')
    p.add_argument('--name'); p.add_argument('--when', help='data real da sessao, AAAA-MM-DD HH:MM (logs antigos copiados)')
    p.add_argument('--force', action='store_true')
    p = add('snap', cmd_snap); p.add_argument('action', choices=['take', 'diff', 'list']); p.add_argument('names', nargs='*')
    p.add_argument('-m', '--message'); p.add_argument('--fast', action='store_true', help='nao recalcular o hash do exe')
    p = add('patch', cmd_patch); p.add_argument('action', choices=['check', 'emit']); p.add_argument('file')
    p.add_argument('--force', action='store_true')
    p = add('sym', cmd_sym); p.add_argument('action', choices=['add', 'list']); p.add_argument('addr', nargs='?')
    p.add_argument('name', nargs='?'); p.add_argument('--kind', default='func'); p.add_argument('--how', default='inferido', choices=kbmod.HOW)
    p.add_argument('--source'); p.add_argument('--note'); img_arg(p)
    p = add('note', cmd_note); p.add_argument('action', choices=['add', 'list']); p.add_argument('subject', nargs='?')
    p.add_argument('text', nargs='?'); p.add_argument('--tag', action='append'); p.add_argument('--how', default='inferido', choices=kbmod.HOW)
    p = add('live', cmd_live)
    p.add_argument('action', choices=['status', 'install', 'send', 'ping', 'r', 't', 'whois', 'watch', 'unwatch', 'watches',
                                      'frames', 'find', 'write', 'mark', 'rec'])
    p.add_argument('args', nargs='*'); p.add_argument('--wait', type=float); p.add_argument('--save', action='store_true',
                                                                                             help='guardar a resposta nas notas')
    add('report', cmd_report)
    a, extra = ap.parse_known_args()
    if extra:
        # argparse nao junta posicionais que vem depois de uma opcao (log ingest --force A B): juntamo-los nos
        dest = next((k for k in ('file', 'args', 'names', 'addr') if isinstance(getattr(a, k, None), list)), None)
        if dest is None or any(x.startswith('--') for x in extra):
            ap.error('argumentos a mais: ' + ' '.join(extra))
        getattr(a, dest).extend(extra)
    if not a.cmd:
        ap.print_help()
        return
    if a.cmd == 'log' and a.action == 'mod' and not a.name:
        a.name = a.file[0] if a.file else ''
    c = Ctx(a)
    a.fn(c, a)


if __name__ == '__main__':
    main()
