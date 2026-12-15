-- KickoffLooks.lua 1.6  (made by Claude for Bern, 2026-11-28; 1.2 = 1 Dec 2026 odds tables;
--   1.6 = 5 Dec 2026: per-country odds (odds <Country>_d1 ...), MLS conference cups ("confcup"), a country final look ("final"),
--         small AFC Champions League Elite chance for the world Asian clubs (elite_chance);
--   1.3 = 4 Dec 2026: Mod Studio world - "clubs" lines, Africa / Asia levels / Oceania, Recopa, "mixed" countries;
--   1.4 = 4 Dec 2026, v3 world: Leagues Cup (Liga MX club v MLS club), FIFA Intercontinental Cup beside the
--         Club World Cup, and a cup share for "mixed" countries that have a cup (CAF Cup);
--   1.5 = 4 Dec 2026, v5 world: Campeones Cup for a Liga MX club v MLS club with a pair line)
-- 1.1: passes the look's competition and the teams' league competitions to scoreboards.lua (emblem swap on the
--      pre-match screens); "diag = 1" logs which licence / emblem / flag files the game asks for in a kick-off match.
--
-- Gives a kick-off (exhibition) match the look of the competition the two teams would really
-- meet in: scoreboard, pre-match tiles and game-plan screen of that competition.
-- It ONLY picks a look. It never changes ctx.tournament_id or anything in the game, so the match
-- is still a friendly: derby commentary, derby tifos (Flags.lua) and tunnel songs work as before.
--
-- How it works: at "teams chosen" it reads the two team ids, applies the rules in
--   content\kickoff-looks\rules.txt   and stores the result in ctx.kickoff_look.
-- scoreboards.lua (which must be loaded AFTER this module) then serves the packs that
-- content\scoreboards\map_competitions.txt lists for that tournament id.
--
-- Order of the rules: 1 derby line  2 national teams  3 same league (sometimes the cup)
--   4 same country, other division -> cup  5 same continent -> continental cup by club level
--   6 different continents -> Club World Cup / Intercontinental.  Anything else: no look (as before).
--
-- Off switch: Sider overlay page of this module, key [8]  (or enabled = 0 in rules.txt,
--   or remove the line  lua.module = "KickoffLooks.lua"  from sider.ini).
-- Sider 7: no pcall / select used.

local m = { version = "1.6" }
local root, rules_path, switch_path
local S = {}                     -- settings
local names = {}                 -- tid -> text
local countries = {}             -- name -> { cont, cup, comps = { comp = tid } }
local comp_country = {}          -- league competition id -> country name
local groups = {}                -- team id -> { country, cont, tid }
local derbies = {}               -- "a:b" -> tid
local tier = {}                  -- team id -> "EU1" / "EU2" / "SA1"
local cwc = {}                   -- team id -> true
local club_cont = {}             -- team id -> continent (clubs in no playable league)
local nt = {}                    -- team id -> confederation
local emblem = {}                -- look tournament id -> competition id of its emblem
local odds = {}                   -- table name -> { league = %, euro = %, cup = %, lcup = %, super = % }
local super_club = {}             -- team id -> true (UEFA Super Cup chance)
local alias = {}                  -- look tournament id -> tournament id whose cut-scenes / stadium dressing it borrows
local club_comp = {}              -- 1.3: team id -> world league competition id ("clubs" lines)
local conf_of, finals = {}, {}     -- 1.6: team id -> conference cup look; country -> final look
local uel_country = {}            -- countries whose first-division clubs without a tier are Europa League level
local last_hc, last_ac           -- league competition of home / away in the last decision
local diag_seen, diag_left = {}, 0
local counts = {}
local switched_on = true         -- overlay switch (saved in switch.txt)
local last = "no kick-off match yet"
local problems = 0

local function trim(s) return (string.gsub(s, "^%s*(.-)%s*$", "%1")) end

local function words(s)
    local t = {}
    for w in string.gmatch(s, "%S+") do t[#t + 1] = w end
    return t
end

local function reset()
    S = { enabled = 1, diag = 0, uefa_super_chance = 10, nt_wc_chance = 10 }
    names, countries, comp_country, groups, derbies, tier, cwc, club_cont, nt, emblem = {}, {}, {}, {}, {}, {}, {}, {}, {}, {}
    odds, super_club, alias, uel_country = {}, {}, {}, {}
    club_comp = {}
    conf_of, finals = {}, {}
    counts = { derby = 0, country = 0, nt = 0, club = 0, tier = 0 }
    problems = 0
end

local function bad(line)
    problems = problems + 1
    log("[KickoffLooks] rules.txt: line not understood: " .. line)
end

local function load_rules()
    reset()
    local f = io.open(rules_path, "r")
    if not f then
        log("[KickoffLooks] " .. rules_path .. " not found - module does nothing")
        S.enabled = 0
        return
    end
    for raw in f:lines() do
        local line = string.gsub(raw, "^\239\187\191", "")
        local hash = string.find(line, "#", 1, true)
        if hash then line = string.sub(line, 1, hash - 1) end
        line = trim(line)
        if line ~= "" then
            local k, v = string.match(line, "^([%w_]+)%s*=%s*(-?%d+)$")
            if k then
                S[k] = tonumber(v)
            else
                local w = words(line)
                local kind = w[1]
                if kind == "name" and tonumber(w[2]) then
                    names[tonumber(w[2])] = string.match(line, "^name%s+%d+%s+(.+)$") or w[2]
                elseif kind == "country" and w[2] and w[3] and w[4] then
                    local c = { cont = w[3], cup = tonumber(w[5]) or 0, comps = {}, first = nil, mixed = (w[6] == "mixed") }
                    for comp, tid in string.gmatch(w[4], "(%d+):(%d+)") do
                        c.comps[tonumber(comp)] = tonumber(tid)
                        comp_country[tonumber(comp)] = w[2]
                        if not c.first then c.first = tonumber(tid) end
                    end
                    countries[w[2]] = c
                    counts.country = counts.country + 1
                elseif kind == "group" and w[2] and w[3] and tonumber(w[4]) then
                    for i = 5, #w do
                        if tonumber(w[i]) then groups[tonumber(w[i])] = { country = w[2], cont = w[3], tid = tonumber(w[4]) } end
                    end
                elseif kind == "clubs" and tonumber(w[2]) then
                    for i = 3, #w do
                        if tonumber(w[i]) then club_comp[tonumber(w[i])] = tonumber(w[2]); counts.club = counts.club + 1 end
                    end
                elseif kind == "derby" and tonumber(w[2]) and tonumber(w[3]) and tonumber(w[4]) then
                    derbies[w[2] .. ":" .. w[3]] = tonumber(w[4])
                    derbies[w[3] .. ":" .. w[2]] = tonumber(w[4])
                    counts.derby = counts.derby + 1
                elseif kind == "tier" and w[2] then
                    for i = 3, #w do
                        if tonumber(w[i]) then tier[tonumber(w[i])] = w[2]; counts.tier = counts.tier + 1 end
                    end
                elseif kind == "cwc" then
                    for i = 2, #w do
                        if tonumber(w[i]) then cwc[tonumber(w[i])] = true end
                    end
                elseif kind == "club" and w[2] then
                    for i = 3, #w do
                        if tonumber(w[i]) then club_cont[tonumber(w[i])] = w[2]; counts.club = counts.club + 1 end
                    end
                elseif kind == "emblem" and tonumber(w[2]) and tonumber(w[3]) then
                    emblem[tonumber(w[2])] = tonumber(w[3])
                elseif kind == "odds" and w[2] then
                    local t = {}
                    for i = 3, #w - 1, 2 do
                        if tonumber(w[i + 1]) then t[w[i]] = tonumber(w[i + 1]) end
                    end
                    odds[w[2]] = t
                elseif kind == "leaguecup" and w[2] and tonumber(w[3]) then
                    if countries[w[2]] then countries[w[2]].lcup = tonumber(w[3]) else bad(raw) end
                elseif kind == "alias" and tonumber(w[2]) and tonumber(w[3]) then
                    alias[tonumber(w[2])] = tonumber(w[3])
                elseif kind == "confcup" and tonumber(w[2]) then
                    for i = 3, #w do
                        if tonumber(w[i]) then conf_of[tonumber(w[i])] = tonumber(w[2]) end
                    end
                elseif kind == "final" and w[2] and tonumber(w[3]) then
                    finals[w[2]] = tonumber(w[3])
                elseif kind == "uel_countries" then
                    for i = 2, #w do uel_country[w[i]] = true end
                elseif kind == "supercup_club" then
                    for i = 2, #w do
                        if tonumber(w[i]) then super_club[tonumber(w[i])] = true end
                    end
                elseif kind == "nt" and w[2] then
                    for i = 3, #w do
                        if tonumber(w[i]) then nt[tonumber(w[i])] = w[2]; counts.nt = counts.nt + 1 end
                    end
                else
                    bad(raw)
                end
            end
        end
    end
    f:close()
    log(string.format("[KickoffLooks] rules loaded: %d derbies, %d countries, %d national teams, %d other clubs, %d tier entries, UEFA Super Cup chance %d%%, national-team World Cup chance %d%%%s",
        counts.derby, counts.country, counts.nt, counts.club, counts.tier, tonumber(S.uefa_super_chance) or 0, tonumber(S.nt_wc_chance) or 0,
        problems > 0 and (", " .. problems .. " line(s) not understood") or ""))
end

local function name_of(tid)
    return names[tid] or ("tournament " .. tostring(tid))
end

-- where does this club play?  league (live from the game's database, via CommonLib), group, or continent list
local function club_info(ctx, team)
    -- 1.3: world leagues first (CommonLib reads competition ids from one byte and knows only the game's leagues)
    local wc = club_comp[team]
    local wn = wc and comp_country[wc]
    if wn and countries[wn] then
        local c = countries[wn]
        return { country = wn, cont = c.cont, comp = wc, league = c.comps[wc], cup = c.cup, first = c.first }
    end
    local lib = ctx.common_lib
    local map = lib and lib.teams_in_playable_leagues_map
    if type(map) == "table" then
        for comp, list in pairs(map) do
            local country = comp_country[tonumber(comp)]
            if country and type(list) == "table" then
                for _, id in pairs(list) do
                    if tonumber(id) == team then
                        local c = countries[country]
                        return { country = country, cont = c.cont, comp = tonumber(comp), league = c.comps[tonumber(comp)], cup = c.cup, first = c.first }
                    end
                end
            end
        end
    end
    local g = groups[team]
    if g then return { country = g.country, cont = g.cont, comp = "group:" .. g.country, league = g.tid, cup = 0, first = g.tid } end
    if club_cont[team] then return { cont = club_cont[team] } end
    return nil
end

-- 1.2 (Claude, 1 Dec 2026, Bern's odds): weighted draws from the "odds" lines in rules.txt
local ODDS_KEYS = { "league", "euro", "cup", "lcup", "super", "conf", "final" }

local function midbig(team)
    return cwc[team] or tier[team] == "EU1" or tier[team] == "EU2" or tier[team] == "SA1"
end

local function is_second(info)
    return info and info.league and info.first and info.league ~= info.first
end

-- one weighted draw; shares of options this match cannot have (no cup look, no league cup...) go to the league
local function draw(tname, avail)
    local t = odds[tname] or {}
    local w, total = {}, 0
    for _, k in ipairs(ODDS_KEYS) do
        local v = tonumber(t[k]) or 0
        if v > 0 then
            if avail[k] then w[k] = (w[k] or 0) + v
            elseif avail.league then w.league = (w.league or 0) + v end
            total = total + v
        end
    end
    if total <= 0 then return "league" end
    local r = math.random() * total
    for _, k in ipairs(ODDS_KEYS) do
        if w[k] then
            r = r - w[k]
            if r < 0 then return k end
        end
    end
    return "league"
end

-- continental club competition for two clubs of the same continent
-- Bern 1 Dec 19:49: 1 = Champions League level (first division, tier EU1/EU2), 2 = Europa League level
-- (second-division clubs), 3 = Conference League level (the small clubs of every first division: no EU1/EU2 tier;
-- also European clubs outside the playable leagues without a tier)
local function eu_level(team, info)
    if is_second(info) then return 2 end
    local t = tier[team]
    if t == "EU1" or t == "EU2" then return 1 end
    return 3
end
local EU_NAMES = { "Champions League", "Europa League", "Conference League" }
-- 1.3: Asia - 1 AFC Champions League Elite (clubs of the game's Asian leagues, tier AS1), 2 ACL Two, 3 AFC Challenge League
local AS_NAMES = { "AFC Champions League Elite", "AFC Champions League Two", "AFC Challenge League" }
local function as_level(team, info)
    if tier[team] == "AS1" then return 1 end
    local c = info and info.comp
    if c == tonumber(S.comp_acl2) then return 2 end
    if c == tonumber(S.comp_aclc) then return 3 end
    if type(c) == "number" then return 1 end
    return 2
end
local function by_level(looks, names, lh, la, what)
    if lh == la then return looks[lh], what .. ", both " .. names[lh] .. " level" end
    local lo, hi = math.min(lh, la), math.max(lh, la)
    if hi - lo == 2 then return looks[lo + 1], what .. ", " .. names[lo] .. " v " .. names[hi] .. " level: " .. names[lo + 1] end
    local k = (math.random(2) == 1) and lo or hi
    return looks[k], what .. ", " .. names[lo] .. " v " .. names[hi] .. " level: coin toss -> " .. names[k]
end

local function continental(home, away, h, a, allow_super)
    if h.cont == "EU" then
        if allow_super and super_club[home] and super_club[away] and S.look_uefa_super
            and math.random(100) <= (tonumber(S.uefa_super_chance) or 0) then
            return S.look_uefa_super, "two of the biggest European clubs: UEFA Super Cup"
        end
        local looks = { S.look_ucl, S.look_uel, S.look_uecl or S.look_uel }
        local lh, la = eu_level(home, h), eu_level(away, a)
        if lh == la then return looks[lh], "European clubs, both " .. EU_NAMES[lh] .. " level" end
        local lo, hi = math.min(lh, la), math.max(lh, la)
        if hi - lo == 2 then return looks[2], "European clubs, Champions League v Conference League level: Europa League" end
        local k = (math.random(2) == 1) and lo or hi
        return looks[k], "European clubs, " .. EU_NAMES[lo] .. " v " .. EU_NAMES[hi] .. " level: coin toss -> " .. EU_NAMES[k]
    elseif h.cont == "SA" then
        if allow_super and S.look_recopa and tier[home] == "SA1" and tier[away] == "SA1" and h.country ~= a.country
            and math.random(100) <= (tonumber(S.recopa_chance) or 0) then
            return S.look_recopa, "two of the biggest South American clubs from different countries: Recopa Sudamericana"
        end
        local lh, la = tier[home] == "SA1", tier[away] == "SA1"
        if lh and la then return S.look_lib, "South American clubs, both Libertadores level" end
        if not lh and not la then return S.look_sud, "South American clubs, both Sudamericana level" end
        if math.random(2) == 1 then return S.look_lib, "South American clubs, one of each level: coin toss -> Libertadores" end
        return S.look_sud, "South American clubs, one of each level: coin toss -> Sudamericana"
    elseif h.cont == "NA" then
        -- 1.5: a pair line (derby ... <look_campeones>) -> sometimes the Campeones Cup
        local pair = derbies[home .. ":" .. away]
        if allow_super and S.look_campeones and pair == S.look_campeones
            and math.random(100) <= (tonumber(S.campeones_chance) or 0) then
            return S.look_campeones, "Liga MX v MLS champions' pair: Campeones Cup"
        end
        -- 1.4: Liga MX club v MLS club -> sometimes the Leagues Cup
        if allow_super and S.look_leagues and h.country and a.country and h.country ~= a.country
            and (h.country == "Mexico" or a.country == "Mexico") and (h.country == "USA" or a.country == "USA")
            and math.random(100) <= (tonumber(S.leagues_chance) or 0) then
            return S.look_leagues, "Liga MX club v MLS club: Leagues Cup"
        end
        return S.look_concacaf, "North American clubs: CONCACAF"
    elseif h.cont == "AS" then
        local lh, la = as_level(home, h), as_level(away, a)
        if (lh > 1 or la > 1) and S.look_afc and math.random(100) <= (tonumber(S.elite_chance) or 0) then
            return S.look_afc, "Asian clubs: AFC Champions League Elite this time"
        end
        local looks = { S.look_afc, S.look_acl2 or S.look_afc, S.look_aclc or S.look_acl2 or S.look_afc }
        return by_level(looks, AS_NAMES, as_level(home, h), as_level(away, a), "Asian clubs")
    elseif h.cont == "AF" then
        local cc = tonumber(S.comp_cafcc)
        local looks = { S.look_cafcl, S.look_cafcc or S.look_cafcl }
        return by_level(looks, { "CAF Champions League", "CAF Confederation Cup" }, (h.comp == cc) and 2 or 1, (a.comp == cc) and 2 or 1, "African clubs")
    elseif h.cont == "OC" then
        return S.look_ofc, "Oceania clubs: OFC Champions League"
    end
    return nil, "no continental cup look for " .. tostring(h.cont)
end

local function has_continental(cont)
    return cont == "EU" or cont == "SA" or cont == "NA" or cont == "AS" or cont == "AF" or cont == "OC"
end

-- returns tournament id (or nil) and the reason
local function decide(ctx, home, away)
    local h, a = club_info(ctx, home), club_info(ctx, away)
    last_hc = h and type(h.comp) == "number" and h.comp or nil
    last_ac = a and type(a.comp) == "number" and a.comp or nil
    local d = derbies[home .. ":" .. away]

    local hn, an = nt[home], nt[away]
    if hn or an then
        if hn and an then
            if hn == an then
                local look = S["look_" .. hn]
                if not look then return S.look_wc, "two " .. hn .. " national teams, no continental cup in the game: World Cup" end
                if math.random(100) <= (tonumber(S.nt_wc_chance) or 0) then
                    return S.look_wc, "two " .. hn .. " national teams, World Cup this time"
                end
                return look, "two " .. hn .. " national teams"
            end
            return S.look_wc, "national teams from " .. hn .. " and " .. an
        end
        return nil, "club against national team"
    end

    if not h or not a then
        if d then return d, "derby line in rules.txt" end
        return nil, "team " .. tostring((not h) and home or away) .. " is not in a league or in rules.txt"
    end

    if h.country and h.country == a.country then
        local c = countries[h.country]
        local lcup = c and c.lcup or nil
        local cup = (h.cup and h.cup > 0) and h.cup or nil
        if h.comp == a.comp then
            local second = is_second(h)
            local tname
            if second then tname = "d2"
            elseif d then tname = "d1_big"
            else tname = "d1" end
            if lcup then tname = tname .. "_lc" end
            if odds[h.country .. "_" .. tname] then tname = h.country .. "_" .. tname end  -- 1.6: per-country odds
            local cf = conf_of[home]
            local avail = { league = h.league, cup = cup, lcup = lcup, super = (not second) and d or nil,
                euro = ((not second) and has_continental(h.cont)) and true or nil,
                conf = (cf and cf == conf_of[away]) and cf or nil, final = (not second) and finals[h.country] or nil }
            local k = draw(tname, avail)
            local where = (second and "second division" or "same league") .. " (" .. h.country .. ")"
            if k == "euro" then
                local look, why = continental(home, away, h, a, false)
                if look then return look, where .. ", European cup this time: " .. why end
                return h.league, where
            elseif k == "cup" then return cup, where .. ", national cup this time"
            elseif k == "lcup" then return lcup, where .. ", league cup this time"
            elseif k == "super" then return d, where .. ", super cup this time"
            elseif k == "conf" then return avail.conf, where .. ", conference cup this time"
            elseif k == "final" then return avail.final, where .. ", the final this time"
            end
            return h.league, where .. (d and ", big pair" or "")
        end
        if c and c.mixed and cup and not lcup and math.random(100) <= (tonumber(S.mixed_cup_chance) or 0) then
            return cup, "two levels of " .. h.country .. ": the cup this time"  -- 1.4 (CAF Cup)
        end
        if c and c.mixed and not lcup and h.cont == "AS" and S.look_afc
            and math.random(100) <= (tonumber(S.elite_chance) or 0) then
            return S.look_afc, "two levels of " .. h.country .. ": AFC Champions League Elite this time"  -- 1.6
        end
        if c and c.mixed and not lcup then  -- 1.3: two levels of one continental "league" (CAF CL / CC, ACL Two / Challenge)
            if math.random(2) == 1 then return h.league, "two levels of " .. h.country .. ": coin toss" end
            return a.league, "two levels of " .. h.country .. ": coin toss"
        end
        local k = draw(lcup and "div_lc" or "div", { cup = cup, lcup = lcup })
        if k == "lcup" and lcup then return lcup, "same country, different divisions (" .. h.country .. "), league cup" end
        if cup then return cup, "same country, different divisions (" .. h.country .. ")" end
        if lcup then return lcup, "same country, different divisions (" .. h.country .. "), league cup" end
        return h.first, "same country, different divisions, no cup look (" .. h.country .. ")"
    end

    if h.cont == a.cont then
        return continental(home, away, h, a, true)
    end

    if midbig(home) and midbig(away) then
        -- 1.4: the FIFA Intercontinental Cup shares these matches with the Club World Cup
        if S.look_intercontinental and math.random(100) <= (tonumber(S.intercontinental_chance) or 0) then
            return S.look_intercontinental, "clubs from different continents, both medium-big or big: FIFA Intercontinental Cup"
        end
        return S.look_cwc, "clubs from different continents, both medium-big or big: Club World Cup"
    end
    return S.look_icc, "clubs from different continents: International Champions Cup"
end

function m.set_teams(ctx, home, away)
    ctx.kickoff_look = nil
    local tid = tonumber(ctx.tournament_id)
    if tid ~= 65535 then return end
    home, away = tonumber(home), tonumber(away)
    if not home or not away then return end
    if not switched_on or (tonumber(S.enabled) or 0) == 0 then
        last = string.format("%d v %d: module switched off", home, away)
        return
    end
    last_hc, last_ac = nil, nil
    diag_seen, diag_left = {}, 80
    local look, why = decide(ctx, home, away)
    if look then
        ctx.kickoff_look = { tid = look, name = name_of(look), why = why, home = home, away = away,
            comp = emblem[look], alias = alias[look], home_comp = last_hc, away_comp = last_ac }
        last = string.format("%d v %d: %s  (%s)", home, away, name_of(look), why)
        log(string.format("[KickoffLooks] %d v %d -> %s, tournament id %d (%s)", home, away, name_of(look), look, why))
    else
        last = string.format("%d v %d: no competition look  (%s)", home, away, tostring(why))
        log(string.format("[KickoffLooks] %d v %d -> no competition look (%s)", home, away, tostring(why)))
    end
end

local function save_switch()
    local f = io.open(switch_path, "w")
    if f then f:write(switched_on and "on" or "off") f:close() end
end

function m.overlay_on(ctx)
    local on = switched_on and (tonumber(S.enabled) or 0) ~= 0
    return string.format("KickoffLooks %s - competition looks in kick-off matches: %s\nLast match: %s\n[8] switch on / off     [0] reload rules.txt     rules: content\\kickoff-looks\\rules.txt%s",
        m.version, on and "ON" or "OFF", last, problems > 0 and ("\n" .. problems .. " line(s) in rules.txt not understood - see sider.log") or "")
end

function m.key_down(ctx, vkey)
    if vkey == 0x38 then
        switched_on = not switched_on
        save_switch()
        log("[KickoffLooks] switched " .. (switched_on and "on" or "off"))
    elseif vkey == 0x30 then
        load_rules()
    end
end

-- diagnostics: log (once per match) which licence / emblem / flag / scoreboard menu files the game asks for
local DIAG = { "common\\menu\\licence\\", "emblemlc\\", "symbol\\flag\\", "menu\\general\\game2d", "menu\\general\\gameplan" }
function m.make_key(ctx, filename)
    if diag_left <= 0 or (tonumber(S.diag) or 0) == 0 or not ctx.kickoff_look or type(filename) ~= "string" then return nil end
    local low = string.lower(filename)
    if diag_seen[low] then return nil end
    for _, p in ipairs(DIAG) do
        if string.find(low, p, 1, true) then
            diag_seen[low] = true
            diag_left = diag_left - 1
            log("[KickoffLooks] game asks: " .. filename)
            break
        end
    end
    return nil
end

function m.init(ctx)
    root = ctx.sider_dir .. "content\\kickoff-looks\\"
    rules_path = root .. "rules.txt"
    switch_path = root .. "switch.txt"
    local f = io.open(switch_path, "r")
    if f then
        local v = f:read("*l")
        f:close()
        if v and string.find(string.lower(v), "off", 1, true) then switched_on = false end
    end
    load_rules()
    ctx.register("set_teams", m.set_teams)
    ctx.register("livecpk_make_key", m.make_key)
    ctx.register("overlay_on", m.overlay_on)
    ctx.register("key_down", m.key_down)
    log("[KickoffLooks] " .. m.version .. " ready, " .. (switched_on and "on" or "off"))
end

return m
