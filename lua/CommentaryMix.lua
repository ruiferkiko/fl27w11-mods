--[[
    CommentaryMix.lua  -  FL27 (Sider 7): Pedro Sousa mixed with the game's original commentary
    Claude for Rui (Bern), 3 Dec 2026.

    The game keeps its original commentary in its own files; nothing there is changed.
    For some matches this module hands the game Pedro Sousa's banks instead
    (content\commentary-mix\pedro-sousa\sound\...: 00_TEAM, 10_PLAYER, 20/30/40_MAIN, rc_config, Control xml).
    50_MAIN and 60_ADD always stay the game's own (Pedro's pack has none), as in the Multi-Narrador pack.

    Which matches (content\commentary-mix\config.txt):
      - ORIGINAL for the derbies listed there (either order)
      - ORIGINAL when the match is in a real stadium (any stadium id not in the "generic" list), so the
        stadium speeches stay; also when the home team is in content\stadiums\home_stadium_extra.txt
      - otherwise Pedro Sousa in pedro_share percent of the matches (default 25), the original in the rest
    The choice is made the first time the game asks for a commentary file after both teams are known,
    so the stadium is already the final one (after stadiums.lua / home_stadium_fix.lua).
    Commentary language in the game settings: Portuguese.

    Sider 7 gives modules no pcall / xpcall / coroutine / select: none are used.
    sider.log lines start with [CommentaryMix].
]]

local m = { version = "1.1.1" }  -- 1.1: commentary reload at match start (the game loads the banks once otherwise)

local dir = ""
local share = 25
local generic = {}
local derby = {}
local speech_home = {}
local home, away = nil, nil
local mode = nil          -- nil = not chosen yet, "orig", "pedro"
local reason = ""
local told = {}
local lang_ptr = nil      -- address that holds the pointer to the game's settings block (+0x94 = commentary language)
local reloaded = false
local LANG_PT = 8         -- the value the Multi-Narrador pack writes (Portuguese); we only rewrite it when it is already 8

local BANKS = {
    "sound\\awb\\00_team.awb", "sound\\awb\\10_player.awb", "sound\\awb\\20_main.awb",
    "sound\\awb\\30_main.awb", "sound\\awb\\40_main.awb",
    "sound\\acb\\00_team.acb", "sound\\acb\\10_player.acb", "sound\\acb\\20_main.acb",
    "sound\\acb\\30_main.acb", "sound\\acb\\40_main.acb",
    "sound\\config\\rc\\rc_config.bin", "sound\\config\\control\\ng_list.xml",
    "sound\\config\\control\\tree_control.xml",
}
local FILES = {
    "sound\\awb\\00_TEAM.awb", "sound\\awb\\10_PLAYER.awb", "sound\\awb\\20_MAIN.awb",
    "sound\\awb\\30_MAIN.awb", "sound\\awb\\40_MAIN.awb",
    "sound\\acb\\00_TEAM.acb", "sound\\acb\\10_PLAYER.acb", "sound\\acb\\20_MAIN.acb",
    "sound\\acb\\30_MAIN.acb", "sound\\acb\\40_MAIN.acb",
    "sound\\config\\Rc\\rc_config.bin", "sound\\config\\Control\\ng_list.xml",
    "sound\\config\\Control\\tree_control.xml",
}

local function key(a, b)
    if a > b then a, b = b, a end
    return a .. "-" .. b
end

local function load_config(sider_dir)
    local f = io.open(sider_dir .. "content\\commentary-mix\\config.txt", "r")
    if f then
        for line in f:lines() do
            local l = string.gsub(line, "#.*$", "")
            local v = string.match(l, "^%s*pedro_share%s*=%s*(%d+)")
            if v then share = tonumber(v) end
            local g = string.match(l, "^%s*generic%s*=%s*(.+)$")
            if g then
                for id in string.gmatch(g, "%d+") do generic[tonumber(id)] = true end
            end
            local a, b = string.match(l, "^%s*derby%s+(%d+)%s+(%d+)")
            if a then derby[key(tonumber(a), tonumber(b))] = true end
        end
        f:close()
    else
        log("[CommentaryMix] config.txt not found: original commentary only")
        share = 0
    end
    local h = io.open(sider_dir .. "content\\stadiums\\home_stadium_extra.txt", "r")
    if h then
        for line in h:lines() do
            local t = string.match(line, "^%s*(%d+)%s*,")
            if t then speech_home[tonumber(t)] = true end
        end
        h:close()
    end
end

local function choose(ctx)
    local st = tonumber(ctx.stadium)
    if home == nil or away == nil then
        mode, reason = "orig", "teams unknown"
    elseif derby[key(home, away)] then
        mode, reason = "orig", "derby"
    elseif speech_home[home] then
        mode, reason = "orig", "home stadium with a speech"
    elseif st == nil or not generic[st] then
        mode, reason = "orig", "real stadium " .. tostring(st)
    elseif share > 0 and math.random(100) <= share then
        mode, reason = "pedro", "draw (" .. share .. "%), stadium " .. st
    else
        mode, reason = "orig", "draw (" .. (100 - share) .. "% original), stadium " .. st
    end
    told = {}
    log(string.format("[CommentaryMix] %s v %s: %s (%s)", tostring(home), tostring(away),
        mode == "pedro" and "Pedro Sousa" or "original commentary", reason))
end

function m.set_teams(ctx, h, a)
    home, away = tonumber(h), tonumber(a)
    mode, reloaded = nil, false
end

local function reload_commentary(ctx)
    reloaded = true
    if not lang_ptr then return end
    local raw = memory.read(lang_ptr, 8)
    if not raw or #raw ~= 8 then return end
    local addr = memory.unpack("u64", raw)
    if addr ~= nil and type(addr) ~= "number" then addr = tonumber(addr) end
    if not addr or addr < 0x100000 or addr > 0x7FFFFFFFFFFF then
        log("[CommentaryMix] settings block not ready - no reload")
        return
    end
    local cur = string.byte(memory.read(addr + 0x94, 1))
    if cur ~= LANG_PT then
        log("[CommentaryMix] commentary language byte is " .. tostring(cur) .. ", not " .. LANG_PT .. " - left alone, no reload")
        return
    end
    memory.write(addr + 0x94, string.char(LANG_PT))
    log("[CommentaryMix] commentary reload asked (language byte " .. cur .. ")")
end

function m.get_filepath(ctx, filename)
    if type(filename) ~= "string" then return nil end
    local low = string.lower(string.gsub(filename, "/", "\\"))
    if not reloaded and home ~= nil and (string.find(low, "script\\flow\\match\\matchstart%.json")
            or string.find(low, "script\\flow\\match\\matchmain%.json")) then
        if mode == nil then choose(ctx) end
        reload_commentary(ctx)
        return nil
    end
    for i = 1, #BANKS do
        local p = BANKS[i]
        if string.sub(low, -#p) == p then
            if mode == nil then
                if home == nil then return nil end
                choose(ctx)
            end
            if mode ~= "pedro" then return nil end
            local target = dir .. FILES[i]
            if not told[i] then
                told[i] = true
                log("[CommentaryMix] " .. FILES[i] .. " -> Pedro Sousa")
            end
            return target
        end
    end
    return nil
end

function m.context_reset(ctx)
    home, away, mode, reloaded = nil, nil, nil, false
end

function m.overlay_on(ctx)
    local s = mode == "pedro" and "Pedro Sousa" or (mode == "orig" and "original" or "not chosen yet")
    return string.format("CommentaryMix %s | this match: %s %s\nPedro Sousa share in normal matches: %d%%",
        m.version, s, reason ~= "" and ("(" .. reason .. ")") or "", share)
end

function m.init(ctx)
    dir = ctx.sider_dir .. "content\\commentary-mix\\pedro-sousa\\"
    load_config(ctx.sider_dir)
    math.randomseed(os.time())
    local n = 0
    for _ in pairs(derby) do n = n + 1 end
    log(string.format("[CommentaryMix] %s: Pedro Sousa share %d%%, %d derbies, %d speech home teams",
        m.version, share, n, (function() local c = 0 for _ in pairs(speech_home) do c = c + 1 end return c end)()))
    local pos = memory.search_process("\x45\x0f\xb6\xf6\x83\xf8\x13\x45\x0f\x44\xf4\x48\x8b\x0d")
    if pos then
        -- 1.1.1 (5 Dec 2026): Sider 7.4.1 returns the address as a pointer (cdata); make it a plain number
        if type(pos) ~= "number" then pos = tonumber(ffi.cast("uint64_t", pos)) end
        pos = pos + 14
        lang_ptr = pos + 4 + memory.unpack("i32", memory.read(pos, 4))
        log(string.format("[CommentaryMix] settings pointer at %X", lang_ptr))
    else
        log("[CommentaryMix] settings pointer not found: no per-match reload")
    end
    ctx.register("set_teams", m.set_teams)
    ctx.register("livecpk_get_filepath", m.get_filepath)
    ctx.register("context_reset", m.context_reset)
    ctx.register("overlay_on", m.overlay_on)
end

return m
