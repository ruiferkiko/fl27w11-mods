-- FlowProbe.lua (Claude for Bern, 5 Dec 2026) - LOGGING ONLY, changes nothing in the game.
-- Writes one sider.log line each time the game opens a menu flow (common\script\flow\...json),
-- with the clock time, so each menu option can be matched to the screens it opens.
-- At "teams set" and "match about to load" it also logs the match info the game holds
-- (tournament id, match_info and the first bytes of the match info struct) to check the memory layout
-- that FinalExhibition.lua relies on. Off: put a ; before its line in sider.ini.
local m = { version = "0.3" }
-- 0.3: also saves a copy of a few small game tables when the game reads them (content\\flow-probe\\dump\\):
-- the end-of-match demo table and the commentary configs, to study the final ceremony and speech.
-- 0.2: also appends to content\flow-probe\flows-YYYYMMDD.txt (sider.log is wiped at each start), and logs
-- once per match every sound / demo / ceremony / award / trophy file the game reads (to compare a career
-- final with an exhibition final).
local outdir = ".\\content\\flow-probe\\"
local seen = {}
local DUMP = { "table_end.bin", "table_mode.bin", "table_result.bin", "table_ent.bin", "sq_config.bin", "rc_config.bin", "sa_config.bin", "tree_control.xml" }
local dumped = {}
local function dump_file(filename, addr, len, total, offset)
    if addr == nil or len == nil or not ffi then return end
    local f = string.lower(filename)
    for _, k in ipairs(DUMP) do
        if string.sub(f, -#k) == string.lower(k) then
            local tag = string.gsub(string.gsub(filename, "^\\+", ""), "[\\/:]", "__")
            local path = outdir .. "dump\\" .. tag
            local h = io.open(path, (offset and offset > 0) and "r+b" or "wb")
            if h == nil then h = io.open(path, "wb") end
            if h then
                h:seek("set", tonumber(offset) or 0)
                h:write(ffi.string(ffi.cast("const char*", addr), tonumber(len)))
                h:close()
                if not dumped[tag] then dumped[tag] = true; log(string.format("[FlowProbe] saved a copy of %s (%s bytes)", filename, tostring(total))) end
            end
            return
        end
    end
end
local KEYS = { "sound", "demo", "cutscene", "ceremony", "award", "trophy", "commentary", "speech", "event\\", "cup" }
local base_log = log
local function log(line)
    base_log(line)
    local f = io.open(outdir .. "flows-" .. os.date("%Y%m%d") .. ".txt", "a")
    if f then f:write(line, "\n"); f:close() end
end
local count, last = 0, ""

local function hex(a, from, n)
    local u8 = ffi.cast("uint8_t*", a)
    local t = {}
    for i = from, from + n - 1 do t[#t + 1] = string.format("%02x", u8[i]) end
    return table.concat(t, " ")
end

local function addr_of(p)
    if p == nil then return nil end
    local s = ("%p"):format(p)
    if string.sub(s, 1, 2) ~= "0x" then return nil end
    return tonumber(s)
end

local function dump(ctx, why)
    local line = string.format("[FlowProbe] %s %s: tournament %s, match_info %s, match_leg %s, stadium %s",
        os.date("%H:%M:%S"), why, tostring(ctx.tournament_id), tostring(ctx.match_info),
        tostring(ctx.match_leg), tostring(ctx.stadium))
    log(line)
    local a = addr_of(ctx.mis)
    if a ~= nil and ffi then
        log("[FlowProbe]   mis+00: " .. hex(a, 0, 32))
        log("[FlowProbe]   mis+80: " .. hex(a, 0x80, 16))
    else
        log("[FlowProbe]   ctx.mis not available")
    end
end

function m.data_ready(ctx, filename, addr, len, total_size, offset)
    if type(filename) ~= "string" then return end
    dump_file(filename, addr, len, total_size, offset)
    local f = string.lower(filename)
    local p = string.find(f, "script\\flow\\", 1, true)
    if p == nil then
        if seen[f] then return end
        for _, k in ipairs(KEYS) do
            if string.find(f, k, 1, true) then
                seen[f] = true
                log(string.format("[FlowProbe] %s file %s", os.date("%H:%M:%S"), filename))
                return
            end
        end
        return
    end
    local name = string.sub(filename, p + 12)
    if name == last then return end
    last = name
    count = count + 1
    log(string.format("[FlowProbe] %s #%d %s", os.date("%H:%M:%S"), count, name))
end

function m.set_teams(ctx, home, away)
    last = ""
    seen = {}
    dump(ctx, string.format("teams set %s v %s", tostring(home), tostring(away)))
end

function m.after_set_conditions(ctx) dump(ctx, "match about to load") end
function m.context_reset(ctx) last = ""; log("[FlowProbe] " .. os.date("%H:%M:%S") .. " back in the main menus") end

function m.init(ctx)
    if outdir:sub(1, 1) == "." then outdir = ctx.sider_dir .. outdir end
    ctx.register("livecpk_data_ready", m.data_ready)
    ctx.register("set_teams", m.set_teams)
    ctx.register("after_set_conditions", m.after_set_conditions)
    ctx.register("context_reset", m.context_reset)
    log("[FlowProbe] " .. m.version .. " on: logging every menu flow the game opens")
end

return m
