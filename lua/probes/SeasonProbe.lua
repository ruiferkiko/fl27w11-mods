-- SeasonProbe 0.2 (Claude for Bern, 9 Dec 2026; 0.2: clock time on every line, polls every 5 s, a dry-run line saying what CompeGate would do) - READ ONLY, writes nothing to game memory.
-- Logs the in-memory competition regulation records that the "door" (FL_2027.exe 0x1413ac170:
-- does regulation R join this season?) reads, for the Club World Cup (reg 1), the 3 pre-season
-- ICC (105-107), the UCL (2), World Cup (34) and Euro (41). Lines start with [SeasonProbe].
-- Layout from the decompiled code: data = [[0x143705e10]+0x48]; records of 0x314 bytes at
-- data+0xc12e9c, count at data+0xd0bcf4 (fl26caps moves them to +0x5bcc2f0 / +0xb6c3cd8);
-- record: +0 reg id (u16), +0x84 kind (u32), +0x304 flags (u32, bit 8 = may join a season).

local m = { version = "0.2" }
-- CompeGate plan (dry run only, nothing written): ICC 105-107 always off; Club World Cup (1) only in 2029, 2033...
local WATCH = { 1, 2, 34, 41, 105, 106, 107 }
local last = {}
local next_t = 0

local function num(v)
    if type(v) == "number" then return v end
    if v == nil then return nil end
    return tonumber(tostring(v):match("^(%-?%d+)")) or tonumber(tostring(v), 16)
end
local function rd(a, n) local r = memory.read(a, n) if r and #r == n then return r end end
local function u16(a) local r = rd(a, 2) if r then return memory.unpack("u16", r) end end
local function u32(a) local r = rd(a, 4) if r then return memory.unpack("u32", r) end end
local function u64(a) local r = rd(a, 8) if r then return num(memory.unpack("u64", r)) end end
local function hx(a, n)
    local r = rd(a, n) if not r then return "??" end
    local t = {} for i = 1, #r do t[#t + 1] = string.format("%02x", r:byte(i)) end
    return table.concat(t)
end

local LAYOUTS = { { "caps", 0x5bcc2f0, 0xb6c3cd8 }, { "game", 0xc12e9c, 0xd0bcf4 } }

local function probe()
    local base = u64(0x143705e10)
    if not base or base == 0 then return end
    local data = u64(base + 0x48)
    if not data or data == 0 then return end
    for _, L in ipairs(LAYOUTS) do
        local name, roff, coff = L[1], L[2], L[3]
        local cnt = u32(data + coff)
        if cnt and cnt > 0 and cnt <= 2000 then
            local found = {}
            for i = 0, cnt - 1 do
                local a = data + roff + i * 0x314
                local id = u16(a)
                for _, w in ipairs(WATCH) do
                    if id == w then found[w] = a end
                end
            end
            for _, w in ipairs(WATCH) do
                local a = found[w]
                if a then
                    local kind, flags = u32(a + 0x84), u32(a + 0x304)
                    local sig = string.format("%s kind %s flags %08x head %s", name, tostring(kind), flags or 0, hx(a, 16))
                    if last[name .. w] ~= sig then
                        last[name .. w] = sig
                        log(string.format("[SeasonProbe] %s %s count %d reg %d @%x: %s (join bit %s)", os.date("%H:%M:%S"), name, cnt, w, a, sig,
                            flags and ((math.floor(flags / 256) % 2 == 1) and "ON" or "off") or "?"))
                        if flags and math.floor(flags / 256) % 2 == 1 and (w == 105 or w == 106 or w == 107) then
                            log(string.format("[SeasonProbe] %s DRY RUN: CompeGate would switch reg %d off here", os.date("%H:%M:%S"), w))
                        end
                    end
                end
            end
        elseif last[name] ~= tostring(cnt) then
            last[name] = tostring(cnt)
            log(string.format("[SeasonProbe] layout %s: count %s (data %x) - not used", name, tostring(cnt), data))
        end
    end
end

function m.make_key(ctx, filename)
    local t = os.time()
    if t >= next_t then next_t = t + 5; probe() end
end
function m.set_teams(ctx) probe() end
function m.context_reset(ctx) probe() end

function m.init(ctx)
    log("[SeasonProbe] 0.2 loaded (read only) " .. os.date("%Y-%m-%d %H:%M:%S"))
    ctx.register("livecpk_make_key", m.make_key)
    ctx.register("set_teams", m.set_teams)
    ctx.register("context_reset", m.context_reset)
end
return m
