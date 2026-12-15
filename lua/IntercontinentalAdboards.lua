-- IntercontinentalAdboards.lua (Claude for Bern, 9 Dec 2026)
-- In FIFA Intercontinental Cup matches (tid 261, or the KickoffLooks look 261) the adboards use the
-- Club World Cup adboard model with our own blue LED movie:
--   common\bg\model\bg\bill\config\config.xml          -> content\intercontinental-adboards\config.xml
--   ...\bill\p_fifaclubworldcup\movie\*.usm            -> content\intercontinental-adboards\bill_intercontinental.usm
-- Every other match is untouched (Adboards Machete as before).
local m = { version = "1.1" }
local base = nil

local function is_ic(ctx)
    local t = tonumber(ctx.tournament_id)
    if t and t > 0 and t ~= 65535 and (t % 1024) == 261 then return true end
    local kl = ctx.kickoff_look
    if kl and tonumber(kl.tid) == 261 and ((not t) or t == 0 or t == 65535) then return true end
    return false
end

function m.make_key(ctx, filename)
    if not is_ic(ctx) then return nil end
    local f = string.lower(filename)
    if f:find("bill[\\/]config[\\/]config%.xml$") then return "ic_adb_config" end
    if f:find("bill_p_fifaclubworldcup%.usm$") then return "ic_adb_movie" end
    local n = f:match("p_fifaclubworldcup.-bill_face_ucl_11_0([12])_bsm%.ftex$")
    if n then return "ic_adb_board_" .. n end
    return nil
end

function m.get_filepath(ctx, filename, key)
    if key == "ic_adb_config" then return base .. "config.xml" end
    if key == "ic_adb_movie" then return base .. "bill_intercontinental.usm" end
    local n = key and key:match("^ic_adb_board_([12])$")
    if n then return ctx.sider_dir .. "content\\competition-adboards\\board_intercontinental_" .. n .. ".ftex" end
    return nil
end

function m.init(ctx)
    base = ctx.sider_dir .. "content\\intercontinental-adboards\\"
    ctx.register("livecpk_make_key", m.make_key)
    ctx.register("livecpk_get_filepath", m.get_filepath)
    log("IntercontinentalAdboards " .. m.version .. ": ready (" .. base .. ")")
end

return m
