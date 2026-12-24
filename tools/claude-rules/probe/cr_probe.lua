--[[
    cr_probe.lua  -  Claude Rules: sonda ao vivo do FL27 (modulo do Sider)

    O que faz
      Da ao Claude uma forma de olhar para dentro do jogo ENQUANTO ele corre, sem ninguem ter de fazer testes a mao:
      - responde a pedidos de leitura deixados em  C:\FL27Tools\claude-rules\live\cmd.txt
        (ler memoria, seguir ponteiros, vigiar um valor, medir tempos de frame, saber a que DLL pertence um endereco);
      - mantem um "estou vivo" em state.txt (de 10 em 10 s) com os FPS e o jogo em curso;
      - caixa negra: escreve UMA linha com data e hora em blackbox.log quando se escolhem as equipas, quando o jogo
        comeca a carregar e quando se sai do jogo (o sider.log nao tem horas e e apagado a cada arranque).

    O que NAO faz
      - nao escreve em disco durante o jogo corrido: so nos momentos acima e quando ha um pedido;
      - nao altera a memoria do jogo. A escrita existe (comando "write") mas vem desligada: ALLOW_WRITE = false.
        Aviso: com ALLOW_WRITE = true, quem conseguir escrever na pasta live passa a poder mexer na memoria do jogo.
      - nao usa funcoes anonimas como handlers (crash sider.dll+0x2ff8) nem pcall.

    Instalacao (so a conversa mestre): copiar para SiderAddons\modules e por   lua.module = "cr_probe.lua"
    como ULTIMA linha de modulos do sider.ini (depois do globo_nosso.lua). Precisa do memwrite-fix.lua em primeiro.
    Para desligar: comentar a linha. Para o calar sem o tirar: ENABLED = false.
]]--

local m = { version = "0.1.0", name = "cr_probe" }

local ENABLED      = true
local LIVE_DIR     = "C:\\FL27Tools\\claude-rules\\live\\"
local ALLOW_WRITE  = false     -- ver aviso acima
local POLL_FRAMES  = 30        -- de quantas em quantas frames se procura um pedido novo (abrir um ficheiro pequeno)
local HEARTBEAT_S  = 10        -- segundos entre atualizacoes do state.txt
local BLACKBOX     = true
local MAX_SAMPLES  = 4096      -- amostras guardadas por vigia
local MAX_FRAMES   = 36000     -- frames guardadas numa medicao (5 min a 120 fps)

local ffi = ffi
local C = ffi.C
if not ffi.__crprobe_cdef then
    ffi.cdef[[
    int      crp_ReadProcessMemory(void* process, const void* address, void* buffer, size_t size, size_t* done) __asm__("ReadProcessMemory");
    void*    crp_GetCurrentProcess() __asm__("GetCurrentProcess");
    int      crp_GetModuleHandleExA(uint32_t flags, const void* addr, void** mod) __asm__("GetModuleHandleExA");
    uint32_t crp_GetModuleFileNameA(void* mod, char* path, uint32_t cap) __asm__("GetModuleFileNameA");
    int      crp_QueryPerformanceCounter(int64_t* v) __asm__("QueryPerformanceCounter");
    int      crp_QueryPerformanceFrequency(int64_t* v) __asm__("QueryPerformanceFrequency");
    typedef struct { void* base; void* alloc_base; uint32_t alloc_protect; uint16_t partition; uint64_t size;
                     uint32_t state; uint32_t protect; uint32_t type; } crp_MBI;
    size_t   crp_VirtualQuery(const void* addr, crp_MBI* mbi, size_t len) __asm__("VirtualQuery");
    ]]
    ffi.__crprobe_cdef = true
end

local proc  = C.crp_GetCurrentProcess()
local qp    = ffi.new("int64_t[1]")
C.crp_QueryPerformanceFrequency(qp)
local FREQ  = tonumber(qp[0])
local RBUF  = 65536
local rbuf  = ffi.new("uint8_t[?]", RBUF)
local rdone = ffi.new("size_t[1]")
local mbi   = ffi.new("crp_MBI[1]")
local hmod  = ffi.new("void*[1]")
local pathb = ffi.new("char[?]", 520)

local S = {
    token = os.date("%Y%m%d-%H%M%S"), frame = 0, last_id = 0, t_prev = nil, t_beat = 0,
    n = 0, sum = 0, max = 0,                 -- janela do heartbeat
    watches = {}, worder = {},
    cap = nil,                               -- medicao de frames em curso
    match = "-", writes = 0,
}

local function now()
    C.crp_QueryPerformanceCounter(qp)
    return tonumber(qp[0]) / FREQ
end

-- ---------------------------------------------------------------- leitura segura
local function rd(addr, n)
    if type(addr) ~= "number" or type(n) ~= "number" or n < 1 or addr < 0x10000 then return nil end
    if n > RBUF then n = RBUF end
    local ok = C.crp_ReadProcessMemory(proc, ffi.cast("void*", addr), rbuf, n, rdone)
    if ok == 0 or tonumber(rdone[0]) ~= n then return nil end
    return ffi.string(rbuf, n)
end

local function hex(s)
    local t = {}
    for i = 1, #s do t[i] = string.format("%02x", s:byte(i)) end
    return table.concat(t, " ")
end

local function unhex(h)
    local t = {}
    for b in tostring(h):gmatch("%x%x") do t[#t + 1] = string.char(tonumber(b, 16)) end
    return table.concat(t)
end

local SIZES = { u8 = 1, i8 = 1, u16 = 2, i16 = 2, u32 = 4, i32 = 4, u64 = 8, f32 = 4, f64 = 8, ptr = 8 }
local CT    = { u8 = "uint8_t*", i8 = "int8_t*", u16 = "uint16_t*", i16 = "int16_t*", u32 = "uint32_t*", i32 = "int32_t*",
                f32 = "float*", f64 = "double*" }

-- valor tipado como texto (u64/ptr em hexadecimal, sem perder bits)
local function typed(addr, ty)
    local n = SIZES[ty]
    if not n then return nil, "tipo desconhecido" end
    local s = rd(addr, n)
    if not s then return nil, "ilegivel" end
    if ty == "u64" or ty == "ptr" then
        return string.format("0x%02x%02x%02x%02x%02x%02x%02x%02x", s:byte(8), s:byte(7), s:byte(6), s:byte(5),
            s:byte(4), s:byte(3), s:byte(2), s:byte(1))
    end
    local v = tonumber(ffi.cast(CT[ty], rbuf)[0])
    if ty == "f32" or ty == "f64" then return string.format("%.6g", v) end
    return string.format("%d", v)
end

local function u64(addr)
    local s = rd(addr, 8)
    if not s then return nil end
    return s:byte(1) + s:byte(2) * 2^8 + s:byte(3) * 2^16 + s:byte(4) * 2^24 + s:byte(5) * 2^32 + s:byte(6) * 2^40
         + s:byte(7) * 2^48 + s:byte(8) * 2^56
end

-- segue uma cadeia: endereco inicial e depois deslocamentos; cada passo le o ponteiro e soma o deslocamento
local function follow(addr, offs, trail)
    local a = addr
    for i = 1, #offs do
        local p = u64(a)
        if not p then return nil, string.format("ilegivel em 0x%x (passo %d)", a, i) end
        if trail then trail[#trail + 1] = string.format("[0x%x] = 0x%x", a, p) end
        a = p + offs[i]
    end
    return a
end

local function whois(addr)
    local out = {}
    if C.crp_VirtualQuery(ffi.cast("void*", addr), mbi, ffi.sizeof("crp_MBI")) ~= 0 then
        local st = mbi[0].state
        out[#out + 1] = string.format("regiao 0x%x tamanho 0x%x estado %s protecao 0x%x tipo 0x%x",
            tonumber(ffi.cast("uint64_t", mbi[0].base)), tonumber(mbi[0].size),
            st == 0x1000 and "em uso" or (st == 0x10000 and "livre" or "reservada"), mbi[0].protect, mbi[0].type)
    else
        out[#out + 1] = "sem regiao (endereco invalido)"
    end
    hmod[0] = nil
    if C.crp_GetModuleHandleExA(6, ffi.cast("void*", addr), hmod) ~= 0 and hmod[0] ~= nil then
        local n = C.crp_GetModuleFileNameA(hmod[0], pathb, 519)
        local base = tonumber(ffi.cast("uint64_t", hmod[0]))
        out[#out + 1] = string.format("modulo %s base 0x%x deslocamento +0x%x", ffi.string(pathb, n), base, addr - base)
    else
        out[#out + 1] = "nao pertence a nenhum modulo carregado (heap, pilha ou codigo gerado)"
    end
    return out
end

-- ---------------------------------------------------------------- ficheiros do canal
local function append(name, text)
    local f = io.open(LIVE_DIR .. name, "a")
    if not f then return false end
    f:write(text)
    f:close()
    return true
end

local function reply(id, verb, ok, lines)
    append("out.txt", string.format("#BEGIN %d %s\n%s\n#END %d %s\n", id, verb, table.concat(lines, "\n"), id, ok and "ok" or "erro"))
end

local function blackbox(text)
    if BLACKBOX then
        append("blackbox.log", string.format("%s [%s] f=%d %s\n", os.date("%Y-%m-%d %H:%M:%S"), S.token, S.frame, text))
    end
end

local function heartbeat(t)
    local f = io.open(LIVE_DIR .. "state.txt", "w")
    if not f then return end
    local fps = (S.sum > 0) and (S.n / S.sum) or 0
    f:write(string.format("token=%s\nversion=%s\ntime=%s\nframe=%d\nfps=%.1f\nworst_ms=%.1f\nmatch=%s\nlast_id=%d\nwrite=%s\nwatches=%d\nwrites_done=%d\n",
        S.token, m.version, os.date("%Y-%m-%d %H:%M:%S"), S.frame, fps, S.max * 1000, S.match, S.last_id,
        ALLOW_WRITE and "on" or "off", #S.worder, S.writes))
    f:close()
    S.n, S.sum, S.max, S.t_beat = 0, 0, 0, t
end

-- ---------------------------------------------------------------- medicao de frames
local EDGES = { 4.2, 8.4, 11.2, 16.8, 20.9, 25.1, 33.5, 50.1, 100.1 }

local function cap_finish()
    local c = S.cap
    S.cap = nil
    local n = c.n
    if n < 2 then reply(c.id, "frames", false, { "sem frames" }); return end
    local t = {}
    local sum, mx = 0, 0
    local bins = {}
    for i = 1, #EDGES + 1 do bins[i] = 0 end
    for i = 1, n do
        local d = c.dt[i] * 1000
        t[i] = d
        sum = sum + d
        if d > mx then mx = d end
        local b = #EDGES + 1
        for k = 1, #EDGES do if d < EDGES[k] then b = k; break end end
        bins[b] = bins[b] + 1
    end
    table.sort(t)
    local function pct(p) return t[math.max(1, math.min(n, math.floor(n * p + 0.5)))] end
    local out = {
        string.format("frames=%d duracao=%.2fs fps_medio=%.1f", n, sum / 1000, n / (sum / 1000)),
        string.format("ms: media=%.2f p50=%.2f p95=%.2f p99=%.2f max=%.2f", sum / n, pct(0.5), pct(0.95), pct(0.99), mx),
    }
    local lo = 0
    for i = 1, #EDGES + 1 do
        local hi = EDGES[i]
        out[#out + 1] = string.format("  %5.1f-%s ms: %d (%.1f%%)", lo, hi and string.format("%5.1f", hi) or "  inf", bins[i], 100 * bins[i] / n)
        lo = hi or lo
    end
    -- as 12 piores, com a frame em que aconteceram
    local worst = {}
    for i = 1, n do worst[i] = i end
    table.sort(worst, function(a, b) return c.dt[a] > c.dt[b] end)
    local w = {}
    for i = 1, math.min(12, n) do w[i] = string.format("%.1fms@%d", c.dt[worst[i]] * 1000, c.f0 + worst[i]) end
    out[#out + 1] = "piores: " .. table.concat(w, " ")
    if c.watch then
        local wt = S.watches[c.watch]
        if wt then out[#out + 1] = string.format("vigia %s mudou %d vezes nestas frames (%.1f mudancas/s)", c.watch,
            wt.changes - c.w0, (wt.changes - c.w0) / (sum / 1000)) end
    end
    reply(c.id, "frames", true, out)
end

-- ---------------------------------------------------------------- comandos
local function num(x) return tonumber(x) end

local function do_cmd(id, verb, a)
    if verb == "ping" then
        return true, { string.format("cr_probe %s token=%s frame=%d write=%s", m.version, S.token, S.frame, ALLOW_WRITE and "on" or "off") }
    elseif verb == "r" then                              -- r ENDERECO N
        local addr, n = num(a[1]), num(a[2]) or 64
        if not addr then return false, { "uso: r ENDERECO [N]" } end
        local s = rd(addr, math.min(n, 4096))
        if not s then return false, { string.format("0x%x: ilegivel", addr) } end
        local out = {}
        for i = 1, #s, 16 do out[#out + 1] = string.format("0x%x  %s", addr + i - 1, hex(s:sub(i, i + 15))) end
        return true, out
    elseif verb == "t" then                              -- t TIPO ENDERECO [desloc...]
        local ty, addr = a[1], num(a[2])
        if not addr or not SIZES[ty or ""] then return false, { "uso: t u8|i8|u16|i16|u32|i32|u64|f32|f64|ptr ENDERECO [desloc...]" } end
        local offs, trail = {}, {}
        for i = 3, #a do offs[#offs + 1] = num(a[i]) or 0 end
        local fin, err = follow(addr, offs, trail)
        if not fin then return false, { err } end
        local v, e2 = typed(fin, ty)
        trail[#trail + 1] = string.format("0x%x %s = %s", fin, ty, v or e2)
        return v ~= nil, trail
    elseif verb == "whois" then
        local addr = num(a[1])
        if not addr then return false, { "uso: whois ENDERECO" } end
        return true, whois(addr)
    elseif verb == "watch" then                          -- watch NOME TIPO ENDERECO cada=N [desloc...]
        local name, ty, addr, every = a[1], a[2], num(a[3]), num(a[4]) or 1
        if not name or not SIZES[ty or ""] or not addr then return false, { "uso: watch NOME TIPO ENDERECO CADA_N_FRAMES [desloc...]" } end
        local offs = {}
        for i = 5, #a do offs[#offs + 1] = num(a[i]) or 0 end
        if not S.watches[name] then S.worder[#S.worder + 1] = name end
        S.watches[name] = { ty = ty, addr = addr, offs = offs, every = math.max(1, every), last = nil, changes = 0,
                            n = 0, head = 0, t = {}, f = {}, v = {} }
        return true, { "a vigiar " .. name }
    elseif verb == "unwatch" then
        if a[1] == "all" or not a[1] then S.watches, S.worder = {}, {} else
            S.watches[a[1]] = nil
            for i = #S.worder, 1, -1 do if S.worder[i] == a[1] then table.remove(S.worder, i) end end
        end
        return true, { "ok" }
    elseif verb == "watches" then                        -- watches [NOME] [ULTIMAS_N]
        local out = {}
        local only, last = a[1], num(a[2]) or 200
        for _, name in ipairs(S.worder) do
            local w = S.watches[name]
            if w and (not only or only == "all" or only == name) then
                out[#out + 1] = string.format("%s %s 0x%x cada=%d mudancas=%d atual=%s", name, w.ty, w.addr, w.every, w.changes, tostring(w.last))
                local cnt = math.min(w.n, last)
                for k = cnt - 1, 0, -1 do
                    local i = ((w.head - 1 - k) % MAX_SAMPLES) + 1
                    out[#out + 1] = string.format("  %.4f f=%d %s", w.t[i], w.f[i], w.v[i])
                end
            end
        end
        if #out == 0 then out[1] = "sem vigias" end
        return true, out
    elseif verb == "frames" then                         -- frames SEGUNDOS [NOME_DE_VIGIA]
        local secs = num(a[1]) or 10
        S.cap = { id = id, t_end = now() + math.min(secs, 300), n = 0, dt = {}, f0 = S.frame, watch = a[2],
                  w0 = (a[2] and S.watches[a[2]]) and S.watches[a[2]].changes or 0 }
        return nil                                        -- a resposta sai quando a medicao acabar
    elseif verb == "find" then                           -- find HEX DE ATE   (procura bytes numa gama)
        local pat, from, to = unhex(a[1] or ""), num(a[2]), num(a[3])
        if #pat < 2 or not from or not to or to <= from or to - from > 0x20000000 then
            return false, { "uso: find HEX DE ATE (gama ate 512 MB)" } end
        local out, x, keep = {}, from, ""
        while x < to and #out < 32 do
            local n = math.min(RBUF, to - x)
            local s = rd(x, n)
            if s then
                local blob = keep .. s
                local base = x - #keep
                local i = blob:find(pat, 1, true)
                while i and #out < 32 do
                    out[#out + 1] = string.format("0x%x", base + i - 1)
                    i = blob:find(pat, i + 1, true)
                end
                keep = s:sub(-(#pat - 1))
            else
                keep = ""
            end
            x = x + n
        end
        out[#out + 1] = string.format("%d ocorrencia(s)", #out)
        return true, out
    elseif verb == "write" then                          -- write ENDERECO HEX_NOVO HEX_ESPERADO
        if not ALLOW_WRITE then return false, { "escrita desligada (ALLOW_WRITE = false no cr_probe.lua)" } end
        local addr, new, exp = num(a[1]), unhex(a[2] or ""), unhex(a[3] or "")
        if not addr or #new < 1 or #exp ~= #new then return false, { "uso: write ENDERECO HEX_NOVO HEX_ESPERADO (mesmo tamanho)" } end
        local cur = rd(addr, #new)
        if cur ~= exp then return false, { string.format("0x%x tem [%s], esperava [%s]: nada escrito", addr, cur and hex(cur) or "ilegivel", hex(exp)) } end
        memory.write(addr, new)
        S.writes = S.writes + 1
        log(string.format("cr_probe: ESCRITA em 0x%x: [%s] -> [%s] (pedido %d)", addr, hex(exp), hex(new), id))
        blackbox(string.format("ESCRITA 0x%x [%s] -> [%s]", addr, hex(exp), hex(new)))
        return true, { string.format("0x%x: [%s] -> [%s]", addr, hex(exp), hex(new)) }
    elseif verb == "mark" then                           -- mark TEXTO  (uma linha na caixa negra)
        blackbox("MARCA " .. table.concat(a, " "))
        return true, { "ok" }
    end
    return false, { "comando desconhecido: " .. tostring(verb) }
end

local function poll()
    local f = io.open(LIVE_DIR .. "cmd.txt", "r")
    if not f then return end
    local text = f:read("*a")
    f:close()
    if not text or #text == 0 then return end
    local first = true
    for line in text:gmatch("[^\r\n]+") do
        if first then
            first = false
            if line ~= "token " .. S.token then return end      -- pedidos de outra sessao do jogo
        else
            local parts = {}
            for w in line:gmatch("%S+") do parts[#parts + 1] = w end
            local id = tonumber(parts[1])
            if id and id > S.last_id and parts[2] then
                S.last_id = id
                local args = {}
                for i = 3, #parts do args[#args + 1] = parts[i] end
                local ok, lines = do_cmd(id, parts[2], args)
                if ok ~= nil then reply(id, parts[2], ok, lines) end
            end
        end
    end
end

-- ---------------------------------------------------------------- handlers (funcoes com nome, guardadas em m)
function m.display_frame()
    local t = now()
    S.frame = S.frame + 1
    local tp = S.t_prev
    S.t_prev = t
    if tp then
        local d = t - tp
        S.n = S.n + 1
        S.sum = S.sum + d
        if d > S.max then S.max = d end
        local c = S.cap
        if c then
            if c.n < MAX_FRAMES then c.n = c.n + 1; c.dt[c.n] = d end
            if t >= c.t_end or c.n >= MAX_FRAMES then cap_finish() end
        end
    end
    local wo = S.worder
    for i = 1, #wo do
        local w = S.watches[wo[i]]
        if w and S.frame % w.every == 0 then
            local a = follow(w.addr, w.offs)
            local v = a and typed(a, w.ty) or "ilegivel"
            if v ~= w.last then
                w.last = v
                w.changes = w.changes + 1
                w.head = (w.head % MAX_SAMPLES) + 1
                if w.n < MAX_SAMPLES then w.n = w.n + 1 end
                w.t[w.head], w.f[w.head], w.v[w.head] = t, S.frame, v
            end
        end
    end
    if S.frame % POLL_FRAMES == 0 then
        poll()
        if t - S.t_beat >= HEARTBEAT_S then heartbeat(t) end
    end
end

function m.set_teams(ctx, home, away)
    S.match = string.format("%s v %s comp=%s", tostring(home), tostring(away), tostring(ctx and ctx.tournament_id))
    blackbox("EQUIPAS " .. S.match)
end

function m.after_set_conditions(ctx)
    blackbox(string.format("JOGO A CARREGAR %s estadio=%s", S.match, tostring(ctx and ctx.stadium)))
end

function m.context_reset(ctx)
    blackbox("SAIDA DO JOGO " .. S.match)
    S.match = "-"
end

function m.init(ctx)
    if not ENABLED then
        log("cr_probe: desligado (ENABLED = false)")
        return
    end
    local f = io.open(LIVE_DIR .. "state.txt", "w")
    if not f then
        log("cr_probe: a pasta " .. LIVE_DIR .. " nao existe ou nao deixa escrever - sonda parada, nada registado")
        return
    end
    f:close()
    S.t_beat = 0
    heartbeat(now())
    blackbox(string.format("ARRANQUE cr_probe %s write=%s", m.version, ALLOW_WRITE and "on" or "off"))
    ctx.register("display_frame", m.display_frame)
    ctx.register("set_teams", m.set_teams)
    ctx.register("after_set_conditions", m.after_set_conditions)
    ctx.register("context_reset", m.context_reset)
    log(string.format("cr_probe %s: pronto, canal em %s, token %s, escrita %s", m.version, LIVE_DIR, S.token, ALLOW_WRITE and "LIGADA" or "desligada"))
end

return m
