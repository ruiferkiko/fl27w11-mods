"""Base de conhecimento em ficheiros de texto (fonte de verdade; legivel e comparavel entre sessoes).

  kb/symbols.tsv      nomes dados a enderecos, com a origem e como se sabe
  kb/notes.jsonl      notas datadas (descobertas, decisoes), uma por linha
  kb/sessions/        resumo de cada sider.log lido
  kb/dumps/           resumo de cada crash analisado
  kb/hookmap/         mapa de ganchos de cada varredura
  kb/snapshots/       impressoes digitais da pasta do jogo (o que mudou entre datas)
  kb/patches/         remendos nossos (declarativos)
"""
import hashlib
import json
import os
import time

HOW = ('lido-no-descompilador', 'confirmado-em-assembly', 'visto-em-execucao', 'inferido', 'dito-por-mod', 'nota-antiga')


class KB:
    def __init__(self, home):
        self.home = home
        self.dir = os.path.join(home, 'kb')
        for d in ('sessions', 'dumps', 'hookmap', 'snapshots', 'patches'):
            os.makedirs(os.path.join(self.dir, d), exist_ok=True)
        self.sym_path = os.path.join(self.dir, 'symbols.tsv')
        self.notes_path = os.path.join(self.dir, 'notes.jsonl')

    # ---- simbolos
    def symbols(self):
        out = []
        if os.path.exists(self.sym_path):
            with open(self.sym_path, encoding='utf-8') as f:
                for line in f:
                    line = line.rstrip('\n')
                    if not line or line.startswith('#'):
                        continue
                    p = line.split('\t')
                    p += [''] * (7 - len(p))
                    try:
                        out.append({'image': p[0], 'rva': int(p[1], 16), 'name': p[2], 'kind': p[3], 'source': p[4],
                                    'how': p[5], 'note': p[6]})
                    except ValueError:
                        continue
        return out

    def add_symbol(self, image, rva, name, kind='func', source='', how='inferido', note=''):
        new = not os.path.exists(self.sym_path)
        for s in self.symbols():
            if s['image'] == image and s['rva'] == rva and s['name'] == name:
                return False
        with open(self.sym_path, 'a', encoding='utf-8') as f:
            if new:
                f.write('# imagem\trva\tnome\ttipo\torigem\tcomo-se-sabe\tnota\n')
            f.write('\t'.join([image, '0x%x' % rva, name, kind, source, how, note.replace('\t', ' ').replace('\n', ' ')]) + '\n')
        return True

    def symbols_at(self, image, rva, around=0):
        return [s for s in self.symbols() if s['image'] == image and abs(s['rva'] - rva) <= around]

    # ---- notas
    def add_note(self, subject, text, tags=(), how='inferido', by='claude'):
        rec = {'ts': time.strftime('%Y-%m-%d %H:%M'), 'subject': subject, 'tags': list(tags), 'how': how, 'by': by, 'text': text}
        with open(self.notes_path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(rec, ensure_ascii=False) + '\n')
        return rec

    def notes(self):
        out = []
        if os.path.exists(self.notes_path):
            with open(self.notes_path, encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        try:
                            out.append(json.loads(line))
                        except ValueError:
                            pass
        return out

    # ---- json generico
    def save(self, kind, name, obj):
        p = os.path.join(self.dir, kind, name + '.json')
        tmp = p + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, indent=1, default=_default)
        os.replace(tmp, p)
        return p

    def load(self, kind, name):
        p = os.path.join(self.dir, kind, name + '.json')
        if not os.path.exists(p):
            return None
        with open(p, encoding='utf-8') as f:
            return json.load(f)

    def list(self, kind):
        d = os.path.join(self.dir, kind)
        return sorted(f[:-5] for f in os.listdir(d) if f.endswith('.json'))


def _default(o):
    if isinstance(o, (set, frozenset)):
        return sorted(o)
    if isinstance(o, bytes):
        return o.hex()
    raise TypeError(type(o))


def sha256_file(path, limit=None):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        n = 0
        while True:
            b = f.read(1 << 20)
            if not b:
                break
            h.update(b)
            n += len(b)
            if limit and n >= limit:
                break
    return h.hexdigest()


def snapshot(game_dir, label='', hash_exe=True):
    """Impressao digital de SiderAddons: modulos (sha256), ficheiros da raiz e, das pastas grandes
    (content, livecpk), so o inventario de nomes de 1.o nivel com numero de ficheiros e tamanho."""
    sa = os.path.join(game_dir, 'SiderAddons')
    snap = {'taken': time.strftime('%Y-%m-%d %H:%M:%S'), 'label': label, 'game': game_dir, 'files': {}, 'trees': {}}
    mod_dir = os.path.join(sa, 'modules')
    for root, _, files in os.walk(mod_dir):
        for fn in files:
            p = os.path.join(root, fn)
            rel = 'modules\\' + os.path.relpath(p, mod_dir).replace('/', '\\')
            st = os.stat(p)
            snap['files'][rel] = {'sha': sha256_file(p)[:16], 'size': st.st_size, 'mtime': int(st.st_mtime)}
    if os.path.isdir(sa):
        for fn in os.listdir(sa):
            p = os.path.join(sa, fn)
            if os.path.isfile(p) and os.path.getsize(p) < (8 << 20) and not fn.lower().startswith('sider.ini.') \
                    and not fn.lower().endswith(('.log', '.cache')):
                st = os.stat(p)
                snap['files'][fn] = {'sha': sha256_file(p)[:16], 'size': st.st_size, 'mtime': int(st.st_mtime)}
        for tree in ('content', 'livecpk'):
            td = os.path.join(sa, tree)
            if not os.path.isdir(td):
                continue
            for name in sorted(os.listdir(td)):
                p = os.path.join(td, name)
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                snap['trees'][tree + '\\' + name] = {'mtime': int(st.st_mtime), 'dir': os.path.isdir(p),
                                                    'size': st.st_size if os.path.isfile(p) else None}
    for fn in os.listdir(game_dir):
        p = os.path.join(game_dir, fn)
        if os.path.isfile(p) and fn.lower().endswith(('.exe', '.dll', '.ini', '.addon64')):
            st = os.stat(p)
            big = st.st_size > (64 << 20)
            snap['files']['..\\' + fn] = {'sha': (sha256_file(p)[:16] if (hash_exe or not big) else None),
                                          'size': st.st_size, 'mtime': int(st.st_mtime)}
    return snap


def snapshot_diff(a, b):
    fa, fb = a['files'], b['files']
    ta, tb = a.get('trees', {}), b.get('trees', {})
    return {'added': sorted(set(fb) - set(fa)), 'removed': sorted(set(fa) - set(fb)),
            'changed': sorted(k for k in set(fa) & set(fb)
                              if (fa[k]['sha'] and fb[k]['sha'] and fa[k]['sha'] != fb[k]['sha']) or fa[k]['size'] != fb[k]['size']),
            'trees_added': sorted(set(tb) - set(ta)), 'trees_removed': sorted(set(ta) - set(tb)),
            'trees_touched': sorted(k for k in set(ta) & set(tb) if ta[k]['mtime'] != tb[k]['mtime'])}
