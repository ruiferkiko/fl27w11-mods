-- home_stadium_fix.lua (made for Rui's FL27 build)
-- When the stadium option is "Home Team's Stadium", turn it into the home team's real
-- built-in stadium (the ones mapped with a common\ path in content\stadiums\map_teams.txt),
-- so the game itself knows the stadium (commentary speech) and the stadium module still
-- loads it as the home team's stadium (cutscenes/add-ons).
local m = { version = "1.1" }
-- 1.1 (Claude, 29 Nov 2026): also reads content\stadiums\home_stadium_extra.txt ("team, stadium id" lines) for
-- full stadium packs that use the game's own stadium ID (Emirates Stadium 2026 = 052), so they keep the
-- commentary speech and the aerial cutscenes when "Home Team's Stadium" is picked.
local builtin = {}

local function load_map(ctx)
    local f = io.open(ctx.sider_dir .. "content\\stadiums\\map_teams.txt", "r")
    if not f then log("map_teams.txt not found") return end
    local n = 0
    for line in f:lines() do
        line = line:gsub("^\239\187\191", "")
        local body = line:match("^([^#]*)") or ""
        local t, sid, name, path = body:match("^%s*(%d+)%s*,%s*(%d+)%s*,%s*([^,]-)%s*,%s*([^,]-)%s*$")
        if t and path and path:lower():find("^common\\") then
            builtin[tonumber(t)] = tonumber(sid)
            n = n + 1
        end
    end
    f:close()
    local g = io.open(ctx.sider_dir .. "content\\stadiums\\home_stadium_extra.txt", "r")
    if g then
        for line in g:lines() do
            local t, sid = (line:match("^([^#]*)") or ""):match("^%s*(%d+)%s*,%s*(%d+)")
            if t then builtin[tonumber(t)] = tonumber(sid); n = n + 1 end
        end
        g:close()
    end
    log(string.format("%d teams with built-in home stadiums", n))
end

function m.set_stadium_choice(ctx, stadium_id)
    if stadium_id == 65533 and ctx.tournament_id == 65535 and ctx.home_team and builtin[ctx.home_team] then
        log(string.format("Home stadium -> built-in stadium %d for team %d", builtin[ctx.home_team], ctx.home_team))
        return builtin[ctx.home_team]
    end
end

function m.init(ctx)
    load_map(ctx)
    ctx.register("set_stadium_choice", m.set_stadium_choice)
end

return m
