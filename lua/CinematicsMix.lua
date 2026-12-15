-- CinematicsMix.lua 1.1  (made by Claude for Bern, 2026-11-28)
--
-- Match by match, at random: the game's own entrance / half-time scenes, or the
-- "New Cutscenes 2026" mods:
--   EntCinematics 0.1  = locker-room talk + warm-up before kick-off
--   HalfCinematics 2.0 = locker room at half-time
-- The mod files are in content\cinematics-mix\ and are NOT a cpk.root: this module serves
-- them only in the matches where the dice say so. HalfCinematics.lua stays loaded; it does
-- nothing while the game's own half-time table is in use.
--
-- Settings: content\cinematics-mix\config.ini   entrance_chance / halftime_chance = 0..100
--   0 = always the game's own scenes, 100 = always the mod. Also on the Sider overlay page.
-- Derby rule: in a derby (pairs from content\Flags\Maps\Derby map.txt) the entrance is always the
--   game's own, so the derby build-up is never replaced (derby_own_entrance = 1; 0 switches this off).
-- Safety rule: the cut files always follow the table the game really loaded, so the two
--   sets never mix inside one match.
-- This module is last in sider.ini on purpose: stadium packs, cinematicsB, anthem jackets and
--   the coin toss see every file first, exactly as before.
-- Sider 7: no pcall / select used.
-- Switch everything off: remove the line  lua.module = "CinematicsMix.lua"  from sider.ini.

local m = { version = "1.1" }
local root, ini_path
local cfg = { entrance_chance = 50, halftime_chance = 50, derby_own_entrance = 1 }
local derbies, derby_count, is_derby = {}, 0, false
local P = "common\\demo\\fixdemo\\"

local sets = {
    ent = {
        label = "Entrance", dir = "EntCinematics", chance = "entrance_chance",
        prefix = P .. "ent\\", table = P .. "ent\\table_ent.bin",
        cuts = {
            "ent_017_cmn_away_st000_cam", "ent_017_cmn_pl_away", "ent_fx_flashlight_cmn_away_st000",
            "ent_locker_speech_01_cam_home", "ent_locker_speech_01_item_home", "ent_locker_speech_01_mob_home",
            "ent_locker_speech_01_pl_captain_home", "ent_locker_speech_01_pl_home",
            "ent_locker_speech_02_cam_away", "ent_locker_speech_02_item_away", "ent_locker_speech_02_mob_away",
            "ent_locker_speech_02_pl_away", "ent_locker_speech_02_pl_captain_away",
            "ent_room_locker_01", "ent_room_locker_01_a",
            "ent_warmup_02_cam", "ent_warmup_02_pl_away", "ent_warmup_02_pl_home",
            "ent_warmup_03_cam", "ent_warmup_03_cut", "ent_warmup_03_pl",
        },
    },
    result = {
        label = "Half-time", dir = "HalfCinematics", chance = "halftime_chance",
        prefix = P .. "result\\", table = P .. "result\\table_result.bin",
        cuts = {
            "result_locker_speech_01_away_cam", "result_locker_speech_01_away_item", "result_locker_speech_01_away_pl",
            "result_locker_speech_01_away_pl_reserves",
            "result_locker_speech_01_home_cam", "result_locker_speech_01_home_item", "result_locker_speech_01_home_mob",
            "result_locker_speech_01_home_pl", "result_locker_speech_01_home_pl_reserves",
            "result_room_locker_01", "result_room_locker_01_a",
        },
    },
}
local order = { "ent", "result" }

local ready, want, loaded, shown, files = {}, {}, {}, {}, {}

local function exists(path)
    local f = io.open(path, "rb")
    if f then f:close() return true end
    return false
end

local function norm(name)
    local s = string.lower(name)
    s = string.gsub(s, "/", "\\")
    s = string.gsub(s, "^\\+", "")
    return s
end

local function chance_of(name)
    local c = tonumber(cfg[sets[name].chance]) or 0
    if c < 0 then c = 0 end
    if c > 100 then c = 100 end
    return c
end

local function load_ini()
    local f = io.open(ini_path, "r")
    if not f then return end
    for line in f:lines() do
        local k, v = string.match(line, "^%s*([%w_]+)%s*=%s*(%d+)")
        if k and cfg[k] ~= nil then cfg[k] = tonumber(v) end
    end
    f:close()
end

local function save_ini()
    local f = io.open(ini_path, "w")
    if not f then return end
    f:write("; CinematicsMix - how often the 2026 cutscene mods replace the game's own scenes\n")
    f:write("; 0 = never (always the game's own scenes), 100 = always the mod, 50 = half of the matches\n")
    f:write("entrance_chance = " .. chance_of("ent") .. "\n")
    f:write("halftime_chance = " .. chance_of("result") .. "\n")
    f:write("; 1 = in a derby (Flags derby map) the entrance is always the game's own; 0 = derbies are mixed like any match\n")
    f:write("derby_own_entrance = " .. ((tonumber(cfg.derby_own_entrance) or 1) ~= 0 and 1 or 0) .. "\n")
    f:close()
end

local function roll(why)
    local parts = {}
    for _, name in ipairs(order) do
        local c = chance_of(name)
        want[name] = (ready[name] and c > 0 and math.random(100) <= c) and true or false
        local note = ""
        if name == "ent" and is_derby and (tonumber(cfg.derby_own_entrance) or 1) ~= 0 then
            want[name] = false
            note = " (derby)"
        end
        parts[#parts + 1] = sets[name].label .. " = " .. (want[name] and "mod" or "game") .. note
    end
    log("[CinematicsMix] " .. why .. ": " .. table.concat(parts, ", "))
end

local function load_derbies(path)
    local f = io.open(path, "r")
    if not f then return end
    for line in f:lines() do
        local a, b = string.match(line, "^%s*(%d+)%s*,%s*(%d+)")
        if a and b then
            derbies[a .. ":" .. b] = true
            derbies[b .. ":" .. a] = true
            derby_count = derby_count + 1
        end
    end
    f:close()
end

function m.set_teams(ctx, home, away)
    local h, a = tonumber(home), tonumber(away)
    is_derby = (h ~= nil and a ~= nil and derbies[h .. ":" .. a] == true)
    roll("new match " .. tostring(home) .. " v " .. tostring(away))
end

function m.make_key(ctx, filename)
    if type(filename) ~= "string" then return nil end
    local f = norm(filename)
    if string.sub(f, 1, #P) ~= P then return nil end
    for _, name in ipairs(order) do
        local s = sets[name]
        if string.sub(f, 1, #s.prefix) == s.prefix then
            if f == s.table then
                -- the game is loading the table now: from here on the cut files follow it
                loaded[name] = want[name] and true or false
                if shown[name] ~= loaded[name] then
                    shown[name] = loaded[name]
                    log("[CinematicsMix] " .. s.label .. " table: " .. (loaded[name] and "mod" or "game"))
                end
            elseif not files[name][f] then
                return nil
            end
            if loaded[name] then return "cinemix:" .. name .. ":" .. f end
            return nil
        end
    end
    return nil
end

function m.get_filepath(ctx, filename, key)
    if type(key) ~= "string" then return nil end
    local name, f = string.match(key, "^cinemix:(%a+):(.+)$")
    if name and sets[name] then
        return root .. sets[name].dir .. "\\" .. f
    end
    return nil
end

function m.overlay_on(ctx)
    local lines = { "CinematicsMix " .. m.version .. " - entrance and half-time scenes: the game's own or the 2026 mod, at random" }
    for _, name in ipairs(order) do
        local s = sets[name]
        lines[#lines + 1] = string.format("%s: mod chance %d%%   next match: %s   table in use: %s%s",
            s.label, chance_of(name), want[name] and "mod" or "game", loaded[name] and "mod" or "game",
            ready[name] and "" or "   (mod files missing)")
    end
    lines[#lines + 1] = "Derby rule " .. (((tonumber(cfg.derby_own_entrance) or 1) ~= 0) and "ON" or "OFF") .. " (" .. derby_count .. " pairs): in a derby the entrance is always the game's own" .. (is_derby and "   <- this match is a derby" or "")
    lines[#lines + 1] = "[9] / [0] entrance chance -25 / +25      [7] / [8] half-time chance -25 / +25      0 = never, 100 = always"
    return table.concat(lines, "\n")
end

function m.key_down(ctx, vkey)
    local key, step
    if vkey == 0x39 then key, step = "entrance_chance", -25
    elseif vkey == 0x30 then key, step = "entrance_chance", 25
    elseif vkey == 0x37 then key, step = "halftime_chance", -25
    elseif vkey == 0x38 then key, step = "halftime_chance", 25
    end
    if not key then return end
    local v = (tonumber(cfg[key]) or 0) + step
    if v < 0 then v = 0 end
    if v > 100 then v = 100 end
    cfg[key] = v
    save_ini()
    roll("settings changed")
end

function m.init(ctx)
    root = ctx.sider_dir .. "content\\cinematics-mix\\"
    ini_path = root .. "config.ini"
    load_ini()
    for _, name in ipairs(order) do
        local s = sets[name]
        files[name] = {}
        local all = exists(root .. s.dir .. "\\" .. s.table)
        for _, cut in ipairs(s.cuts) do
            local rel = s.prefix .. "cut_data\\" .. cut .. ".fdc"
            files[name][rel] = true
            if not exists(root .. s.dir .. "\\" .. rel) then all = false end
        end
        ready[name] = all
        want[name], loaded[name] = false, false
        if not all then log("[CinematicsMix] " .. s.label .. ": mod files incomplete in " .. root .. s.dir .. " - the game's own scenes are used") end
    end
    load_derbies(ctx.sider_dir .. "content\\Flags\\Maps\\Derby map.txt")
    math.randomseed(os.time())
    math.random() math.random()
    roll("start")
    ctx.register("set_teams", m.set_teams)
    ctx.register("livecpk_make_key", m.make_key)
    ctx.register("livecpk_get_filepath", m.get_filepath)
    ctx.register("overlay_on", m.overlay_on)
    ctx.register("key_down", m.key_down)
    log("[CinematicsMix] " .. m.version .. " ready: entrance " .. chance_of("ent") .. "%, half-time " .. chance_of("result") .. "%, derby pairs " .. derby_count)
end

return m
