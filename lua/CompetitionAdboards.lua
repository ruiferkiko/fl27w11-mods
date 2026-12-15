-- CompetitionAdboards.lua (Claude for Bern, 9 Dec 2026)
-- Gives competitions that Adboards Machete's config.xml does not cover their own adboards.
-- Same method as IntercontinentalAdboards.lua, but the served config.xml holds ONLY one catch-all line
-- (compeid=-1 -> pattern), so no other line can win. Matches by tournament id (tid % 1024) or the
-- KickoffLooks look tid; every other match is untouched (IntercontinentalAdboards keeps tid 261).
--  * pattern only: an existing Machete / Libertadores set (its own LED movie)
--  * led: the Club World Cup board model with our own LED movie content\competition-adboards\led_<led>.usm
--    (2026/27 sponsors as wordmarks; made by make_led.py)
local m = { version = "1.3" }
local base = nil

local P = {}
local function add(e, ...) for _, t in ipairs({...}) do P[t] = e end end
local CWC = "p_fifaclubworldcup"
add({ pattern = "uefa_conference" },   186, 187, 189)              -- UEFA Conference League
add({ pattern = "p_conmebolcopalib" }, 614, 621, 622, 630, 628)    -- Sudamericana + Recopa (CONMEBOL set)
add({ pattern = CWC, led = "concacaf" },   11, 49, 60, 61, 623, 707) -- CONCACAF Champions Cup
add({ pattern = CWC, led = "cafcl" },      964)                     -- TotalEnergies CAF Champions League
add({ pattern = CWC, led = "cafcc" },      965)
add({ pattern = CWC, led = "cafcc", board = "cafcup" }, 255)                -- CAF Confederation Cup / CAF Cup
add({ pattern = CWC, led = "cafsuper" },   257)                     -- CAF Super Cup
add({ pattern = CWC, led = "ofccl" },      624, 703, 62)                -- OFC Champions League
add({ pattern = CWC, led = "ofcpl" },   968)
--                     -- OFC Pro League
add({ pattern = CWC, led = "leaguescup" }, 260)                     -- Leagues Cup
add({ pattern = CWC, led = "dfl" },        95)                      -- DFL-Supercup
add({ pattern = CWC, led = "bel" },        128)                     -- Belgian Super Cup
add({ pattern = CWC, led = "tur" },        130)                     -- Turkcell Super Kupa
add({ pattern = CWC, led = "por" },        91)                      -- Supertaca Candido de Oliveira

add({ pattern = "p_gerbundesliga" }, 138, 375, 770)       -- 2. Bundesliga (+ play-off): Bundesliga boards

local function pick(ctx)
    local t = tonumber(ctx.tournament_id)
    if t and t > 0 and t ~= 65535 then return P[t % 1024] end
    local kl = ctx.kickoff_look
    if kl and tonumber(kl.tid) then return P[tonumber(kl.tid) % 1024] end
    return nil
end

function m.make_key(ctx, filename)
    local e = pick(ctx)
    if not e then return nil end
    local f = string.lower(filename)
    if f:find("bill[\\/]config[\\/]config%.xml$") then return "cadb_cfg_" .. e.pattern end
    if e.led and f:find("bill_p_fifaclubworldcup%.usm$") then return "cadb_led_" .. e.led end
    -- 13 Dec 2026: the model's static "FIFA CLUB WORLD CUP" board gets the competition's own name
    if e.led then
        local n = f:match("p_fifaclubworldcup.-bill_face_ucl_11_0([12])_bsm%.ftex$")
        if n then return "cadb_tex_" .. (e.board or e.led) .. "_" .. n end
    end
    return nil
end

function m.get_filepath(ctx, filename, key)
    if not key then return nil end
    local p = key:match("^cadb_cfg_(.+)$")
    if p then return base .. "config_" .. p .. ".xml" end
    local l = key:match("^cadb_led_(.+)$")
    if l then return base .. "led_" .. l .. ".usm" end
    local t = key:match("^cadb_tex_(.+)$")
    if t then return base .. "board_" .. t .. ".ftex" end
    return nil
end

function m.init(ctx)
    base = ctx.sider_dir .. "content\\competition-adboards\\"
    ctx.register("livecpk_make_key", m.make_key)
    ctx.register("livecpk_get_filepath", m.get_filepath)
    log("CompetitionAdboards " .. m.version .. ": ready (" .. base .. ")")
end

return m
