-- BgProbe.lua (Claude, 30 Nov 2026) - LOGGING ONLY, changes nothing in the game.
-- Writes one sider.log line each time the game asks for a menu background file
-- (common\menu\system\systemBg*), with the clock time and the last game event seen
-- (teams chosen, match conditions set, ...). Purpose: find out which background slot
-- (Crossfade_0..3 = the numbered test pictures 1..4) each screen asks for, and whether
-- the game asks again at every screen change. To switch off: put a ; before its line in sider.ini.
local m = { version = "0.1" }
local last_event = "start"
local count = 0

local function note(ev)
    last_event = os.date("%H:%M:%S") .. " " .. ev
end

function m.make_key(ctx, filename)
    if type(filename) == "string" and string.find(filename, "menu\\system\\systemBg", 1, true) then
        count = count + 1
        log(string.format("[BgProbe] %s #%d asks %s (last event: %s)", os.date("%H:%M:%S"), count, filename, last_event))
    end
    return nil
end

function m.set_teams(ctx, home, away)
    note(string.format("teams set %s v %s", tostring(home), tostring(away)))
end

function m.after_set_conditions(ctx)
    note("match conditions set (match about to load)")
end

function m.init(ctx)
    ctx.register("livecpk_make_key", m.make_key)
    ctx.register("set_teams", m.set_teams)
    ctx.register("after_set_conditions", m.after_set_conditions)
    log("[BgProbe] " .. m.version .. " on: logging requests for the menu background files")
end

return m
