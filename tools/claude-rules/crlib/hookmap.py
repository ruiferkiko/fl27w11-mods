"""Mapa de ganchos: cruza o que os modulos dizem (enderecos, bytes) com o que o exe tem de facto.

Resultado por modulo: pontos que batem / nao batem, padroes que nao existem no exe, hashes aceites;
entre modulos: funcoes do jogo tocadas por mais de um modulo ativo, ficheiros do jogo servidos por
mais de um, cadeia de handlers por evento (ordem do sider.ini).
"""
import os
import re
import struct

from .pe import PE
from . import luascan

NOTABLE_IMPORTS = re.compile(r'^(VirtualProtect|VirtualAlloc|WriteProcessMemory|ReadProcessMemory|CreateRemoteThread|'
                             r'OpenProcess|CreateProcess[AW]|ShellExecute\w*|WinExec|URLDownloadToFile\w*|WinHttp\w+|'
                             r'InternetOpen\w*|socket|connect|send|recv|LoadLibrary\w*|GetProcAddress|MoveFileEx\w|'
                             r'DeleteFile\w|CreateFile\w|D3D11CreateDevice\w*|SetWindowsHookEx\w|GetAsyncKeyState)$')


def describe_site(img, rva, cache):
    """Tudo o que o atlas sabe sobre um RVA do exe."""
    if rva in cache:
        return cache[rva]
    pe = img.pe
    sec = pe.section_of(rva)
    d = {'rva': rva, 'sec': sec['name'] if sec else None, 'func': None, 'cls': None, 'boundary': None,
         'insn': None, 'what': None}
    if img.is_code(rva):
        f = img.func_of(rva)
        if f:
            d['func'] = f[0]
            cl = img.classes_of(f[0])
            if cl:
                d['cls'] = '%s [vtable slot %d]' % (cl[0][0], cl[0][1])
            d['boundary'], ins = img.on_boundary(rva)
            if ins:
                ops = ins[3]
                if ins[2][0] in 'cj' and ops.startswith('0x'):
                    ops = img.fmt(int(ops, 16))
                d['insn'] = ('%s %s' % (ins[2], ops)).strip()
                if not d['boundary']:
                    d['insn_at'] = ins[0]
                    d['operand'] = img.operand_field(rva, ins)
            d['what'] = 'inicio de funcao' if rva == f[0] else 'dentro de funcao'
        else:
            d['what'] = 'codigo fora de funcao'
    else:
        s = img.string_at(rva)
        imp = img.import_at(rva)
        vt = img.db.execute('SELECT cls FROM vt WHERE vtable=?', (rva,)).fetchone()
        if s is not None:
            d['what'] = 'texto: %r' % s[:60]
        elif imp:
            d['what'] = 'import %s!%s' % imp
        elif vt:
            d['what'] = 'vtable de %s' % vt[0]
        else:
            d['what'] = 'dados (%s)' % (sec['name'] if sec else '?')
    cache[rva] = d
    return d


def scan_dll(path, exe_img, datadir=None):
    """Resumo de uma DLL de mod: imports notaveis, constantes que parecem enderecos do exe, textos uteis."""
    try:
        pe = PE(path)
    except Exception as e:
        return {'error': str(e)}
    out = {'name': pe.name, 'size': pe.fsize, 'sha256': pe.sha256(), 'built': pe.describe()['built'],
           'imports_dlls': sorted(set(d.lower() for d, _, _ in pe.imports())),
           'notable': sorted(set(n for _, n, _ in pe.imports() if NOTABLE_IMPORTS.match(n))),
           'exports': len(pe.exports()), 'consts': [], 'texts': []}
    lo, hi = exe_img.pe.base + 0x1000, exe_img.pe.base + 0x3d14000
    seen = set()
    for s in pe.sections:
        if not s['rawsize'] or s['rawsize'] > (64 << 20):
            continue
        blob = pe.mm[s['raw']:s['raw'] + s['rawsize']]
        # valores de 64 bits dentro da gama do exe (mov reg, imm64 ou tabelas)
        for m in re.finditer(rb'(?s)...[\x40-\x43]\x01\x00\x00\x00', blob):
            v = struct.unpack('<Q', m.group())[0]
            if lo <= v < hi and v not in seen:
                seen.add(v)
        for m in re.finditer(rb'[\x20-\x7e]{8,200}', blob):
            t = m.group().decode('ascii')
            if re.search(r'RVA|unsupported|not supported|executable|sha-?256|signature|hook|version|v\d+\.\d+\.\d+|FL_?20\d\d|PES ?20\d\d', t, re.I) \
                    and len(out['texts']) < 60:
                out['texts'].append(t[:160])
    out['consts'] = sorted(v - exe_img.pe.base for v in seen)
    return out


def build(game_modules, ini_path, exe_img, log=print):
    ini = luascan.parse_ini(ini_path) if ini_path and os.path.exists(ini_path) else None
    exe_sha = exe_img.sha
    mods = luascan.scan_tree(game_modules, exe_img, ini, exe_sha, log)
    # preferir a linha ativa quando o mesmo modulo aparece comentado e ativo
    if ini:
        best = {}
        for m in ini['modules']:
            k = m['name'].replace('/', '\\').lower()
            if k not in best or (m['active'] and not best[k]['active']):
                best[k] = m
        for rel, rec in mods.items():
            m = best.get(rel.lower())
            rec['ini'] = {'line': m['line'], 'active': m['active'], 'order': m.get('order')} if m else None
    cache = {}
    dlls = {}
    for root, _, files in os.walk(game_modules):
        for fn in sorted(files):
            if fn.lower().endswith('.dll'):
                rel = os.path.relpath(os.path.join(root, fn), game_modules).replace('/', '\\')
                dlls[rel] = scan_dll(os.path.join(root, fn), exe_img)
    # ---- por modulo: veredictos
    for rel, rec in mods.items():
        ok = bad = 0
        problems = []
        for b in rec['bytes']:
            if b.get('at_match'):
                ok += 1
            if b['role'] in ('search', 'expect') and b.get('hits') == 0:
                problems.append({'type': 'padrao-ausente', 'line': b['line'], 'hex': b['hex'][:48]})
            if b['role'] == 'search' and (b.get('hits') or 0) > 1:
                problems.append({'type': 'padrao-repetido', 'line': b['line'], 'hex': b['hex'][:48], 'hits': b['hits']})
        # linha com endereco + bytes em que nenhum dos bytes (esperados ou a escrever) esta nesse endereco
        by_line = {}
        for b in rec['bytes']:
            if 'at_match' in b:
                by_line.setdefault((b['line'], b['at']), []).append(b)
        for (line, at), bs in by_line.items():
            if not any(b['at_match'] for b in bs) and any(b['role'] in ('expect', 'search') for b in bs):
                bad += 1
                problems.append({'type': 'bytes-diferentes', 'line': line, 'rva': at,
                                 'want': bs[0]['hex'][:40], 'found': bs[0].get('at_found', '')[:40]})
        for h in rec['hashes']:
            if h['ours'] is False:
                problems.append({'type': 'hash-de-outro-exe', 'line': h['line'], 'hash': h['hash'][:16]})
        code_sites = {}
        for s in rec['sites']:
            if not s['comment']:
                code_sites.setdefault(s['rva'], s)
        aligned = mis = 0
        for rva, s in code_sites.items():
            d = describe_site(exe_img, rva, cache)
            if d['boundary'] is True:
                aligned += 1
            elif d['boundary'] is False:
                if d.get('operand'):
                    problems.append({'type': 'operando', 'line': s['line'], 'rva': rva, 'inside': d.get('insn')})
                else:
                    mis += 1
                    problems.append({'type': 'desalinhado', 'line': s['line'], 'rva': rva, 'inside': d.get('insn')})
        found = sum(1 for b in rec['bytes'] if b.get('hits'))       # padroes procurados que existem no exe
        accepts = [h for h in rec['hashes'] if h['ours']]
        only_others = bool(rec['hashes']) and not accepts and all(h['ours'] is False for h in rec['hashes'])
        if only_others:
            problems.append({'type': 'nenhum-hash-nosso', 'line': rec['hashes'][0]['line']})
        # ---- juizo do modulo. Muitos modulos trazem tabelas para varias versoes do exe e escolhem uma
        #      em execucao: enderecos que nao batem so sao alarme quando NENHUM conjunto bate.
        if only_others:
            fit, why = 'outro-exe', 'so aceita SHA-256 de outros exe'
        elif (bad or mis) and not (ok or aligned or found):
            fit = 'outro-exe'
            why = 'nenhum ponto verificavel bate: %d com bytes diferentes, %d a meio de instrucoes' % (bad, mis)
        elif bad or mis:
            fit, why = 'varias-versoes', '%d pontos batem, %d sao de outra versao do exe' % (ok + aligned + found, bad + mis)
        elif ok or aligned:
            fit, why = 'bate', '%d pontos verificados' % (ok + aligned)
        else:
            fit, why = 'sem-enderecos', ''
        rec['verdict'] = {'pairs_ok': ok, 'pairs_bad': bad, 'aligned': aligned, 'misaligned': mis, 'fit': fit, 'why': why,
                          'problems': problems, 'n_sites': len(code_sites),
                          'n_doc': len(set(s['rva'] for s in rec['sites'] if s['comment']))}
    # ---- entre modulos
    active = {rel: r for rel, r in mods.items() if r.get('ini') and r['ini']['active']}
    by_func = {}
    for rel, rec in active.items():
        for s in rec['sites']:
            if s['comment']:
                continue
            d = describe_site(exe_img, s['rva'], cache)
            if d['func'] is None:
                continue
            by_func.setdefault(d['func'], {}).setdefault(rel, set()).add(s['rva'])
    shared = []
    for f, users in by_func.items():
        if len(users) < 2:
            continue
        allr = sorted(set(r for v in users.values() for r in v))
        # choque direto: dois modulos a menos de 16 bytes um do outro
        direct = False
        items = [(r, m) for m, v in users.items() for r in v]
        items.sort()
        for i in range(len(items) - 1):
            if items[i][1] != items[i + 1][1] and items[i + 1][0] - items[i][0] < 16:
                direct = True
        d = describe_site(exe_img, f, cache)
        shared.append({'func': f, 'cls': d['cls'], 'direct': direct,
                       'users': {m: sorted(v) for m, v in users.items()}, 'span': [allr[0], allr[-1]]})
    shared.sort(key=lambda x: (not x['direct'], -len(x['users']), x['func']))
    # ficheiros do jogo mencionados por mais de um modulo ativo
    by_file = {}
    for rel, rec in active.items():
        for g in rec['gamefiles']:
            by_file.setdefault(g, []).append(rel)
    files_shared = {g: sorted(v, key=lambda m: active[m]['ini']['order'] or 0) for g, v in by_file.items() if len(v) > 1}
    # cadeia por evento
    chains = {}
    for rel, rec in sorted(active.items(), key=lambda kv: kv[1]['ini']['order'] or 0):
        for ev, n in rec['events'].items():
            chains.setdefault(ev, []).append(rel)
    return {'exe': {'sha256': exe_sha, 'name': exe_img.pe.name, 'size': exe_img.pe.fsize},
            'ini': ini, 'modules': mods, 'dlls': dlls, 'shared_funcs': shared, 'shared_files': files_shared,
            'chains': chains, 'sites': {str(k): v for k, v in cache.items()}}
