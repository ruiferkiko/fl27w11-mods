# gravador da sonda (0.2.0): auto.txt, vigias com "rec", enderecos j@, limite de tempestade
import ctypes, os, re, time
ctypes.CDLL('/tmp/shim/shim.so', mode=ctypes.RTLD_GLOBAL)
try:
    import lupa.luajit21 as lupa
except ImportError:
    import lupa.luajit20 as lupa
L = lupa.LuaRuntime(unpack_returned_tuples=True)
src = open('/home/user/cr/probe/cr_probe.lua', encoding='utf-8').read().replace('"C:\\\\FL27Tools\\\\claude-rules\\\\live\\\\"', '"/tmp/live/"')
assert '/tmp/live/' in src
os.makedirs('/tmp/live', exist_ok=True)
for f in os.listdir('/tmp/live'): os.remove('/tmp/live/' + f)
L.execute('ffi = require("ffi"); function log(s) print("[log] " .. s) end; memory = { write = function(a, s) ffi.copy(ffi.cast("char*", a), s, #s) end }')
L.execute('H = {}; CTX = { tournament_id = 17, stadium = 9, register = function(ev, fn) assert(type(fn) == "function"); H[ev] = fn end }')
L.execute('''BUF = ffi.new("uint8_t[64]"); BUF[0] = 5
JB = ffi.new("uint8_t[64]"); JB[0] = 0xE9; JB[1] = 11; JB[2] = 0; JB[3] = 0; JB[4] = 0; JB[32] = 7
PB = ffi.new("uint64_t[2]"); PB[0] = ffi.cast("uint64_t", ffi.cast("void*", BUF))
ffi.copy(JB + 40, ffi.cast("void*", PB), 8)      -- em JB+40 fica um ponteiro para BUF
ADDR = tonumber(ffi.cast("uint64_t", ffi.cast("void*", BUF))); JADDR = tonumber(ffi.cast("uint64_t", ffi.cast("void*", JB)))''')
g = L.globals()
addr, jaddr = int(g.ADDR), int(g.JADDR)
open('/tmp/live/auto.txt', 'w').write('''# vigias de arranque (teste)
watch a1 u8 0x%x 1 rec
watch a2 u8 j@0x%x+0x10 1 rec
watch a3 u8 j@0x%x+0x18 1 0x3 rec
watch a4 u8 0x%x 1
write 0x%x ff 05
r 0x%x 8
watch mau u8 j@zzz 1 rec
mark arranque do teste
''' % (addr, jaddr, jaddr, addr + 1, addr, addr))
mod = L.execute(src)
g.M = mod
L.execute('M.init(CTX)')
frame = L.eval('H.display_frame')
def frames(n):
    for _ in range(n): frame()
def rec(): 
    return open('/tmp/live/rec.log').read().split('\n') if os.path.exists('/tmp/live/rec.log') else []
ok = True
def check(name, cond):
    global ok
    print(('OK   ' if cond else 'FALHA') + ' ' + name)
    ok = ok and cond
frames(60)
r = rec()
check('auto: a1 primeira leitura gravada', any('a1=5 (primeira leitura)' in l for l in r))
check('auto: a2 por salto j@ le JB[32]=7', any('a2=7 (primeira leitura)' in l for l in r))
check('auto: a3 salto + ponteiro + 3 le BUF[3]', any('a3=0 (primeira leitura)' in l for l in r))
check('vigia sem rec nao e gravada', not any(l.split(' f=')[-1].split(' ', 1)[-1].startswith('a4=') for l in r if ' f=' in l))
bb = open('/tmp/live/blackbox.log').read()
check('auto: write recusado', 'AUTO recusado (so watch, unwatch e mark): write' in bb)
check('auto: r recusado', 'AUTO recusado (so watch, unwatch e mark): r ' in bb)
check('auto: endereco mau da erro', 'AUTO ERRO: watch mau' in bb)
check('BUF[0] intacto (nada escrito)', int(L.eval('BUF[0]')) == 5)
L.execute('BUF[0] = 3'); frames(2); L.execute('BUF[0] = 5'); frames(60)
r = rec()
check('mudanca 5->3 gravada', any('a1=3 (era 5)' in l for l in r))
check('mudanca 3->5 gravada', any('a1=5 (era 3)' in l for l in r))
check('linhas com data, hora e frame', all(re.match(r'\d{4}-\d\d-\d\d \d\d:\d\d:\d\d f=\d+ ', l) for l in r if l and not l.startswith('...')))
L.execute('JB[0] = 0x90'); frames(40)            # o gancho desaparece
r = rec()
check('salto desaparecido -> ilegivel', any('a2=ilegivel (era 7)' in l for l in r))
L.execute('JB[0] = 0xE9'); frames(40)
check('salto de volta -> valor', any('a2=7 (era ilegivel)' in l for l in rec()))
L.eval('H.set_teams')(g.CTX, 105, 106); L.eval('H.after_set_conditions')(g.CTX); frames(2)
check('marcos do jogo no gravador', any('== EQUIPAS 105 v 106' in l for l in rec()) and any('== JOGO A CARREGAR' in l for l in rec()))
n0 = len(rec())
for i in range(400):
    L.execute('BUF[0] = %d' % (i % 2)); frame()
frames(40)
r = rec()
check('tempestade: vigia desligada do gravador', any('a1 muda demasiado' in l for l in r))
check('tempestade: no maximo ~REC_STORM linhas a mais', len(r) - n0 < 140)
L.eval('H.after_set_conditions')(g.CTX); frames(700); L.execute('BUF[0] = 42'); frames(40)
check('jogo novo: a vigia calada volta a gravar', any('a1=42' in l for l in rec()))
st = dict(l.strip().split('=', 1) for l in open('/tmp/live/state.txt'))
tok = st['token']
open('/tmp/live/cmd.txt', 'w').write('token %s\n1 watches all 3\n' % tok); frames(40)
out = open('/tmp/live/out.txt').read()
print(out[:700])
check('watches mostra o salto resolvido', 'j@0x%x+16 -> 0x%x' % (jaddr, jaddr + 32) in out)
check('state tem rec_lines', 'rec_lines' in st and st['version'] == '0.2.0')
t0 = time.time()
for _ in range(20000): frame()
dt = time.time() - t0
print('20000 frames com 4 vigias: %.1f us por frame' % (dt / 20000 * 1e6))
print('TUDO OK' if ok else 'HA FALHAS')
