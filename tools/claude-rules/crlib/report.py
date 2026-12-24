"""Relatorios em Markdown (portugues)."""
import time

PROBLEM_PT = {
    'padrao-ausente': 'procura bytes que nao existem no ficheiro do exe',
    'padrao-repetido': 'o padrao que procura existe mais de uma vez no exe',
    'bytes-diferentes': 'os bytes que espera num endereco nao sao os do nosso exe',
    'hash-de-outro-exe': 'aceita um SHA-256 de exe que nao e o nosso',
    'nenhum-hash-nosso': 'verifica o SHA-256 do exe e nenhum dos aceites e o nosso',
    'desalinhado': 'endereco que cai a meio de uma instrucao do nosso exe',
    'operando': 'aponta para o valor dentro de uma instrucao (normal quando se remenda uma constante)',
}
SERIOUS = ('bytes-diferentes', 'nenhum-hash-nosso', 'desalinhado')
FIT_PT = {'outro-exe': 'FEITO PARA OUTRO EXE', 'varias-versoes': 'traz tabelas para varias versoes do exe',
          'bate': 'bate com o nosso exe', 'sem-enderecos': 'nao usa enderecos fixos'}


def _va(hm_or_base, rva):
    return '0x%x' % (0x140000000 + rva)


def hookmap_md(hm, kb=None):
    mods = hm['modules']
    active = {k: v for k, v in mods.items() if v.get('ini') and v['ini']['active']}
    L = []
    A = L.append
    A('# Mapa de ganchos do FL27')
    A('')
    A('Gerado a %s pelo Claude Rules. So leitura: nada foi alterado no jogo.' % time.strftime('%Y-%m-%d %H:%M'))
    A('')
    A('- Exe: `%s` (%d bytes), SHA-256 `%s`' % (hm['exe']['name'], hm['exe']['size'], hm['exe']['sha256']))
    n_ini = len(hm['ini']['modules']) if hm.get('ini') else 0
    A('- sider.ini: %d linhas de modulo, %d ativas' % (n_ini, sum(1 for m in (hm['ini']['modules'] if hm.get('ini') else []) if m['active'])))
    A('- Ficheiros Lua lidos: %d (%d ativos no sider.ini), DLL de mods: %d' % (len(mods), len(active), len(hm['dlls'])))
    nsites = len(set(s['rva'] for r in mods.values() for s in r['sites'] if not s['comment']))
    ndoc = len(set(s['rva'] for r in mods.values() for s in r['sites'] if s['comment']))
    A('- Enderecos do jogo usados em codigo: %d; documentados em comentarios dos autores: %d' % (nsites, ndoc))
    A('')
    A('Como ler: "estatico" quer dizer lido nos ficheiros, sem correr o jogo. Um modulo pode falhar em jogo sem aparecer '
      'aqui (ganchos feitos dentro de DLL fechadas, por exemplo), e um aviso aqui pode ser inofensivo. '
      'A prova final e sempre o sider.log.')
    A('')
    # ---------------- problemas
    A('## 1. Os modulos ativos servem para o nosso exe?')
    A('')
    cnt = {}
    for r in active.values():
        cnt[r['verdict']['fit']] = cnt.get(r['verdict']['fit'], 0) + 1
    A(', '.join('%d %s' % (cnt[k], FIT_PT[k]) for k in ('bate', 'varias-versoes', 'outro-exe', 'sem-enderecos') if k in cnt) + '.')
    A('')
    A('"Feito para outro exe" quer dizer: o modulo tem enderecos fixos e nenhum deles cai onde devia no nosso exe '
      '(ou so aceita o SHA-256 de outro exe). Estes modulos carregam sem erro e depois nao fazem nada, ou desligam-se sozinhos.')
    A('')
    rows = [(rel, r) for rel, r in sorted(active.items(), key=lambda kv: kv[1]['ini']['order'] or 0)
            if r['verdict']['fit'] == 'outro-exe']
    if not rows:
        A('Nenhum modulo ativo esta nessa situacao.')
    else:
        A('| Modulo | Linha ini | Porque | Onde |')
        A('|---|---|---|---|')
        for rel, r in rows:
            ser = [p for p in r['verdict']['problems'] if p['type'] in SERIOUS]
            where = ', '.join(('L%d' % p['line']) + ((' ' + _va(hm, p['rva'])) if 'rva' in p else '') for p in ser[:4])
            if len(ser) > 4:
                where += ' (+%d)' % (len(ser) - 4)
            A('| `%s` %s | %s | %s | %s |' % (rel, r.get('version') or '', r['ini']['line'], r['verdict']['why'], where))
    A('')
    multi = [(rel, r) for rel, r in sorted(active.items()) if r['verdict']['fit'] == 'varias-versoes']
    if multi:
        A('Com tabelas para varias versoes do exe (normal; escolhem a certa ao arrancar): ' +
          ', '.join('`%s` (%s)' % (rel, r['verdict']['why']) for rel, r in multi))
        A('')
    absent = [(rel, r, [p for p in r['verdict']['problems'] if p['type'] == 'padrao-ausente']) for rel, r in sorted(active.items())]
    absent = [x for x in absent if x[2]]
    if absent:
        A('Procuram bytes que nao existem no ficheiro do exe (pode ser normal se o modulo procura em dados carregados '
          'ou depois de outro modulo ter mexido; e sinal de alarme se o modulo tambem se queixa no sider.log):')
        A('')
        for rel, r, ps in absent:
            A('- `%s`: %d padrao(oes), linhas %s' % (rel, len(ps), ', '.join(str(p['line']) for p in ps[:8]) + (' ...' if len(ps) > 8 else '')))
        A('')
    good = [(rel, r['verdict']['pairs_ok']) for rel, r in active.items() if r['verdict']['pairs_ok']]
    good.sort(key=lambda x: -x[1])
    if good:
        A('Pontos confirmados byte a byte (endereco e bytes esperados iguais aos do exe): ' + ', '.join('`%s` %d' % g for g in good[:40]))
        A('')
    # ---------------- choques
    sh = hm['shared_funcs']
    A('## 2. Funcoes do jogo tocadas por mais de um modulo ativo')
    A('')
    direct = [s for s in sh if s['direct']]
    A('%d funcoes partilhadas; em %d delas dois modulos mexem a menos de 16 bytes um do outro (choque direto possivel). '
      'Muitas sao pares do mesmo autor que se coordenam; as que interessam sao as de autores diferentes.' % (len(sh), len(direct)))
    A('')
    A('| Funcao | Classe (RTTI) | Modulos e enderecos | Direto |')
    A('|---|---|---|---|')
    for s in sh[:60]:
        us = '; '.join('`%s` %s' % (m, ' '.join(_va(hm, r) for r in v[:3]) + (' ...' if len(v) > 3 else ''))
                       for m, v in sorted(s['users'].items()))
        A('| %s | %s | %s | %s |' % (_va(hm, s['func']), s['cls'] or '', us, 'SIM' if s['direct'] else ''))
    if len(sh) > 60:
        A('')
        A('(+%d no ficheiro kb/hookmap/latest.json)' % (len(sh) - 60))
    A('')
    # ---------------- cadeias de eventos
    A('## 3. Cadeias de eventos do Sider (ordem do sider.ini)')
    A('')
    A('Quando o jogo dispara um evento, o Sider chama os modulos por esta ordem. Num crash dentro de um evento, '
      'o culpado esta entre o ultimo modulo que escreveu no log e os seguintes da cadeia.')
    A('')
    for ev, lst in sorted(hm['chains'].items(), key=lambda kv: -len(kv[1])):
        A('- **%s** (%d): %s' % (ev, len(lst), ', '.join(lst) if len(lst) <= 12 else ', '.join(lst[:12]) + ', ... (+%d)' % (len(lst) - 12)))
    A('')
    # ---------------- handlers anonimos
    A('## 4. Handlers anonimos (padrao do crash sider.dll+0x2ff8)')
    A('')
    an = [(rel, r) for rel, r in mods.items() if r['anon_handlers']]
    if not an:
        A('Nenhum modulo regista funcoes anonimas.')
    else:
        A('| Modulo | Ativo | Eventos |')
        A('|---|---|---|')
        for rel, r in sorted(an, key=lambda x: not (x[1].get('ini') and x[1]['ini']['active'])):
            A('| `%s` | %s | %s |' % (rel, 'sim' if r.get('ini') and r['ini']['active'] else 'nao',
                                      ', '.join('%s (L%d)' % (h['event'], h['line']) for h in r['anon_handlers'][:8])))
    A('')
    # ---------------- ficheiros partilhados
    A('## 5. Ficheiros do jogo mencionados por mais de um modulo ativo')
    A('')
    sf = hm['shared_files']
    if not sf:
        A('Nenhum caminho literal em comum. (Muitos modulos constroem os caminhos em tempo de execucao; esses nao aparecem aqui.)')
    else:
        A('Ganha o primeiro da lista (ordem do sider.ini), se devolver um ficheiro que existe.')
        A('')
        for g, lst in sorted(sf.items())[:50]:
            A('- `%s`: %s' % (g, ', '.join(lst)))
        if len(sf) > 50:
            A('- (+%d)' % (len(sf) - 50))
    A('')
    # ---------------- DLL
    A('## 6. DLL dos mods')
    A('')
    A('| DLL | Tamanho | Compilada | Enderecos do exe la dentro | Imports a notar |')
    A('|---|---|---|---|---|')
    for rel, d in sorted(hm['dlls'].items()):
        if 'error' in d:
            A('| `%s` | - | - | - | erro: %s |' % (rel, d['error']))
            continue
        A('| `%s` | %d | %s | %d | %s |' % (rel, d['size'], d['built'][:10], len(d['consts']), ', '.join(d['notable'][:8])))
    A('')
    # ---------------- riscos
    A('## 7. Sinais a ter em conta ao avaliar um mod')
    A('')
    any_r = False
    for rel, r in sorted(mods.items()):
        for k in r['risks']:
            if k['what'].startswith('usa pcall'):
                continue
            any_r = True
            A('- `%s` L%d: %s%s' % (rel, k['line'], k['what'], '' if r.get('ini') and r['ini']['active'] else ' (modulo nao ativo)'))
    if not any_r:
        A('Nada a assinalar.')
    A('')
    ob = [rel for rel, r in mods.items() if r['kind'] != 'lua']
    A('Modulos que nao se conseguem ler por inteiro (compilados ou ofuscados): %s' % (', '.join('`%s`' % o for o in sorted(ob)) or 'nenhum'))
    A('')
    return '\n'.join(L)


def dump_md(info):
    L = []
    A = L.append
    e = info['exc']
    A('# Crash: %s' % info['file'])
    A('')
    A('- Quando: %s' % info['when'])
    A('- Excecao: `0x%08x` %s em **%s**%s' % (e['code'], e.get('name') or '', info['where'],
                                             (' (%s de `0x%x`)' % (e['access'], e['bad_address'])) if 'access' in e else ''))
    if info.get('func'):
        A('- Funcao: %s' % info['func'])
    A('- Registos: ' + ' '.join('%s=%x' % (k, v) for k, v in e['regs'].items() if k not in ('eflags',)))
    A('- Memoria guardada no dump: %d MB em %d blocos, %d modulos, %d threads' % (info['mem_mb'], info['regions'], info['nmods'], info['nthreads']))
    A('')
    A('## Pilha de chamadas')
    A('')
    A('| # | Endereco | Como | Funcao / notas |')
    A('|---|---|---|---|')
    for i, f in enumerate(info['frames']):
        A('| %d | `%s` | %s | %s |' % (i, f['label'], {'crash': 'ponto do crash', 'unwind': 'desenrolado', 'scan': 'varrimento verificado',
                                                    'scan?': 'varrimento (nao verificado)'}[f['how']], f.get('note') or ''))
    A('')
    if info.get('hints'):
        A('## Pistas')
        A('')
        for h in info['hints']:
            A('- ' + h)
        A('')
    if info.get('strings'):
        A('## Textos apontados pela pilha')
        A('')
        for off, addr, s in info['strings'][:40]:
            A('- rsp+0x%x -> `%s`' % (off, s[:100]))
        A('')
    non_ms = info.get('third_party') or []
    if non_ms:
        A('## Modulos carregados que nao sao do Windows')
        A('')
        A(', '.join('`%s`' % m for m in non_ms))
        A('')
    return '\n'.join(L)


def session_md(ses, prev=None, d=None):
    L = []
    A = L.append
    A('# Sessao do Sider %s (%s)' % (ses['id'], ses['when']))
    A('')
    A('- Sider %s, exe `%s`, %d linhas' % (ses['sider'], ses['exe'], ses['lines']))
    A('- Modulos: %d carregaram, %d nao' % (ses['n_ok'], ses['n_fail']))
    A('- Jogos vistos: %d' % len(ses['matches']))
    A('- Ultimo modulo a escrever: `%s`' % ses['last_module'])
    A('')
    le = ses.get('lua_errors') or {}
    if le:
        A('## Erros de Lua durante a sessao')
        A('')
        A('Quando um modulo da erro a meio de um handler, o Sider segue em frente mas esse modulo nao acabou o que estava a fazer nesse momento.')
        A('')
        A('| Modulo e linha | Evento | Vezes | Erro | 1.a vez (linha do log, jogo anterior) |')
        A('|---|---|---|---|---|')
        for k, v in sorted(le.items(), key=lambda kv: kv[1]['line']):
            A('| `%s`:%s | %s | %d | %s | L%d, %s |' % (v['module'] or '?', v['at'] or '?', v['event'] or '', v['n'],
                                                     v['msg'].replace('|', '/')[:160], v['line'], v['after_match'] or '-'))
        A('')
    if ses['not_activated']:
        A('## Erros de arranque')
        A('')
        for x in ses['not_activated'][:30]:
            A('- L%d `%s`: %s' % (x['line'], x.get('module') or '', x['text']))
        A('')
    if d:
        A('## Diferencas para a sessao anterior (%s, %s)' % (prev['id'], prev['when']))
        A('')
        for k in d.get('lua_new', []):
            A('- ERRO DE LUA NOVO: `%s`' % k)
        for k in d.get('lua_gone', []):
            A('- erro de Lua que ja nao aparece: `%s`' % k)
        A('- Problemas novos: %d; desapareceram: %d; mantem-se: %d' % (len(d['new']), len(d['gone']), d['still']))
        for m, k in d['new'][:40]:
            A('  - NOVO `%s`: %s' % (m, k))
        for m, k in d['gone'][:40]:
            A('  - ja nao aparece `%s`: %s' % (m, k))
        if d['mods_added']:
            A('- Modulos novos: ' + ', '.join('`%s`' % x for x in d['mods_added']))
        if d['mods_removed']:
            A('- Modulos que sairam: ' + ', '.join('`%s`' % x for x in d['mods_removed']))
        A('')
    A('## Mensagens de problema por modulo')
    A('')
    for mod, dd in sorted(ses['problems'].items(), key=lambda kv: (-sum(1 for v in kv[1].values() if v.get('strong')), kv[0].lower())):
        A('**%s**' % mod)
        for k, v in sorted(dd.items(), key=lambda kv: (not kv[1].get('strong'), kv[1]['line']))[:8]:
            A('- %sL%d (x%d): %s' % ('FALHA ' if v.get('strong') else '', v['line'], v['n'], v['sample'].replace('|', '/')))
        if len(dd) > 8:
            A('- (+%d tipos de mensagem)' % (len(dd) - 8))
        A('')
    if ses['matches']:
        A('## Jogos')
        A('')
        for m in ses['matches'][:40]:
            A('- L%d: %d v %d %s (`%s`)' % (m['line'], m['home'], m['away'], m['info'], m['by']))
        A('')
    A('## Fim do log')
    A('')
    A('```')
    L.extend(ses['tail'][-15:])
    A('```')
    return '\n'.join(L)
