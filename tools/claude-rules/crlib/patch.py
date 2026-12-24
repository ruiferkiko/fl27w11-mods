"""Bancada de remendos nossos: descrever, verificar contra o exe e contra os outros mods, e gerar um
modulo Lua do Sider que aplica o remendo EM MEMORIA (o ficheiro FL_2027.exe nunca e alterado).

Formato (kb/patches/<nome>.json):
{
  "name": "exemplo", "version": "0.1", "why": "o que faz e porque",
  "exe_sha256": "ef263e85...",
  "edits": [ {"at": "0x14044d59e", "expect": "498bcf", "write": "909090", "note": "..."} ]
}
"""
import re


def _hex(s):
    return bytes.fromhex(re.sub(r'[\s,]', '', s))


def check(spec, img, hookmap=None):
    """Devolve (ok, linhas). Nada e escrito."""
    out = []
    ok = True
    if spec.get('exe_sha256') and spec['exe_sha256'] != img.sha:
        ok = False
        out.append('ERRO  o remendo foi feito para outro exe (%s...), o nosso e %s...' % (spec['exe_sha256'][:12], img.sha[:12]))
    spans = []
    sites = {}
    if hookmap:
        for rel, rec in hookmap['modules'].items():
            if not (rec.get('ini') and rec['ini']['active']):
                continue
            for s in rec['sites']:
                if not s['comment']:
                    sites.setdefault(s['rva'], set()).add(rel)
    for i, e in enumerate(spec.get('edits', []), 1):
        rva = img.pe.to_rva(int(e['at'], 16))
        want, new = _hex(e['expect']), _hex(e['write'])
        tag = 'edicao %d @ %s' % (i, img.fmt(rva))
        got = bytes(img.pe.read(rva, len(want)))
        if len(want) != len(new):
            ok = False
            out.append('ERRO  %s: expect tem %d bytes e write tem %d' % (tag, len(want), len(new)))
        if got != want:
            ok = False
            out.append('ERRO  %s: o exe tem %s, esperava-se %s' % (tag, got.hex(), want.hex()))
        else:
            out.append('ok    %s: bytes esperados presentes (%s)' % (tag, want.hex()))
        if img.is_code(rva):
            b0, ins0 = img.on_boundary(rva)
            b1, _ = img.on_boundary(rva + len(want))
            f = img.func_of(rva)
            fe = img.func_of(rva + len(want) - 1)
            if b0 is False:
                out.append('aviso %s: comeca dentro de uma instrucao (%s) - so e correto se for para mudar um operando'
                           % (tag, ('%s %s' % (ins0[2], ins0[3])) if ins0 else '?'))
            if b1 is False:
                out.append('aviso %s: acaba a meio de uma instrucao - confirmar que o resto fica valido' % tag)
            if f and fe and f[0] != fe[0]:
                ok = False
                out.append('ERRO  %s: atravessa o fim de uma funcao' % tag)
            if f:
                for r, who in sorted(sites.items()):
                    if f[0] <= r < f[1]:
                        near = rva - 16 <= r < rva + len(want) + 16
                        out.append('%s %s: %s tambem toca nesta funcao (%s)%s'
                                   % ('ERRO ' if near else 'aviso', tag, ', '.join(sorted(who)), img.fmt(r),
                                      ' - CHOQUE DIRETO' if near else ''))
                        if near:
                            ok = False
        for a, b, j in spans:
            if rva < b and a < rva + len(want):
                ok = False
                out.append('ERRO  %s: sobrepoe-se a edicao %d' % (tag, j))
        spans.append((rva, rva + len(want), i))
    return ok, out


def preview(spec, img):
    """Desmontagem antes/depois de cada edicao (em memoria; nada e escrito)."""
    from .atlas import get_capstone
    cs = get_capstone()
    out = []
    if cs is None:
        return ['(capstone em falta: sem pre-visualizacao)']
    md = cs.Cs(cs.CS_ARCH_X86, cs.CS_MODE_64)
    for i, e in enumerate(spec.get('edits', []), 1):
        rva = img.pe.to_rva(int(e['at'], 16))
        new = _hex(e['write'])
        b0, ins0 = img.on_boundary(rva)
        start = rva if b0 or not ins0 else ins0[0]
        n = (rva - start) + len(new) + 24
        before = bytes(img.pe.read(start, n))
        after = bytearray(before)
        after[rva - start:rva - start + len(new)] = new
        out.append('--- edicao %d @ %s%s' % (i, img.fmt(rva), (' (' + e['note'] + ')') if e.get('note') else ''))
        for title, blob in (('antes ', before), ('depois', bytes(after))):
            k = 0
            for a, sz, mn, ops in md.disasm_lite(blob, start):
                if mn[0] in 'cj' and ops.startswith('0x'):
                    ops = img.fmt(int(ops, 16))
                out.append('  %s  %s  %-8s %s' % (title, img.fmt(a), mn, ops))
                k += 1
                if a + sz >= rva + len(new) + 8 or k > 14:
                    break
    return out


LUA = r'''--[[
    %(name)s %(version)s  -  remendo em memoria gerado pelo Claude Rules (FL27)
    %(why)s

    O ficheiro FL_2027.exe nunca e alterado. Cada ponto so e escrito se os bytes do jogo forem os esperados;
    se um unico ponto nao bater, nada e escrito. O que aconteceu fica no sider.log.
    exe: %(sha)s
]]--
local m = { version = "%(version)s", name = "%(name)s" }
local ENABLED = true
local BASE = 0x140000000
local EDITS = {
%(edits)s
}

local function tohex(s)
    local t = {}
    for i = 1, #s do t[i] = string.format("%%02x", s:byte(i)) end
    return table.concat(t, " ")
end

local function apply()
    local todo = {}
    for i = 1, #EDITS do
        local e = EDITS[i]
        local cur = memory.read(BASE + e.rva, #e.expect)
        if cur == e.write then
            log(string.format("%%s: ponto %%d (0x%%x) ja estava aplicado", m.name, i, BASE + e.rva))
        elseif cur == e.expect then
            todo[#todo + 1] = e
        else
            log(string.format("%%s: ponto %%d (0x%%x) nao bate: tem [%%s], esperava [%%s]. NADA foi alterado.",
                m.name, i, BASE + e.rva, tohex(cur or ""), tohex(e.expect)))
            return false
        end
    end
    for i = 1, #todo do
        memory.write(BASE + todo[i].rva, todo[i].write)
    end
    log(string.format("%%s %%s: %%d ponto(s) aplicado(s) de %%d", m.name, m.version, #todo, #EDITS))
    return true
end

function m.init(ctx)
    if not ENABLED then
        log(m.name .. ": desligado (ENABLED = false)")
        return
    end
    apply()
end

return m
'''


def emit(spec, img):
    def esc(b):
        return ''.join('\\x%02x' % c for c in b)
    rows = []
    for e in spec['edits']:
        rva = img.pe.to_rva(int(e['at'], 16))
        rows.append('    { rva = 0x%x, expect = "%s", write = "%s" },%s'
                    % (rva, esc(_hex(e['expect'])), esc(_hex(e['write'])), ('  -- ' + e['note']) if e.get('note') else ''))
    return LUA % {'name': spec['name'], 'version': spec.get('version', '0.1'),
                  'why': spec.get('why', '').replace(']]', '] ]'), 'sha': img.sha, 'edits': '\n'.join(rows)}
