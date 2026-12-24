"""Leitura estatica dos modulos Lua do Sider e do sider.ini. So leitura: nada e executado.

Para cada modulo extrai: enderecos do jogo (VA / RVA) com o contexto da linha, sequencias de bytes
(padroes de procura, bytes esperados, remendos), eventos do Sider registados, DLL que carrega,
hashes do exe que aceita, ficheiros do jogo que menciona, e sinais de risco.
"""
import hashlib
import os
import re

HEXNUM = re.compile(r'0[xX]([0-9A-Fa-f]{4,16})(?:ULL|LL|ull|ll)?\b')
QSTR = re.compile(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'')
ESC = re.compile(r'\\x([0-9a-fA-F]{2})|\\(\d{1,3})|\\(.)', re.S)
HEXTXT = re.compile(r'^(?:[0-9a-fA-F]{2}|\?\?)(?:[ ,]?(?:[0-9a-fA-F]{2}|\?\?))+$')
REGISTER = re.compile(r'register\(\s*["\']([a-z_]+)["\']\s*,\s*([^\n]*)')
VERSION = re.compile(r'\b[Vv]ersion\s*[=:]\s*["\']?v?(\d+(?:\.\d+){1,3}[A-Za-z0-9._-]*)')
RVA_HINT = re.compile(r'rva|base\s*\+|\+\s*base|image_?base|module_?base|exe_?base', re.I)
ROLE_SEARCH = re.compile(r'memory\.search\s*\(|\bfind_pattern\w*\s*\(|\bscan_?\w*\s*\(|\baob\w*\s*\(', re.I)
ROLE_SEARCH_MEM = re.compile(r'search_process\s*\(', re.I)
ROLE_EXPECT = re.compile(r'expect|orig|original|before|verify|check|~=|==|assert|old', re.I)
ROLE_PATCH = re.compile(r'write|patch|new|replace|hook|cave|jmp', re.I)
KEY_EXPECT = re.compile(r'^(old|orig\w*|expect\w*|before|from|was|vanilla|stock|\w+_orig|\w+_old|\w+_expect)$', re.I)
KEY_PATCH = re.compile(r'^(new|patch\w*|repl\w*|to|write|after|\w+_new|\w+_patch)$', re.I)
KEY_SEARCH = re.compile(r'^(sig\w*|pattern\w*|aob\w*|search\w*|find\w*|needle|\w+_sig|\w+_pattern|\w+_aob)$', re.I)
GAMEPATH = re.compile(r'^(?:common|Asset|shader|render|data|script|ui|sound|demo|movie)[\\/][\w\\/#. \-]+\.\w{2,5}$', re.I)
MAX_SEARCH = 1200       # teto de padroes procurados no exe por varredura
RISK = [
    ('corre programas externos', re.compile(r'os\.execute|io\.popen|ShellExecute|CreateProcess|WinExec')),
    ('usa a rede', re.compile(r'URLDownloadToFile|WinHttp|InternetOpen|socket\.|ws2_32|wininet|urlmon', re.I)),
    ('escreve noutros processos', re.compile(r'WriteProcessMemory|CreateRemoteThread|OpenProcess')),
    ('apaga ou move ficheiros', re.compile(r'os\.remove|os\.rename|DeleteFile|MoveFileEx')),
    ('usa pcall (o ambiente dos modulos do Sider pode nao o ter)', re.compile(r'(?<![\w.])x?pcall\s*\(')),
]


def parse_ini(path):
    """sider.ini -> {'modules': [...], 'cpk_roots': [...], 'settings': {...}}. Ordem = ordem de carga."""
    mods, roots, settings = [], [], {}
    with open(path, 'rb') as f:
        text = f.read().decode('utf-8', 'replace')
    order = 0
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        active = True
        body = line
        if line.startswith(';') or line.startswith('#'):
            active = False
            body = line.lstrip(';# \t')
        m = re.match(r'(lua\.module|cpk\.root)\s*=\s*"?([^";]+)"?\s*(.*)$', body)
        if not m:
            if active and '=' in body and not body.startswith('['):
                k, v = body.split('=', 1)
                settings[k.strip()] = v.strip()
            continue
        val = m.group(2).strip()
        tail = m.group(3).strip()
        if m.group(1) == 'lua.module':
            rec = {'line': n, 'name': val, 'active': active, 'trailing': tail if active else ''}
            if active:
                order += 1
                rec['order'] = order
            mods.append(rec)
        else:
            roots.append({'line': n, 'path': val, 'active': active})
    return {'modules': mods, 'cpk_roots': roots, 'settings': settings}


def _decode_lua_string(s):
    """Literal Lua -> bytes (so interessa quando tem escapes binarios)."""
    out = bytearray()
    pos = 0
    for m in ESC.finditer(s):
        out += s[pos:m.start()].encode('latin1', 'replace')
        if m.group(1):
            out.append(int(m.group(1), 16))
        elif m.group(2):
            out.append(int(m.group(2)) & 0xff)
        else:
            c = m.group(3)
            out += {'n': b'\n', 't': b'\t', 'r': b'\r', '0': b'\0', 'a': b'\a', '\\': b'\\'}.get(c, c.encode('latin1', 'replace'))
        pos = m.end()
    out += s[pos:].encode('latin1', 'replace')
    return bytes(out)


def _split_comment(line, in_block):
    """Devolve (codigo, comentario, in_block) de forma aproximada mas robusta a aspas."""
    if in_block:
        i = line.find(']]')
        if i < 0:
            return '', line, True
        return line[i + 2:], line[:i], False
    q = None
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if q:
            if c == '\\':
                i += 2
                continue
            if c == q:
                q = None
        elif c in '"\'':
            q = c
        elif c == '-' and line[i:i + 2] == '--':
            if line[i + 2:i + 4] == '[[':
                j = line.find(']]', i + 4)
                if j < 0:
                    return line[:i], line[i + 4:], True
                return line[:i] + ' ' + line[j + 2:], line[i + 4:j], False
            return line[:i], line[i + 2:], False
        i += 1
    return line, '', False


def scan_lua(path, rel, img, exe_sha=None, pattern_cache=None):
    """img: Image do exe (para classificar enderecos e procurar padroes)."""
    with open(path, 'rb') as f:
        raw = f.read()
    st = os.stat(path)
    rec = {'rel': rel, 'size': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'mtime': int(st.st_mtime),
           'kind': 'lua', 'version': None, 'sites': [], 'bytes': [], 'events': {}, 'anon_handlers': [],
           'dlls': [], 'hashes': [], 'gamefiles': [], 'risks': [], 'api': {}, 'lines': 0}
    if raw[:3] == b'\x1bLJ':
        rec['kind'] = 'lua-bytecode'
        rec['dlls'] = sorted(set(m.group().decode('latin1') for m in re.finditer(rb'[\w\-. ]{2,40}\.dll', raw, re.I)))
        rec['events'] = {}
        for ev in re.findall(rb'(livecpk_\w+|set_teams|set_conditions|after_set_conditions|context_reset|display_frame|'
                             rb'overlay_on|key_down|key_up|gamepad_input|set_kits|goal_scored|set_stadium\w*|trophy_rewrite)', raw):
            rec['events'][ev.decode()] = rec['events'].get(ev.decode(), 0) + 1
        return rec
    text = raw.decode('latin1')
    lines = text.split('\n')
    rec['lines'] = len(lines)
    avg = len(raw) / max(1, len(lines))
    if avg > 400 or len(re.findall(r'\b[lIO0]{8,}\b|_0x[0-9a-f]{4,}', text[:200000])) > 20:
        rec['kind'] = 'lua-ofuscado'
    base, soi = img.pe.base, img.pe.size_of_image
    data_end = max((s['rva'] + s['vsize'] for s in img.pe.sections if s['rawsize'] < (96 << 20) and s['rva'] < 0x10000000), default=0)
    pattern_cache = pattern_cache if pattern_cache is not None else {}
    in_block = False
    vm = VERSION.search(text[:6000])
    if vm:
        rec['version'] = vm.group(1)
    for name, rx in RISK:
        m = rx.search(text)
        if m:
            rec['risks'].append({'what': name, 'line': text.count('\n', 0, m.start()) + 1})
    for m in re.finditer(r'memory\.([a-z_]+)', text):
        rec['api'][m.group(1)] = rec['api'].get(m.group(1), 0) + 1
    if re.search(r'io\.open\([^)\n]{0,200},\s*["\'][wa]', text):
        rec['api']['io.open(escrita)'] = len(re.findall(r'io\.open\([^)\n]{0,200},\s*["\'][wa]', text))
    for n, line in enumerate(lines, 1):
        if len(line) > 6000:
            line = line[:6000]
        code, comment, in_block = _split_comment(line, in_block)
        low = code.lower()
        # ---- eventos
        for m in REGISTER.finditer(code):
            ev, fn = m.group(1), m.group(2).strip()
            rec['events'][ev] = rec['events'].get(ev, 0) + 1
            if fn.startswith('function'):
                rec['anon_handlers'].append({'event': ev, 'line': n})
        # ---- cadeias de bytes e textos
        line_bytes = []
        for m in QSTR.finditer(code):
            s = m.group(1) if m.group(1) is not None else m.group(2)
            if not s:
                continue
            if s.lower().endswith('.dll') and len(s) < 80:
                rec['dlls'].append(s.replace('\\\\', '\\'))
            if GAMEPATH.match(s.replace('\\\\', '\\')) and len(rec['gamefiles']) < 400:
                rec['gamefiles'].append(s.replace('\\\\', '\\').replace('/', '\\').lower())
            b = None
            wild = False
            if s.count('\\x') >= 4 or len(re.findall(r'\\\d{1,3}', s)) >= 4:
                b = _decode_lua_string(s)
            else:
                t = s.strip()
                if len(t) in (64, 40, 32) and re.fullmatch(r'[0-9a-fA-F]+', t):
                    # so conta como "hash do exe" se o nome que o recebe (ou uma linha curta) falar do exe:
                    # catalogos, manifestos e pacotes tambem trazem SHA-256 e nao tem nada a ver com o exe
                    km = re.search(r'([A-Za-z_][\w]*)["\'\]\s]*[=:]\s*$', code[:m.start()])
                    key = km.group(1).lower() if km else ''
                    near = key if key else (low + ' ' + comment.lower() if len(code) <= 300 else '')
                    is_exe = bool(re.search(r'exe|executable|binary|game_?sha|build', near)) and \
                        not re.search(r'catalog|manifest|package|asset|content|file_', key)
                    if is_exe or t.lower() == exe_sha:
                        rec['hashes'].append({'line': n, 'hash': t.lower(), 'key': key,
                                              'ours': (t.lower() == exe_sha) if (exe_sha and len(t) == 64) else None})
                    continue
                if len(t) >= 10 and HEXTXT.match(t):
                    hx = re.sub(r'[ ,]', '', t)
                    if len(hx) % 2 == 0 and len(hx) >= 10:
                        wild = '?' in hx
                        b = hx
            if b is None:
                continue
            if isinstance(b, bytes):
                if len(b) < 5 or len(set(b)) < 3:
                    continue
                if all(0x20 <= c < 0x7f or c in (9, 10, 13) for c in b):
                    continue                        # texto escrito com \x (modulos ofuscados), nao codigo
                hx = b.hex()
            else:
                hx = b.lower()
            vm_ = re.search(r'([A-Za-z_]\w*)\s*=\s*(?:\w+\()?\s*$', code[:m.start()])
            var = vm_.group(1) if vm_ else None
            if var and KEY_EXPECT.match(var):
                role = 'expect'
            elif var and KEY_PATCH.match(var):
                role = 'patch'
            elif var and KEY_SEARCH.match(var):
                role = 'search'
            elif ROLE_SEARCH_MEM.search(code):
                role = 'search-mem'
            else:
                role = 'search' if ROLE_SEARCH.search(code) else 'expect' if ROLE_EXPECT.search(code) else \
                    'patch' if ROLE_PATCH.search(code) else '?'
            line_bytes.append({'line': n, 'hex': hx, 'role': role, 'wild': wild, 'var': var})
        # ---- enderecos (codigo e comentarios)
        line_sites = []
        str_spans = [(q.start(), q.end()) for q in QSTR.finditer(code)]
        for part, is_comment0 in ((code, False), (comment, True)):
            plow = part.lower()
            for m in HEXNUM.finditer(part):
                v = int(m.group(1), 16)
                kind = None
                # um endereco dentro de um texto ("... jmp 0x141fea5ba ...") e documentacao, nao codigo
                is_comment = is_comment0 or any(x < m.start() and m.end() < y and y - x > m.end() - m.start() + 4
                                                for x, y in str_spans)
                if base + 0x1000 <= v < base + soi:
                    rva, kind = v - base, 'va'
                elif 0x10000 <= v < data_end and not is_comment and RVA_HINT.search(part):
                    # multiplos de pagina (0x73000, 0x76000...) sao quase sempre tamanhos ou deslocamentos dentro de memoria reservada
                    if v & 0xfff == 0 or v in (0xffffff, 0xfffff, 0x7fffff, 0x100000):
                        continue
                    rva, kind = v, 'rva'
                elif 0x10000 <= v < data_end and is_comment and re.search(r'rva|\+0x|exe', plow) and v & 0xfff:
                    rva, kind = v, 'rva'
                if kind is None:
                    continue
                if img.pe.section_of(rva) is None:
                    continue
                ctx = (part if not is_comment else '-- ' + part).strip()
                line_sites.append({'line': n, 'rva': rva, 'kind': kind, 'comment': is_comment, 'ctx': ctx[:200]})
        # ---- emparelhar endereco + bytes na mesma linha
        for b in line_bytes:
            real = [s for s in line_sites if not s['comment']]
            if len(real) == 1 and not b['wild'] and b['role'] != 'search-mem' and len(code) <= 400:
                want = bytes.fromhex(b['hex'])
                got = bytes(img.pe.read(real[0]['rva'], len(want)))
                b['at'] = real[0]['rva']
                b['at_match'] = got == want
                if not b['at_match']:
                    b['at_found'] = got.hex()
            rec['bytes'].append(b)
        rec['sites'].extend(line_sites)
    # ---- papel por nome de variavel: local SIG = "..."  ...  memory.search(SIG, ...)
    for b in rec['bytes']:
        v = b.pop('var', None)
        if v and b['role'] in ('?', 'patch') and len(v) > 3 and not KEY_PATCH.match(v):
            if re.search(r'search_process\s*\([^\n]{0,80}\b' + re.escape(v) + r'\b', text):
                b['role'] = 'search-mem'
            elif re.search(r'memory\.search\s*\([^\n]{0,80}\b' + re.escape(v) + r'\b', text):
                b['role'] = 'search'
    # ---- procurar no exe so o que interessa (padroes de procura), com teto global: cada procura
    #      falhada percorre ~60 MB
    for b in rec['bytes']:
        if not b['wild'] and len(b['hex']) >= 16 and b['role'] in ('search', 'expect') and 'at' not in b:
            key = b['hex']
            if key not in pattern_cache and len(pattern_cache) < MAX_SEARCH:
                pattern_cache[key] = img.find_bytes(bytes.fromhex(key), limit=3)
            hits = pattern_cache.get(key)
            if hits is not None:
                b['hits'] = len(hits)
                b['first'] = hits[0] if hits else None
    rec['dlls'] = sorted(set(rec['dlls']))
    rec['gamefiles'] = sorted(set(rec['gamefiles']))
    return rec


def scan_tree(modules_dir, img, ini=None, exe_sha=None, log=print):
    """Varre a pasta modules. Devolve {'modules': {rel: rec}, 'others': [...]}"""
    out = {}
    cache = {}
    active = {}
    if ini:
        for m in ini['modules']:
            active.setdefault(m['name'].replace('/', '\\').lower(), m)
    for root, _, files in os.walk(modules_dir):
        for fn in sorted(files):
            p = os.path.join(root, fn)
            rel = os.path.relpath(p, modules_dir).replace('/', '\\')
            if not fn.lower().endswith('.lua'):
                continue
            try:
                rec = scan_lua(p, rel, img, exe_sha, cache)
            except Exception as e:                                   # um modulo estranho nao para a varredura
                rec = {'rel': rel, 'error': repr(e), 'sites': [], 'bytes': [], 'events': {}, 'anon_handlers': [],
                       'dlls': [], 'hashes': [], 'gamefiles': [], 'risks': [], 'api': {}, 'kind': 'erro'}
            m = active.get(rel.lower())
            rec['ini'] = {'line': m['line'], 'active': m['active'], 'order': m.get('order')} if m else None
            out[rel] = rec
    return out
