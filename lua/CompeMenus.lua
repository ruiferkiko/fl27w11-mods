-- CompeMenus.lua 1.1  (made by Claude for Bern, 1 Dec 2026; 1.1 22:50: one background file per crossfade slot)
--
-- Per competition, from content\compe-menus\<folder>\ (content\compe-menus\map.txt: tournament id, folder):
--   crossfade.bin   the background behind the pre-match / post-match menus (served for systemBgCrossfade_0..3,
--                   from "teams chosen" until the game is back in the main menus)
--   tile.bin        the competition picture of the League / Cup mode menu (served for mainMenu_compe_pes)
--   common\menu\general\gamePlan.bin   the Game Plan screen, only for competitions that had none
-- Competition = ctx.tournament_id; in kick-off matches (65535) the KickoffLooks look (ctx.kickoff_look.tid).
-- It also serves the game's own ACL / Euro / ICC menu backgrounds from content\compe-menus\_native\
-- (Touchline replaces those with its plain navy screen).
--
-- Off: put ; in front of  lua.module = "CompeMenus.lua"  in sider.ini.  One competition off: # in front of its
-- lines in map.txt.  Sider 7: no pcall / select used.

local m = { version = "1.1" }
local root
local map = {}
local active = false
local served = 0

local NATIVE = {
    ["systembgaclmainmenu.bin"] = true,
    ["systembgaclmenu.bin"] = true,
    ["systembgeuromenu.bin"] = true,
    ["systembgiccmenu.bin"] = true,
}

local function exists(p)
    local f = io.open(p, "rb")
    if f then f:close() return true end
    return false
end

local function load_map()
    map = {}
    local n = 0
    local f = io.open(root .. "map.txt", "r")
    if not f then
        log("[CompeMenus] map.txt not found - only the ACL / Euro / ICC backgrounds are served")
        return
    end
    for line in f:lines() do
        line = string.gsub(line, "^\239\187\191", "")
        local h = string.find(line, "#", 1, true)
        if h then line = string.sub(line, 1, h - 1) end
        local tid, folder = string.match(line, "^%s*(%d+)%s*,%s*(.-)%s*$")
        if tid and folder and folder ~= "" then
            map[tonumber(tid)] = folder
            n = n + 1
        end
    end
    f:close()
    log(string.format("[CompeMenus] %s: %d tournament ids mapped", m.version, n))
end

-- the competition folder for the current match (nil = none)
local function folder_of(ctx)
    local tid = tonumber(ctx.tournament_id)
    if not tid then return nil end
    if tid == 65535 then
        local kl = ctx.kickoff_look
        if type(kl) ~= "table" then return nil end
        tid = tonumber(kl.tid)
        if not tid then return nil end
    end
    return map[tid]
end

-- full path of the file to serve, or nil
local function pick(ctx, low)
    local base = string.match(low, "([^\\]+)$") or low
    if string.find(low, "menu\\system\\systembg_tex\\", 1, true) then
        if NATIVE[base] then
            local p = root .. "_native\\" .. base
            if exists(p) then return p end
            return nil
        end
        local slot = active and string.match(base, "^systembgcrossfade_(%d)%.bin$")
        if slot then
            local fo = folder_of(ctx)
            if fo then
                -- each slot file carries its own internal name (systemBgCrossfade-N): slot 0 = crossfade.bin,
                -- slots 1-3 = crossfade_1..3.bin (1.1: before, every slot got the slot-0 file = black screen)
                local p = root .. fo .. "\\" .. (slot == "0" and "crossfade.bin" or ("crossfade_" .. slot .. ".bin"))
                if exists(p) then return p end
            end
        end
        return nil
    end
    if base == "mainmenu_compe_pes.bin" then
        local tid = tonumber(ctx.tournament_id)
        if not tid or tid == 65535 then return nil end
        local fo = map[tid]
        if fo then
            local p = root .. fo .. "\\tile.bin"
            if exists(p) then return p end
        end
        return nil
    end
    if base == "gameplan.bin" and string.find(low, "menu\\general\\gameplan.bin", 1, true) then
        local fo = folder_of(ctx)
        if fo then
            local p = root .. fo .. "\\common\\menu\\general\\gamePlan.bin"
            if exists(p) then return p end
        end
    end
    return nil
end

function m.make_key(ctx, filename)
    if type(filename) ~= "string" or not string.find(filename, "menu", 1, true) then return nil end
    local low = string.lower(filename)
    if not (string.find(low, "systembg", 1, true) or string.find(low, "mainmenu_compe_pes", 1, true)
            or string.find(low, "gameplan.bin", 1, true)) then
        return nil
    end
    local p = pick(ctx, low)
    if p then
        served = served + 1
        if served <= 300 then log("[CompeMenus] " .. filename .. " -> " .. p) end
        return "CompeMenus|" .. p
    end
    return nil
end

function m.get_filepath(ctx, filename, key)
    if type(key) == "string" and string.sub(key, 1, 11) == "CompeMenus|" then
        return string.sub(key, 12)
    end
    return nil
end

function m.set_teams(ctx, home, away)
    active = true
end

function m.context_reset(ctx)
    active = false
end

function m.init(ctx)
    root = ctx.sider_dir .. "content\\compe-menus\\"
    load_map()
    ctx.register("livecpk_make_key", m.make_key)
    ctx.register("livecpk_get_filepath", m.get_filepath)
    ctx.register("set_teams", m.set_teams)
    ctx.register("context_reset", m.context_reset)
end

return m
