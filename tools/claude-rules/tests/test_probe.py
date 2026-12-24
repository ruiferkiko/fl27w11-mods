import ctypes, os, sys, time, re, subprocess
ctypes.CDLL('/tmp/shim/shim.so', mode=ctypes.RTLD_GLOBAL)
try:
    import lupa.luajit21 as lupa
except ImportError:
    import lupa.luajit20 as lupa
L = lupa.LuaRuntime(unpack_returned_tuples=True)
print('runtime', L.eval('jit and jit.version or _VERSION'))
src = open('/home/user/cr/probe/cr_probe.lua', encoding='utf-8').read().replace('"C:\\\\FL27Tools\\\\claude-rules\\\\live\\\\"', '"/tmp/live/"')
assert '/tmp/live/' in src
for f in os.listdir('/tmp/live'): os.remove('/tmp/live/' + f)
L.execute('ffi = require("ffi"); LOG = {}; function log(s) LOG[#LOG+1] = s; print("[log] " .. s) end; memory = { write = function(a, s) ffi.copy(ffi.cast("char*", a), s, #s) end }')
L.execute('H = {}; CTX = { tournament_id = 17, stadium = 9, register = function(ev, fn) assert(type(fn) == "function"); H[ev] = fn end }')
mod = L.execute(src)
L.globals().M = mod
L.execute('M.init(CTX)')
# memoria de teste
L.execute('BUF = ffi.new("uint8_t[64]"); for i = 0, 63 do BUF[i] = i end; F = ffi.new("float[1]", 3.5); P = ffi.new("uint64_t[1]"); P[0] = ffi.cast("uint64_t", ffi.cast("void*", BUF)); ADDR = tonumber(ffi.cast("uint64_t", ffi.cast("void*", BUF))); FADDR = tonumber(ffi.cast("uint64_t", ffi.cast("void*", F))); PADDR = tonumber(ffi.cast("uint64_t", ffi.cast("void*", P)))')
g = L.globals()
addr, faddr, paddr = int(g.ADDR), int(g.FADDR), int(g.PADDR)
frame = L.eval('H.display_frame')
def frames(n, sleep=0.0):
    for _ in range(n):
        frame()
        if sleep: time.sleep(sleep)
frames(40)
st = dict(l.strip().split('=', 1) for l in open('/tmp/live/state.txt'))
print('state', st)
tok = st['token']
cid = [100]
def send(text, nframes=40, sleep=0.0):
    cid[0] += 1
    open('/tmp/live/cmd.txt', 'w').write('token %s\n%d %s\n' % (tok, cid[0], text))
    frames(nframes, sleep)
    out = open('/tmp/live/out.txt').read()
    m = re.search(r'#BEGIN %d [^\n]*\n(.*?)\n?#END %d (ok|erro)' % (cid[0], cid[0]), out, re.S)
    print('>>', text, '=>', (m.group(2), m.group(1).split('\n')) if m else 'SEM RESPOSTA')
    return m
send('ping')
send('r 0x%x 20' % addr)
send('t f32 0x%x' % faddr)
send('t u32 0x%x 4' % paddr)          # [P]+4 -> bytes 4..7 = 0x07060504
send('t u64 0x%x' % paddr)
send('r 0x1000 8')
send('r 0x7fff00000000 8')
send('t u8 0x12345678 0 0')
send('whois 0x%x' % addr)
send('watch w1 u8 0x%x 1' % addr)
L.execute('BUF[0] = 9'); frames(3); L.execute('BUF[0] = 11'); frames(3)
send('watches w1')
send('frames 0.2 w1', nframes=120, sleep=0.004)
send('find 08090a0b 0x%x 0x%x' % (addr, addr + 64))
send('write 0x%x ff 0b' % addr)
send('mark ola mundo')
send('nada')
send('unwatch all'); send('watches')
# pedido de outra sessao: ignorado
open('/tmp/live/cmd.txt', 'w').write('token outra\n999 ping\n'); frames(40)
print('ignorado:', '#BEGIN 999' not in open('/tmp/live/out.txt').read())
L.eval('H.set_teams')(g.CTX, 2577, 5738); L.eval('H.after_set_conditions')(g.CTX); L.eval('H.context_reset')(g.CTX)
print(open('/tmp/live/blackbox.log').read())
