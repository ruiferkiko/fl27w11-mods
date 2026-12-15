-- TondelaAdboards.lua v0.2 (Claude for Rui, 12 Dec 2026)
-- CD Tondela (71720) HOME matches in Liga Portugal (tid 14) and in friendlies whose look is Liga Portugal / unknown:
-- serves the Liga Portugal board set (por_primeira) with a copy of its LED movie that has the Tondela boards inserted.
-- Any other competition is untouched (Champions League etc. keep their own sponsors).
-- UNTESTED: assumes ctx.home_team is set when the board files are requested (it logs what it sees).
local m = { version = "0.3" }
local base = nil
local HOME = 71720
local logged = 0

local function eligible(ctx)
    if tonumber(ctx.home_team) ~= HOME then return false end
    local t = tonumber(ctx.tournament_id)
    if t and t > 0 and t ~= 65535 then return (t % 1024) == 14 end
    -- friendly / custom match (tid 65535): always the Liga Portugal loop with the Tondela boards,
    -- whatever look the kick-off module picked (v0.3, 12 Dec: Tondela v Leverkusen got the UCL look and fell through)
    return true
end

function m.make_key(ctx, filename)
    local f = string.lower(filename)
    local cfg = f:find("bill[\\/]config[\\/]config%.xml$")
    local mov = f:find("por_primeira%.usm$")
    if not (cfg or mov) then return nil end
    if logged < 6 then
        logged = logged + 1
        log(string.format("TondelaAdboards: %s requested, home=%s tid=%s -> %s", filename, tostring(ctx.home_team), tostring(ctx.tournament_id), tostring(eligible(ctx))))
    end
    if not eligible(ctx) then return nil end
    if cfg then return "tadb_cfg" end
    return "tadb_led"
end

function m.get_filepath(ctx, filename, key)
    if key == "tadb_cfg" then return base .. "config_tondela.xml" end
    if key == "tadb_led" then return base .. "led_tondela_lp.usm" end
    return nil
end

function m.init(ctx)
    base = ctx.sider_dir .. "content\\tondela-adboards\\"
    ctx.register("livecpk_make_key", m.make_key)
    ctx.register("livecpk_get_filepath", m.get_filepath)
    log("TondelaAdboards " .. m.version .. ": ready (" .. base .. ")")
end

return m
