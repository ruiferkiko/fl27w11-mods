-- ReplayCoin 1.2 - Claude for Bern, 9 Dec 2026
-- Picks once per game launch ONE replay engine: classic (offside.lua + goalreplay.lua), HyperMotion V (hypermotion_fc25.lua)
-- or ReplayVision Pro 3.1 (replayvision_pro.lua). Only the winner initialises (each module has its own gate), so their hooks never run side by side.
-- content\\replay-coin\\mode.txt: random (default) / classic / hypermotion / replayvision. Odds for random: content\\replay-coin\\odds.ini
-- (defaults 50 / 25 / 25). Last pick: content\\replay-coin\\last.txt
local m = { version = "1.2" }
local MODES = { classic = true, hypermotion = true, replayvision = true }

local function read_mode(ctx)
    local f = io.open(ctx.sider_dir .. "content\\replay-coin\\mode.txt", "r")
    if not f then return "random" end
    local s = (f:read("*l") or ""):lower():gsub("%s", "")
    f:close()
    if MODES[s] then return s end
    return "random"
end

local function read_odds(ctx)
    local odds = { classic = 50, hypermotion = 25, replayvision = 25 }
    local f = io.open(ctx.sider_dir .. "content\\replay-coin\\odds.ini", "r")
    if f then
        for line in f:lines() do
            local k, v = line:match("^%s*([%a]+)%s*=%s*(%d+)")
            if k and odds[k:lower()] then odds[k:lower()] = tonumber(v) end
        end
        f:close()
    end
    return odds
end

function m.init(ctx)
    local want = read_mode(ctx)
    math.randomseed(os.time())
    math.random(); math.random(); math.random()
    local pick = want
    if want == "random" then
        local odds = read_odds(ctx)
        local order = { "classic", "hypermotion", "replayvision" }
        local total = 0
        for _, k in ipairs(order) do total = total + odds[k] end
        if total <= 0 then odds = { classic = 1, hypermotion = 0, replayvision = 0 }; total = 1 end
        local r = math.random() * total
        pick = "classic"
        for _, k in ipairs(order) do
            if r < odds[k] then pick = k break end
            r = r - odds[k]
        end
    end
    ctx.replay_coin = pick
    local names = { classic = "offside.lua + goalreplay.lua", hypermotion = "HyperMotion V", replayvision = "ReplayVision Pro" }
    log(string.format("ReplayCoin %s: this session uses %s (%s)", m.version, names[pick],
        want == "random" and "coin flip" or "forced in mode.txt"))
    local f = io.open(ctx.sider_dir .. "content\\replay-coin\\last.txt", "w")
    if f then f:write(pick, "\n", os.date("%Y-%m-%d %H:%M"), "\n"); f:close() end
end

return m
