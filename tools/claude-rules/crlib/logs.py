"""Memoria dos sider.log. O Sider apaga o log a cada arranque; aqui cada log lido fica resumido
em kb/sessions/<id>.json, para se poder comparar sessoes e ver o historial de cada modulo.
"""
import hashlib
import os
import re
import time

PROBLEM = re.compile(r"\b(error|errors|fail|failed|failure|disabled|inactive|not found|unsupported|unknown executable|"
                     r"cannot|could not|couldn't|can't|mismatch|does not match|not activated|warning|unexpected|"
                     r"invalid|missing|aborted|refus\w+|nao bate|desligad\w+|falhou|erro|untouched|not the build)\b", re.I)
NOT_PROBLEM = re.compile(r"\b(0|no|sem|zero) (errors?|failed|failures?|warnings?|problems?|erros?)\b|errors?\s*[:=]\s*0\b|"
                         r"failed\s*[:=]\s*0\b|\b0 bad\b|if missing|when missing|fallback ok", re.I)
NORM = [(re.compile(r'0x[0-9a-fA-F]+'), '0x#'), (re.compile(r'\b[0-9a-fA-F]{8,}\b'), '#'),
        (re.compile(r'\d+(?:\.\d+)?'), '#'), (re.compile(r'[A-Za-z]:\\[^\s"\']+'), '<caminho>')]
STRONG = re.compile(r"\b(disabled|inactive|unsupported|unknown executable|mismatch|does not match|failed|failure|errors?|"
                    r"not activated|not the build|aborted|desligad\w+|falhou|erro|nao bate)\b", re.I)
LUA_ERR = re.compile(r'lua ERROR|attempt to (?:index|call|concatenate|compare|perform)|stack traceback', re.I)
MATCH_MARK = [re.compile(r'\b(\d{1,6}) v (\d{1,6}) ->\s*(.{0,60})'),
              re.compile(r'home(?:_team)?\s*[=:]\s*(\d{1,6})\b.{0,30}?away(?:_team)?\s*[=:]\s*(\d{1,6})\b(.{0,40})', re.I)]


def norm(t):
    for rx, rep in NORM:
        t = rx.sub(rep, t)
    return t[:160]


def parse(path):
    with open(path, 'rb') as f:
        raw = f.read()
    text = raw.decode('utf-8', 'replace')
    lines = text.splitlines()
    st = os.stat(path)
    ses = {'id': hashlib.sha256(raw).hexdigest()[:12], 'file': path, 'size': len(raw), 'mtime': int(st.st_mtime),
           'when': time.strftime('%Y-%m-%d %H:%M', time.localtime(st.st_mtime)), 'lines': len(lines),
           'sider': None, 'exe': None, 'modules': [], 'not_activated': [], 'problems': {}, 'matches': [],
           'sider_hooks': [], 'events': {}, 'tail': [], 'last_module': None, 'counts': {}, 'lua_errors': {}}
    cur = None
    mods = {}
    for n, line in enumerate(lines, 1):
        if not line:
            continue
        if LUA_ERR.search(line):
            # erro de Lua dentro de um modulo: o Sider apanha-o, mas o handler desse modulo nao acabou
            m = re.search(r'\[string "([^"]+)"\]:(\d+): (.*)', line)
            ev = re.search(r'from (?:module_)?(\w+)', line)
            key = ('%s:%s %s' % (m.group(1), m.group(2), m.group(3)[:120])) if m else line[:160]
            d = ses['lua_errors'].setdefault(key, {'n': 0, 'line': n, 'module': m.group(1) if m else None,
                                                   'at': int(m.group(2)) if m else None, 'event': ev.group(1) if ev else None,
                                                   'msg': (m.group(3) if m else line)[:240], 'after_match': None})
            d['n'] += 1
            if d['after_match'] is None and ses['matches']:
                d['after_match'] = '%d v %d' % (ses['matches'][-1]['home'], ses['matches'][-1]['away'])
        if line[0] == '[':
            j = line.find(']')
            if j > 0:
                mod = line[1:j]
                msg = line[j + 1:].strip()
                ses['counts'][mod] = ses['counts'].get(mod, 0) + 1
                ses['last_module'] = mod
                if PROBLEM.search(msg) and not NOT_PROBLEM.search(msg):
                    key = norm(msg)
                    d = ses['problems'].setdefault(mod, {})
                    if key not in d:
                        if len(d) >= 40:
                            continue
                        d[key] = {'n': 0, 'line': n, 'sample': msg[:240], 'strong': bool(STRONG.search(msg))}
                    d[key]['n'] += 1
                for rx in MATCH_MARK:
                    m = rx.search(msg)
                    if m:
                        ses['matches'].append({'line': n, 'home': int(m.group(1)), 'away': int(m.group(2)),
                                               'by': mod, 'info': m.group(3).strip()})
                        break
                continue
        if line.startswith('Sider DLL: version'):
            ses['sider'] = line.split('version', 1)[1].strip()
        elif line.startswith('Filename match:'):
            ses['exe'] = line.split(':', 1)[1].strip()
        elif line.startswith('Loading module:'):
            cur = line[len('Loading module:'):].strip().rstrip('.').strip()
            mods[cur] = {'name': cur, 'ok': False, 'line': n, 'events': []}
        elif line.startswith('OK: Lua module initialized:'):
            m = re.match(r'OK: Lua module initialized: (.+?) \(stack position: (\d+)\)', line)
            if m and m.group(1) in mods:
                mods[m.group(1)].update(ok=True, pos=int(m.group(2)))
            cur = None
        elif line.startswith('Registered for "'):
            ev = line.split('"')[1]
            if cur and cur in mods:
                mods[cur]['events'].append(ev)
        elif 'NOT activated' in line or 'init returned error' in line or line.startswith('PROBLEM') or 'Lua ERROR' in line \
                or line.startswith('ERROR'):
            ses['not_activated'].append({'line': n, 'text': line[:300], 'module': cur})
        elif line.startswith('hook_call: hooked at') or line.startswith('Found pattern'):
            m = re.search(r'at ([0-9A-Fa-f]{8,16})(?:\b.*target: ([0-9A-Fa-f]{8,16}))?', line)
            if m and len(ses['sider_hooks']) < 200:
                ses['sider_hooks'].append({'line': n, 'at': int(m.group(1), 16),
                                           'target': int(m.group(2), 16) if m.group(2) else None, 'text': line[:120]})
    ses['modules'] = sorted(mods.values(), key=lambda m: m['line'])
    for m in ses['modules']:
        for ev in m['events']:
            ses['events'].setdefault(ev, []).append(m['name'])
    ses['tail'] = [l[:240] for l in lines[-25:]]
    # jogos repetidos em linhas seguidas contam uma vez
    out, last = [], None
    for m in ses['matches']:
        k = (m['home'], m['away'], m['info'])
        if k != last:
            out.append(m)
        last = k
    ses['matches'] = out[:200]
    ses['n_ok'] = sum(1 for m in ses['modules'] if m['ok'])
    ses['n_fail'] = sum(1 for m in ses['modules'] if not m['ok'])
    return ses


def diff(a, b):
    """Problemas novos em b que nao estavam em a, os que desapareceram, e modulos novos/retirados."""
    pa = {(m, k) for m, d in a['problems'].items() for k in d}
    pb = {(m, k) for m, d in b['problems'].items() for k in d}
    ma = {m['name'] for m in a['modules']}
    mb = {m['name'] for m in b['modules']}
    ea, eb = set(a.get('lua_errors', {})), set(b.get('lua_errors', {}))
    return {'new': sorted(pb - pa), 'gone': sorted(pa - pb), 'mods_added': sorted(mb - ma), 'mods_removed': sorted(ma - mb),
            'still': len(pa & pb), 'lua_new': sorted(eb - ea), 'lua_gone': sorted(ea - eb)}
