-- StadiumAerials.lua 2.0  (made by Claude for Bern, 2026-11-30)
-- 1) Stadium packs with aerial files but no entrance table: serves a table so the aerial can play.
-- 2) 2.0: in every stadium that has outside (aerial) footage, a dice per match (outside_chance in
--    content\stadium-aerials\config.ini, default 75) decides whether the entrance starts with the
--    outside view, for the real time of day, in any weather but snow. The other matches get the
--    normal entrance, so it varies. Tables in content\stadium-aerials\forced (list: forced.txt).
-- Must stay right ABOVE  lua.module = "common\stadiums.lua"  in sider.ini (so it can choose before the
-- stadium pack's own table). Switch off: ; in front of its line in sider.ini.
-- 2.1 (1 Dec 2026): a 5th field in forced.txt gives one stadium its own chance, e.g.
--    path | UMP 2026\Old Trafford | 1 | UMP_Old_Trafford_night | 50   (Old Trafford: half the matches).
local m = { version = "2.1" }
local root
local map, count = {}, 0
local forced_path, forced_id, nforced = {}, {}, 0
local chance = 75
local roll = 1
local pchance = {}
local TABLE = "common\\demo\\fixdemo\\ent\\table_ent.bin"
local last

local function norm(s)
    s = string.lower(s)
    s = string.gsub(s, "/", "\\")
    s = string.gsub(s, "^\\+", "")
    return s
end

local function exists(p)
    local f = io.open(p, "rb")
    if f then f:close() return true end
    return false
end

local function say(s)
    if s ~= last then last = s log("[StadiumAerials] " .. s) end
end

function m.set_teams(ctx)
    roll = math.random(100)
    last = nil
    log("[StadiumAerials] new match: dice " .. roll .. " (outside view when it is at most the chance: " .. chance .. "% here, own chance for some stadiums)")
end

function m.make_key(ctx, filename)
    if type(filename) ~= "string" or norm(filename) ~= TABLE then return nil end
    local ss = ctx.stadium_server
    local path = (type(ss) == "table" and type(ss.path) == "string") and norm(ss.path) or nil
    local id = tonumber(type(ss) == "table" and ss.id or nil) or tonumber(ctx.stadium)
    local tod = (tonumber(ctx.timeofday) == 1) and 1 or 0
    local ch = (path and pchance[path]) or chance
    if roll <= ch and tonumber(ctx.weather) ~= 2 then
        local f = path and forced_path[path .. "|" .. tod]
        if not f and id and not (path and forced_path[path .. "|" .. (1 - tod)]) then
            f = forced_id[id .. "|" .. tod]
        end
        if f then
            say("outside view: " .. (path or ("stadium " .. tostring(id))) .. (tod == 1 and " (night)" or " (day)"))
            return "aerials:forced\\" .. f
        end
    end
    local slug = path and map[path]
    if slug then
        say("aerial table for " .. path)
        return "aerials:tables\\" .. slug
    end
    return nil
end

function m.get_filepath(ctx, filename, key)
    if type(key) ~= "string" then return nil end
    local rel = string.match(key, "^aerials:(.+)$")
    if rel then return root .. rel .. ".bin" end
    return nil
end

function m.init(ctx)
    root = ctx.sider_dir .. "content\\stadium-aerials\\"
    local f = io.open(root .. "config.ini", "r")
    if f then
        for line in f:lines() do
            local v = string.match(line, "^%s*outside_chance%s*=%s*(%d+)")
            if v then chance = tonumber(v) end
        end
        f:close()
    end
    f = io.open(root .. "map.txt", "r")
    if f then
        for line in f:lines() do
            local p, slug = string.match(line, "^%s*([^#|][^|]-)%s*|%s*([%w_]+)")
            if p and slug and exists(root .. "tables\\" .. slug .. ".bin") then
                map[norm(p)] = slug
                count = count + 1
            end
        end
        f:close()
    end
    f = io.open(root .. "forced.txt", "r")
    if f then
        for line in f:lines() do
            local kind, key, tod, name = string.match(line, "^%s*(%a+)%s*|%s*(.-)%s*|%s*(%d)%s*|%s*([%w_]+)")
            local own = tonumber(string.match(line, "|%s*[%w_]+%s*|%s*(%d+)%s*$") or "")
            if kind and exists(root .. "forced\\" .. name .. ".bin") then
                if kind == "id" then
                    local n = tonumber(string.match(key, "(%d+)"))
                    if n then forced_id[n .. "|" .. tod] = name end
                else
                    forced_path[norm(key) .. "|" .. tod] = name
                    if own then pchance[norm(key)] = own end
                end
                nforced = nforced + 1
            end
        end
        f:close()
    end
    math.randomseed(os.time())
    math.random() math.random()
    roll = math.random(100)
    ctx.register("set_teams", m.set_teams)
    ctx.register("livecpk_make_key", m.make_key)
    ctx.register("livecpk_get_filepath", m.get_filepath)
    log("[StadiumAerials] " .. m.version .. " ready: " .. count .. " pack tables, " .. nforced .. " outside-view tables, chance " .. chance .. "%")
end

return m
