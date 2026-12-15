-- FinalStateProbe 0.1 (Claude, 6 Dec 2026) - READ ONLY.
-- Logs the game's match-state fields that the commentary check
-- "CheckRoundForKnockoutStage" (FL_2027.exe 0x14146cf10) reads, so a real
-- Master League final can be compared with a Partida Local final.
-- Writes nothing to game memory. Lines in sider.log start with [FinalStateProbe].

local m = { version = "0.2" }
local FUNC_ADDR = 0x14146cf10   -- FL_2027.exe image base 0x140000000 (same base ML_FastForward saw)

-- first bytes of CheckRoundForKnockoutStage; the global pointer is read by
-- "mov rax,[rip+disp]" at +0x23 (disp at +0x26, next instruction at +0x2a)
local FUNC_PATTERN = "\x40\x53\x56\x48\x83\xec\x48\xf3\x48\x0f\x2c\x59\x0c\x48\x8b\xf1\x83\xfb\x12"

local gptr = nil
local said_files = {}

local function num(v)
    if type(v) == "number" then return v end
    if v == nil then return nil end
    return tonumber(tostring(v):match("^(%-?%d+)")) or tonumber(tostring(v), 16)
end

local function rd(a, n)
    local r = memory.read(a, n)
    if r and #r == n then return r end
end

local function u32(a) local r = rd(a, 4) if r then return memory.unpack("u32", r) end end
local function u64(a) local r = rd(a, 8) if r then return num(memory.unpack("u64", r)) end end

local function hexbytes(a, n)
    local r = rd(a, n)
    if not r then return "??" end
    local t = {}
    for i = 1, #r do t[#t + 1] = string.format("%02x", r:byte(i)) end
    return table.concat(t, " ")
end

local function find_global()
    if gptr ~= nil then return gptr or nil end
    if not (memory and memory.search_process) then return nil end
    local f = nil
    local here = rd(FUNC_ADDR, #FUNC_PATTERN)
    if here == FUNC_PATTERN then
        f = FUNC_ADDR
    else
        local hx = {}
        if here then for i = 1, #here do hx[#hx + 1] = string.format("%02x", here:byte(i)) end end
        log("[FinalStateProbe] bytes at fixed address: " .. table.concat(hx, " "))
        f = num(memory.search_process(FUNC_PATTERN))
    end
    if not f then
        log("[FinalStateProbe] CheckRoundForKnockoutStage not found - nothing logged")
        gptr = false
        return nil
    end
    local disp = rd(f + 0x26, 4)
    if not disp then gptr = false return nil end
    local d = memory.unpack("i32", disp)
    gptr = f + 0x2a + d
    log(string.format("[FinalStateProbe] function at %x, global at %x", f, gptr))
    return gptr
end

local function dump(tag, ctx)
    local g = find_global()
    if not g then return end
    local base = u64(g)
    if not base or base < 0x10000 then
        log("[FinalStateProbe] " .. tag .. ": global not set yet")
        return
    end
    local s = u64(base + 0x2ad0)
    if not s or s < 0x10000 then
        log("[FinalStateProbe] " .. tag .. ": state not set yet")
        return
    end
    log(string.format("[FinalStateProbe] %s %s | tid %s match_info %s home %s away %s",
        tag, os.date("%H:%M:%S"), tostring(ctx and ctx.tournament_id), tostring(ctx and ctx.match_info),
        tostring(ctx and ctx.home_team), tostring(ctx and ctx.away_team)))
    log("[FinalStateProbe]   +490: " .. hexbytes(s + 0x490, 0x20))
    log("[FinalStateProbe]   +c310: " .. hexbytes(s + 0xc310, 0x18))
    for t = 0, 1 do
        local tb = s + 0xc400 + t * 0x2804
        log(string.format("[FinalStateProbe]   team%d +2704: %s | +2504: %s | eb7c/88/90: %s %s %s",
            t, hexbytes(tb + 0x2704, 8), hexbytes(tb + 0x2504, 4),
            tostring(u32(s + 0xeb7c + t * 0x2804)), tostring(u32(s + 0xeb88 + t * 0x2804)),
            tostring(u32(s + 0xeb90 + t * 0x2804))))
    end
    log("[FinalStateProbe]   +6284: " .. tostring(u32(s + 0x6284)) .. "  +4a4: " .. tostring(u32(s + 0x4a4)))
end

function m.set_teams(ctx, home, away) dump("set_teams", ctx) end
function m.after_set_conditions(ctx) dump("after_set_conditions", ctx) end
function m.context_reset(ctx) said_files = {} end

function m.make_key(ctx, filename)
    if filename and (filename:find("fixdemo\\end", 1, true) or filename:find("end_trophy", 1, true)
            or filename:find("winners_platform", 1, true)) then
        if not said_files[filename] then
            said_files[filename] = true
            dump("ceremony file " .. filename, ctx)
        end
    end
end

function m.init(ctx)
    ctx.register("set_teams", m.set_teams)
    ctx.register("after_set_conditions", m.after_set_conditions)
    ctx.register("context_reset", m.context_reset)
    ctx.register("livecpk_make_key", m.make_key)
    log("[FinalStateProbe] " .. m.version .. " on (read only)")
end

return m
