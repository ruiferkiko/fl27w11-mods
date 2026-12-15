-- FinalExhibition.lua 0.2 (Claude for Bern, 5 Dec 2026) - finals started from the menu, no keys needed
--
-- Partida > "Final - Selecoes" (the old "Partida (Copa do Mundo)" row): pick two national teams; the match is played
--   as a FINAL: same confederation -> its continental final (EURO, Copa America, AFCON, Asian Cup), otherwise the World Cup final.
-- Partida > "Final - Clubes" (the old "Treinos Livres" row, sent to the exhibition flow by livecpk\MenuLabels\...\TopMenuNew.json):
--   pick two clubs; the final follows the competition the two clubs would really meet in (KickoffLooks rules.txt):
--   same league -> that country's cup final (MLS -> MLS Cup), cup / super cup / continental / Club World Cup looks -> that final.
-- What makes it a final: the game's match info (ctx.mis) gets the competition id (+0x00), the final's tournament id (+0x0A)
--   and match_info 53 = final (+0x10) - the same fields the game itself fills for its World Cup exhibition - and Sider's
--   ctx.tournament_id / ctx.match_info, so trophies (fl26ms_trophies), scoreboards, KickoffLooks-free menus and cinematics follow.
-- Only after checking the layout (tid at +0x0A = ctx.tournament_id and +0x10 = ctx.match_info); otherwise only Sider's view changes.
-- Backup / manual: in Partida Local, F9 = manual final mode on/off, [ ] = competition, - = jump 10 (Sider overlay shows the list).
-- Load order (sider.ini): right AFTER KickoffLooks.lua and BEFORE scoreboards.lua.
-- Sider 7: no pcall / select / require; ffi is a global with luajit.ext.enabled = 1.

local m = { version = "0.6.0" }
-- 0.6.0 (Claude, 6 Dec 2026): speech test. The commentary check CheckRoundForKnockoutStage (FL_2027.exe 0x14146cf10)
-- reads the match state S = [[0x1436f3dc8]+0x2ad0]: competition at S+0x498/+0x49c (0xDA = none) and the round at
-- S+0xc318..0xc31a (career final, Trophee des Champions 6 Dec 17:29: 08 02 04; 4 = FINAL). With a final chosen on the
-- card, these values are written while the match runs (only when S exists and the code bytes are the expected ones),
-- and the old values are put back when the match context resets. SPEECH_STATE = false switches it off.
-- 0.5.5 TEST (speech): with a final chosen, the commentary rules file (por\\sound\\config\\Rc\\rc_config.bin) is served from
-- content\\final-exhibition\\rc_config_final.bin, where the 35 "knockout round is the final" checks have their flag flipped.
-- 0.5.3 TEST: with a final chosen, MatchMenuEnd.json is served with kick-off -> Common/CmnMatchInit (the career
-- match init) instead of Exhibition/ExhibiMatchInit, to see whether it brings the ceremony and the final speech.
-- 0.5.0: Super Cup loaded but with the friendly ceremony (MOTM). The game's own World Cup row also turns
-- +0x18 into 3 and +0x1c into 5 at load (a real ML final: +0x1c 5); ours stayed 2 / 0x0a. Now written too.
-- 0.4.9: the hang was the row: the Treinos Livres row never set the exhibition game mode. Treinos Livres is back;
-- the final picker now lives in Partida Local itself (Casa/Fora screen): first card = Partida normal (no final),
-- LB/RB / LT/RT choose a final. Club finals are written into the match again (real mode now); world ones look only.
-- 0.4.8: club finals written into the exhibition match info hang the loading at every timing tried (0.4.1-0.4.7):
-- the game only runs its own national final from exhibition. The Finais list is now look-only for everything
-- (scoreboard, ball, kits, cinematics, menus of that final); settings stay free. Final - Selecoes row unchanged.
-- 0.4.7: writing at match start hung (22:01). Back to writing at team selection; while the general settings
-- screen is open the exhibition values are put back (so time/subs/difficulty can change), then the final again.
local suspended = false
-- 0.4.6: the game locked Definicoes gerais (time, subs, difficulty) because the final was written into the
-- match info at team selection. Now the memory write waits until the match starts (after_set_conditions).
local deferred = false
-- 0.4.4: real ML finals (5 Dec log) also carry the final's match number (+0x08) and a stage byte (+0x04);
-- exhibitions leave ff ff. Written for the finals we have seen, to test whether the final speech follows them.
local FINAL_MATCH = {}  -- 0.4.5: writing them hung the UEFA Super Cup (21:57); kept off
-- 0.4.3: ACL also hung (20:55). World competitions now change nothing in the game nor ctx.tournament_id:
-- they only get the KickoffLooks look of that final (ctx.kickoff_look), the path friendly matches already use.
-- 0.4.2: KONAMI Cup also hung (20:50). Mod Studio runs every world competition in the game's AFC Champions League slot
-- (kits *_ACL_*, trophy entry 16), so the game is now told "AFC Champions League final" (8 / 16).
-- 0.4.1: competitions the game itself does not know (Mod Studio world ones, e.g. Taca da Liga 535) made the match
-- load forever when written into the game's match info. For those the game is told "KONAMI Cup final" (37 / 48,
-- a one-leg final the game always runs with its ceremony) and only Sider's view gets the real competition
-- (trophy, scoreboard, menus follow ctx.tournament_id).
local GAME = {}
for _, c in ipairs({1,2,3,4,5,8,15,16,17,18,19,20,24,27,28,29,30,31,32,33,34,35,36,37,42,43,44,46,47,49,56,73,74,75,76,77,78,79,82,84,86,100,101,102,103,112,113,115,116,118,120,121,123,124,126,127,129,138,140,141}) do GAME[c] = true end
local KEY_TOGGLE, KEY_PREV, KEY_NEXT, KEY_BACK10, KEY_FWD10 = 0x78, 0xDB, 0xDD, 0xBD, 0xBB
local WC_COMP, WC_TID = 27, 34          -- what the game writes for the "Partida (Copa do Mundo)" row

local LIST = {
    {"2. Bundesliga", 275, 375},
    {"AFC Asian Cup", 35, 45},
    {"AFC Challenge League", 773, 966},
    {"AFC Champions League", 8, 16},
    {"AFC Champions League Two", 772, 967},
    {"Belgian Cup", 112, 122},
    {"Belgian Super Cup", 113, 128},
    {"CAF Africa Cup of Nations", 36, 46},
    {"CAF Champions League", 770, 964},
    {"CAF Confederation Cup", 771, 965},
    {"CAF Cup", 130, 255},
    {"CAF Super Cup", 131, 257},
    {"Campeones Cup", 135, 259},
    {"Carabao Cup", 775, 256},
    {"CFU Club Shield", 145, 61},
    {"Chinese FA Cup", 126, 127},
    {"Chinese FA Super Cup", 127, 132},
    {"CONCACAF Caribbean Cup", 144, 60},
    {"CONCACAF Central American Cup", 142, 11},
    {"CONCACAF Champions Cup", 517, 623},
    {"CONMEBOL Copa America", 34, 43},
    {"CONMEBOL Libertadores", 5, 10},
    {"Copa Argentina", 49, 59},
    {"Copa Chile", 56, 68},
    {"Copa Colombia", 123, 126},
    {"Copa del Rey", 17, 25},
    {"Copa do Brasil", 24, 31},
    {"Copa MX", 134, 258},
    {"Copa Sudamericana", 516, 622},
    {"Coppa Italia", 16, 24},
    {"Coupe de France", 18, 26},
    {"Coupe VYV", 143, 49},
    {"Danish Cup", 129, 142},
    {"Danish Superliga", 128, 147},
    {"DFB Pokal", 42, 53},
    {"DFL-Supercup", 82, 95},
    {"Emperor's Cup", 44, 55},
    {"Eredivisie", 13, 21},
    {"FA Community Shield", 73, 86},
    {"FA Cup", 15, 23},
    {"FIFA Club World Cup", 1, 1},
    {"FIFA Intercontinental Cup", 133, 261},
    {"FIFA World Cup", 27, 35},
    {"Greek Cup", 118, 124},
    {"Japanese Super Cup", 84, 97},
    {"Johan Cruyff Shield", 77, 90},
    {"KNVB Cup", 19, 27},
    {"KONAMI Cup", 37, 48},
    {"Leagues Cup", 132, 260},
    {"Liga 1 Perú", 232, 226},
    {"Liga AUF Uruguaya", 234, 227},
    {"Liga BetPlay", 122, 160},
    {"Liga MX", 212, 195},
    {"Liga MX Apertura", 731, 748},
    {"Liga MX Clausura", 732, 749},
    {"Liga Portugal", 14, 22},
    {"Liga Portugal 2", 314, 408},
    {"MLS Cup", 40, 166},
    {"OFC Champions League", 518, 703},
    {"OFC Pro League", 774, 968},
    {"Pre-Libertadores", 541, 634},
    {"Recopa Sudamericana", 521, 628},
    {"Russian Cup", 115, 123},
    {"Russian Supercup", 116, 129},
    {"Saudi King's Cup", 140, 164},
    {"Saudi Pro League", 139, 162},
    {"Saudi Super Cup", 141, 165},
    {"Schweizer Cup", 506, 608},
    {"Scottish Cup", 138, 137},
    {"Scottish Premiership", 137, 134},
    {"Supercopa Argentina", 79, 92},
    {"Supercopa de Chile", 511, 613},
    {"Supercopa de España", 74, 87},
    {"Supercopa do Brasil", 510, 612},
    {"Supercoppa Italiana", 76, 89},
    {"Superliga Colombia", 124, 131},
    {"Supertaça Cândido de Oliveira", 78, 91},
    {"Supporters' Shield", 136, 262},
    {"Swiss Super League", 239, 192},
    {"Taça da Liga", 535, 653},
    {"Taça de Portugal", 20, 28},
    {"TFF Süper Kupa", 121, 130},
    {"Trophée des Champions", 75, 88},
    {"Türkiye Kupası", 120, 125},
    {"U.S. Open Cup", 43, 54},
    {"UEFA Champions League", 2, 4},
    {"UEFA Conference League", 174, 187},
    {"UEFA EURO", 33, 42},
    {"UEFA Europa League", 3, 6},
    {"UEFA Super Cup", 4, 7},
}
local TIDMAP = {[1]=1, [2]=2, [4]=2, [5]=3, [6]=3, [7]=4, [8]=5, [10]=5, [11]=142, [15]=8, [16]=8, [21]=13, [22]=14, [23]=15, [24]=16, [25]=17, [26]=18, [27]=19, [28]=20, [31]=24, [34]=27, [35]=27, [41]=33, [42]=33, [43]=34, [44]=35, [45]=35, [46]=36, [47]=37, [48]=37, [49]=143, [51]=40, [53]=42, [54]=43, [55]=44, [59]=49, [60]=144, [61]=145, [68]=56, [86]=73, [87]=74, [88]=75, [89]=76, [90]=77, [91]=78, [92]=79, [95]=82, [97]=84, [104]=34, [119]=122, [122]=112, [123]=115, [124]=118, [125]=120, [126]=123, [127]=126, [128]=113, [129]=116, [130]=121, [131]=124, [132]=127, [133]=137, [134]=137, [135]=137, [136]=137, [137]=138, [141]=128, [142]=129, [147]=128, [148]=128, [149]=128, [150]=128, [151]=128, [160]=122, [161]=122, [162]=139, [164]=140, [165]=141, [166]=40, [167]=40, [168]=122, [169]=122, [175]=128, [186]=174, [187]=174, [189]=174, [191]=239, [192]=239, [193]=239, [194]=212, [195]=212, [221]=212, [226]=232, [227]=234, [249]=239, [255]=130, [256]=775, [257]=131, [258]=134, [259]=135, [260]=132, [261]=133, [262]=136, [375]=275, [408]=314, [608]=506, [612]=510, [613]=511, [621]=516, [622]=516, [623]=517, [624]=518, [628]=521, [632]=541, [634]=541, [653]=535, [703]=518, [748]=731, [749]=732, [964]=770, [965]=771, [966]=773, [967]=772, [968]=774, [1039]=8, [1068]=35, [1071]=37, [1210]=174, [1213]=174, [1645]=516, [1648]=518, [1656]=541, [1658]=541, [2063]=8, [2092]=35, [2095]=37, [2237]=174, [2669]=516, [2672]=518, [2680]=541, [2682]=541, [3087]=8, [3116]=35, [3119]=37, [3261]=174, [3693]=516, [3704]=541, [3706]=541, [4111]=8, [4140]=35, [4143]=37, [4285]=174, [4717]=516, [4730]=541, [5135]=8, [5167]=37, [5309]=174, [5741]=516, [5754]=541, [6159]=8, [6191]=37, [6333]=174, [6765]=516, [6778]=541, [7183]=8, [7215]=37, [7357]=174, [7789]=516, [7802]=541, [8207]=8, [8239]=37, [8381]=174, [8813]=516, [8826]=541}

-- kick-off-only look ids of KickoffLooks -> world / game competition
local KO = { [70001] = 174, [70002] = 516, [70003] = 1, [70004] = 517, [70005] = 2, [70006] = 212,
             [70007] = 775, [70008] = 43, [70009] = 44, [70010] = 40 }

local folder = ".\\content\\final-exhibition\\"
local rules_path = ".\\content\\kickoff-looks\\rules.txt"
local COMPIDX = {}
local NT, LOOK = {}, {}                 -- national team -> confederation ; look_<x> -> tid
local LEAGUE_TID = {}                   -- league tid -> country
local COUNTRY = {}                      -- country -> { cup = tid, final = tid, lcup = tid }
local manual, sel = false, 1
local mode = nil                        -- "clubs" while inside the Final - Clubes flow
local PICK = {}                         -- 0.4 picker: { comp, rid, region, name } from content\final-exhibition\picker.txt
local pick_i = 1
local picker_on = false                 -- card shown (Casa/Fora screen of the Finais row)
local finals_row = false                -- inside the Finais row flow
local card_o, card_key
local xi_get, xi_state, xi_prev = nil, nil, 0
local chooser = false                   -- 0.3 test: Final row opened the competition list (League\LeagueSel)
local chooser_logged = 0
local chooser_flow = nil                -- full path of our LeagueSel.json (proceed -> exhibition)
local prev_flow = ""
local applied_mis, cur = nil, nil       -- address written, current {name, comp, rid}
local last_note = "not used yet"

local function trim(s) return (string.gsub(s, "^%s*(.-)%s*$", "%1")) end

local function load_rules()
    local f = io.open(rules_path, "r")
    if not f then log("[FinalExhibition] rules.txt not found: " .. rules_path); return end
    for line in f:lines() do
        line = trim(string.gsub(line, "#.*$", ""))
        local w = {}
        for x in string.gmatch(line, "%S+") do w[#w + 1] = x end
        if w[1] == "nt" and w[2] then
            for i = 3, #w do local id = tonumber(w[i]); if id then NT[id] = w[2] end end
        elseif w[1] and string.sub(w[1], 1, 5) == "look_" and w[2] == "=" then
            LOOK[string.sub(w[1], 6)] = tonumber(w[3])
        elseif w[1] == "country" and w[5] then
            local c = COUNTRY[w[2]] or {}
            COUNTRY[w[2]] = c
            for pair in string.gmatch(w[4], "[^,]+") do
                local _, tid = string.match(pair, "(%d+):(%d+)")
                if tid then LEAGUE_TID[tonumber(tid)] = w[2] end
            end
            local cup = tonumber(w[5]); if cup and cup > 0 then c.cup = cup end
            if w[6] == "mixed" then c.mixed = true end
        elseif (w[1] == "leaguecup" or w[1] == "final") and w[3] then
            local c = COUNTRY[w[2]] or {}
            COUNTRY[w[2]] = c
            if w[1] == "final" then c.final = tonumber(w[3]) else c.lcup = tonumber(w[3]) end
        end
    end
    f:close()
end

local function comp_of_tid(tid)
    tid = tonumber(tid)
    if not tid then return nil end
    return KO[tid] or TIDMAP[tid]
end

local function pick(comp, why)
    local i = comp and COMPIDX[comp]
    if not i then return nil end
    local e = LIST[i]
    return { name = e[1], comp = e[2], rid = e[3], why = why }
end

local function national(home, away)
    local h, a = NT[tonumber(home)], NT[tonumber(away)]
    if h and h == a and LOOK[h] then
        local p = pick(comp_of_tid(LOOK[h]), "two " .. h .. " national teams")
        if p then return p end
    end
    return pick(WC_COMP, "national teams" .. ((h and a) and (" from " .. h .. " and " .. a) or ""))
end

local function clubs(ctx)
    local kl = ctx.kickoff_look
    if type(kl) ~= "table" or not kl.tid then
        return pick(1, "no KickoffLooks result for these clubs: Club World Cup")
    end
    local tid = tonumber(kl.tid)
    local country = LEAGUE_TID[tid]
    if country then                                  -- KickoffLooks gave the league itself: use that country's final / cup
        local c = COUNTRY[country] or {}
        if c.mixed then                              -- a continental competition run as a league (CAF CL, ACL Two ...): its own final
            local p = pick(comp_of_tid(tid), country .. ": the competition's own final")
            if p then return p end
        end
        local p = (c.final and pick(comp_of_tid(c.final), country .. " league: the season final"))
            or (c.cup and pick(comp_of_tid(c.cup), country .. " league: the national cup final"))
            or (c.lcup and pick(comp_of_tid(c.lcup), country .. " league: the league cup final"))
            or pick(comp_of_tid(tid), country .. ": no cup in the game, league trophy")
        if p then return p end
    end
    return pick(comp_of_tid(tid), "KickoffLooks: " .. tostring(kl.name or tid))
        or pick(1, "look " .. tostring(tid) .. " has no final: Club World Cup")
end

local function addr_of(p)
    if p == nil then return nil end
    local s = ("%p"):format(p)
    if string.sub(s, 1, 2) ~= "0x" then return nil end
    return tonumber(s)
end

local function write(ctx, a)
    local u8 = ffi.cast("uint8_t*", a)
    local gc, gt = cur.comp, cur.rid
    if not GAME[gc] then gc, gt = 8, 16 end
    ffi.cast("int32_t*", a)[0] = gc
    ffi.cast("uint16_t*", a + 0x0A)[0] = gt
    u8[0x10] = 53
    u8[0x18] = 3
    u8[0x1c] = 5
    local fm = FINAL_MATCH[gt]
    if fm then
        ffi.cast("uint16_t*", a + 0x08)[0] = fm[1]
        ffi.cast("int32_t*", a + 0x04)[0] = fm[2]
    end
end

local function apply(ctx, why)
    if not cur then return end
    local a = addr_of(ctx.mis)
    if a ~= nil and applied_mis ~= a then
        local tid_mem = ffi.cast("uint16_t*", a + 0x0A)[0]
        local info_mem = ffi.cast("uint8_t*", a)[0x10]
        if tid_mem == tonumber(ctx.tournament_id) and info_mem == tonumber(ctx.match_info) then
            applied_mis = a
            last_note = string.format("%s final (%s)", cur.name, cur.why)
            log(string.format("[FinalExhibition] %s: %s final - competition %d, tournament %d (%s)", why, cur.name, cur.comp, cur.rid, cur.why))
        else
            last_note = string.format("layout check failed (tid %d, info %d vs %s/%s): only Sider's view changed",
                tid_mem, info_mem, tostring(ctx.tournament_id), tostring(ctx.match_info))
            log("[FinalExhibition] " .. last_note)
            a = nil
        end
    end
    if a ~= nil and applied_mis == a and not suspended then write(ctx, a) end
    ctx.tournament_id = cur.rid
    ctx.match_info = 53
    ctx.kickoff_look = nil
end

local function world_look(ctx, why)
    log(string.format("[FinalExhibition] %s: %s - world competition, look only (tournament %d)", why, cur.name, cur.rid))
    last_note = cur.name .. " (look only)"
    ctx.kickoff_look = { tid = cur.rid, name = cur.name, why = "Finais list" }
    cur = nil
end


local SPEECH_STATE = true
local CHECK_FN, CHECK_BYTES = 0x14146cf10, "\x40\x53\x56\x48\x83\xec\x48\xf3\x48\x0f\x2c\x59\x0c\x48\x8b\xf1\x83\xfb\x12"
local GLOBAL_PTR = 0x1436f3dc8
local speech = { ok = nil, s = nil, old = nil, said = false, writes = 0 }
local function sp_u64(a)
    local r = memory.read(a, 8)
    if r and #r == 8 then return tonumber(ffi.cast("uint64_t*", ffi.cast("const char*", r))[0]) end
end
local function speech_write()
    if not SPEECH_STATE or not (cur and finals_row) then return end
    if speech.ok == nil then
        speech.ok = (memory.read(CHECK_FN, #CHECK_BYTES) == CHECK_BYTES)
        if not speech.ok then log("[FinalExhibition] speech: commentary check code differs, speech state left alone") end
    end
    if not speech.ok then return end
    local g = sp_u64(GLOBAL_PTR)
    if not g or g < 0x10000 then return end
    local s = sp_u64(g + 0x2ad0)
    if not s or s < 0x10000 then return end
    local want_c = "\x98\x00\x00\x00\x98\x00\x00\x00"
    local want_r = "\x08\x02\x04"
    local cur_c, cur_r = memory.read(s + 0x498, 8), memory.read(s + 0xc318, 3)
    if cur_c == want_c and cur_r == want_r then return end
    if speech.s ~= s then
        speech.s, speech.old = s, { c = cur_c, r = cur_r }
        local function hx(b) local t = {} for i = 1, #(b or "") do t[#t + 1] = string.format("%02x", b:byte(i)) end return table.concat(t, " ") end
        log(string.format("[FinalExhibition] speech: state %x found, was comp %s round %s -> final", s, hx(cur_c), hx(cur_r)))
    end
    memory.write(s + 0x498, want_c)
    memory.write(s + 0xc318, want_r)
    speech.writes = speech.writes + 1
end
local function speech_restore()
    if speech.s and speech.old and speech.old.c and speech.old.r then
        local g = sp_u64(GLOBAL_PTR)
        local s = g and g >= 0x10000 and sp_u64(g + 0x2ad0) or nil
        if s == speech.s then
            memory.write(s + 0x498, speech.old.c)
            memory.write(s + 0xc318, speech.old.r)
        end
        log(string.format("[FinalExhibition] speech: match over, %d write(s); old values %s", speech.writes, s == speech.s and "put back" or "not needed (state gone)"))
    end
    speech.s, speech.old, speech.writes = nil, nil, 0
end

function m.set_teams(ctx, home, away)
    applied_mis, cur = nil, nil
    local a = addr_of(ctx.mis)
    local comp_mem = a and ffi.cast("int32_t*", a)[0] or nil
    if tonumber(ctx.tournament_id) == WC_TID and comp_mem == WC_COMP then
        cur = national(home, away)
    elseif finals_row and #PICK > 0 and pick_i > 0 then
        local e = PICK[pick_i]
        cur = { name = e.name, comp = e.comp, rid = e.rid, why = "chosen in the Finais list" }
    elseif mode == "clubs" and tonumber(ctx.tournament_id) == 65535 then
        cur = clubs(ctx)
    elseif manual and tonumber(ctx.tournament_id) == 65535 then
        local e = LIST[sel]
        cur = { name = e[1], comp = e[2], rid = e[3], why = "chosen on the Sider page" }
    end
    if cur and not GAME[cur.comp] then world_look(ctx, string.format("teams %s v %s", tostring(home), tostring(away))) end
    deferred, suspended = false, false
    if cur then apply(ctx, string.format("teams %s v %s", tostring(home), tostring(away))) end
end

function m.after_set_conditions(ctx)
    if not cur then return end
    if deferred and applied_mis ~= nil then
        deferred = false
        write(ctx, applied_mis)
        log("[FinalExhibition] match start: final written into the match info now")
    end
    apply(ctx, "match start")
end

function m.data_ready(ctx, filename)
    if type(filename) ~= "string" then return end
    local p = string.find(string.lower(filename), "script\\flow\\", 1, true)
    if p == nil then return end
    local name = string.sub(filename, p + 12)
    if name == "Exhibition\\ExhibiFlowInit.json" and prev_flow == "TopMenu\\TopMenuModeInit.json" then
        finals_row = (#PICK > 0)
        pick_i = 0
        log("[FinalExhibition] Partida Local opened: card = Partida normal (LB/RB to choose a final)")
    elseif name == "Exhibition\\ExhibiFlowInit.json" and prev_flow == "TopMenu\\TopMenuNew.json" then
        finals_row = (#PICK > 0)
        mode = finals_row and nil or "clubs"
        log("[FinalExhibition] Finais row opened" .. (finals_row and (", list at " .. PICK[pick_i].name) or ""))
    elseif finals_row and name == "Exhibition\\ExhibiSideSetting.json" then
        picker_on = true
    elseif finals_row and (name == "Exhibition\\ExhibiUgcCheck.json" or name == "Exhibition\\ExhibiTeamSel.json"
            or name == "Exhibition\\ExhibiFlowEnd.json") then
        picker_on = false
    elseif name == "TopMenu\\TopMenu.json" or name == "TopMenu\\TopMenuNew.json" then
        mode = nil
        finals_row, picker_on = false, false
        if chooser then log("[FinalExhibition] competition list closed") end
        chooser = false
        cur, applied_mis = nil, nil
    end
    prev_flow = name
    if cur and applied_mis ~= nil and finals_row then
        if name == "MatchMenuSub\\MatchMenuSubGeneralSettings.json" then
            suspended = true
            ffi.cast("int32_t*", applied_mis)[0] = -1
            ffi.cast("uint16_t*", applied_mis + 0x0A)[0] = 0xFFFF
            ffi.cast("uint8_t*", applied_mis)[0x10] = 55
            ffi.cast("uint8_t*", applied_mis)[0x18] = 2
            ffi.cast("uint8_t*", applied_mis)[0x1c] = 0x0a
            log("[FinalExhibition] general settings open: exhibition values back for now")
            return
        elseif suspended and string.sub(name, 1, 13) ~= "MatchMenuSub\\" or (suspended and name == "MatchMenuSub\\MatchMenuSubReturn.json") then
            suspended = false
            write(ctx, applied_mis)
            log("[FinalExhibition] general settings closed: final written again")
        end
    end
    if cur then apply(ctx, "screen " .. name) end
end

function m.context_reset(ctx) speech_restore() applied_mis = nil end

-- 0.3 test: the Final row goes to the competition list; while it is open we serve our own LeagueSel.json
-- (proceed -> exhibition) and log every file the list asks for, to learn how the chosen competition shows.
function m.make_key(ctx, filename)
    if type(filename) ~= "string" then return nil end
    speech_write()
    if cur and finals_row and string.find(string.lower(filename), "sound\\config\\rc\\rc_config.bin", 1, true) then
        log("[FinalExhibition] final commentary rules served (rc_config_final.bin)")
        return "FinalExhibition|" .. folder .. "rc_config_final.bin"
    end
    if false and cur and finals_row and string.find(filename, "MatchMenuSub\\MatchMenuEnd.json", 1, true) then  -- 0.5.4: off, changed nothing
        log("[FinalExhibition] kick-off goes to Common/CmnMatchInit (career match init test)")
        return "FinalExhibition|" .. folder .. "MatchMenuEnd_final.json"
    end
    if string.find(filename, "League\\LeagueSel.json", 1, true) and prev_flow == "TopMenu\\TopMenuNew.json" then
        chooser = true
        log("[FinalExhibition] Final row -> competition list (our LeagueSel.json)")
    end
    if chooser then
        if chooser_logged < 400 then
            chooser_logged = chooser_logged + 1
            log(string.format("[FinalExhibition] list %s asks %s", os.date("%H:%M:%S"), filename))
        end
        if chooser_flow and string.find(filename, "League\\LeagueSel.json", 1, true) then
            return "FinalExhibition|" .. chooser_flow
        end
    end
    return nil
end

function m.get_filepath(ctx, filename, key)
    if type(key) == "string" and string.sub(key, 1, 16) == "FinalExhibition|" then return string.sub(key, 17) end
    return nil
end

local function save()
    local f = io.open(folder .. "settings.txt", "w")
    if f then f:write(string.format("armed = %s\nselected = %d\npick = %d\n", manual and "1" or "0", sel, pick_i)); f:close() end
end

local function load()
    local f = io.open(folder .. "settings.txt", "r")
    if not f then return end
    for line in f:lines() do
        local k, v = string.match(line, "^(%w+)%s*=%s*(%d+)")
        if k == "armed" then manual = (v == "1") end
        if k == "selected" then sel = tonumber(v) or 1 end
        if k == "pick" then pick_i = tonumber(v) or 1 end
    end
    f:close()
    if sel < 1 or sel > #LIST then sel = 1 end
end

function m.key_down(ctx, vkey)
    if vkey == KEY_TOGGLE then manual = not manual; save()
    elseif vkey == KEY_PREV then sel = sel > 1 and sel - 1 or #LIST; save()
    elseif vkey == KEY_NEXT then sel = sel < #LIST and sel + 1 or 1; save()
    elseif vkey == KEY_BACK10 then sel = math.max(1, sel - 10); save()
    elseif vkey == KEY_FWD10 then sel = math.min(#LIST, sel + 10); save()
    end
end

function m.overlay_on(ctx)
    local lines = {}
    for k = math.max(1, sel - 3), math.min(#LIST, sel + 3) do
        lines[#lines + 1] = (k == sel and ">> " or "   ") .. LIST[k][1]
    end
    return string.format("FINAL EXHIBITION %s - finals start from Partida > Final - Clubes / Final - Selecoes (no keys needed)\n" ..
        "Manual final in Partida Local (optional): %s   [F9] on/off   [ ] previous/next   [-] [=] jump 10   (%d/%d)\n\n%s\n\nLast match: %s",
        m.version, manual and "ON" or "off", sel, #LIST, table.concat(lines, "\n"), last_note)
end

local function load_picker()
    local f = io.open(folder .. "picker.txt", "r")
    if not f then return end
    for line in f:lines() do
        local c, t, _, rest = string.match(line, "^%s*(%d+)%s+(%d+)%s+(%d+)%s+(.*)$")
        if c then
            local r, n = string.match(rest, "^(.-)|(.*)$")
            PICK[#PICK + 1] = { comp = tonumber(c), rid = tonumber(t), region = r, name = n }
        end
    end
    f:close()
end

local function setup_xinput()
    if ffi.os ~= "Windows" then return end
    ffi.cdef[[
        typedef struct { uint32_t pkt; uint16_t buttons; uint8_t lt, rt; int16_t lx, ly, rx, ry; } fe_xinput_state;
        void* fe_LoadLibraryA(const char*) __asm__("LoadLibraryA");
        void* fe_GetProcAddress(void*, const char*) __asm__("GetProcAddress");
    ]]
    local h = ffi.C.fe_LoadLibraryA("xinput1_4.dll")
    if h == nil then h = ffi.C.fe_LoadLibraryA("xinput9_1_0.dll") end
    if h == nil then log("[FinalExhibition] no XInput: the Finais list cannot be changed with the controller"); return end
    local f = ffi.C.fe_GetProcAddress(h, "XInputGetState")
    if f == nil then return end
    xi_get = ffi.cast("uint32_t (__stdcall *)(uint32_t, fe_xinput_state*)", f)
    xi_state = ffi.new("fe_xinput_state")
end

local function region_jump(dir)
    local r = PICK[pick_i].region
    local i = pick_i
    for _ = 1, #PICK do
        i = i + dir
        if i < 1 then i = #PICK elseif i > #PICK then i = 1 end
        if PICK[i].region ~= r then
            if dir < 0 then  -- go to the first entry of that region
                local r2 = PICK[i].region
                while i > 1 and PICK[i - 1].region == r2 do i = i - 1 end
            end
            return i
        end
    end
    return pick_i
end

local function poll_pad()
    if not xi_get then return end
    local b, lt, rt = 0, 0, 0
    for port = 0, 3 do
        if xi_get(port, xi_state) == 0 then
            b = xi_state.buttons; lt = xi_state.lt; rt = xi_state.rt
            break
        end
    end
    local function has(v, f) return math.floor(v / f) % 2 == 1 end
    local now = { has(b, 0x0100), has(b, 0x0200), lt > 100, rt > 100 }
    local prev = xi_prev
    if type(prev) ~= "table" then prev = { false, false, false, false } end
    xi_prev = now
    local old = pick_i
    if now[1] and not prev[1] then pick_i = pick_i > 0 and pick_i - 1 or #PICK end      -- LB / L1 (0 = Partida normal)
    if now[2] and not prev[2] then pick_i = pick_i < #PICK and pick_i + 1 or 0 end      -- RB / R1
    if pick_i == 0 and (now[3] or now[4]) then pick_i = 1 end
    if now[3] and not prev[3] then pick_i = region_jump(-1) end                         -- LT / L2
    if now[4] and not prev[4] then pick_i = region_jump(1) end                          -- RT / R2
    if pick_i ~= old then save() end
end

local function picker_frame(o, sW, sH)
    if not (picker_on and #PICK > 0) then return nil end
    poll_pad()
    local W = tonumber(sW) or 0
    if W <= 0 then W = (o and o.image_width) or 1920 end
    if card_key ~= W then
        local w = math.floor(W * 0.52 + 0.5)
        card_o = { image_width = w, image_hmargin = math.floor((W - w) / 2), image_vmargin = math.floor(W * 0.03), image_alpha = 1.0 }
        card_key = W
    end
    return string.format("%scards\\%04d.png", folder, pick_i > 0 and PICK[pick_i].comp or 0), card_o
end

function m.init(ctx)
    if not ffi then error('FinalExhibition needs LuaJIT FFI: luajit.ext.enabled = 1 in sider.ini') end
    if folder:sub(1, 1) == "." then folder = ctx.sider_dir .. folder end
    if rules_path:sub(1, 1) == "." then rules_path = ctx.sider_dir .. rules_path end
    for i, e in ipairs(LIST) do COMPIDX[e[2]] = i end
    load_rules()
    load()
    chooser_flow = folder .. "LeagueSel_final.json"
    load_picker()
    if pick_i < 1 or pick_i > #PICK then pick_i = 1 end
    setup_xinput()
    local prev = ctx.club_intro_frame               -- show the card through Animation.lua's overlay page (as ClubIntro does)
    ctx.club_intro_frame = function(o, sW, sH)
        local img, oo = picker_frame(o, sW, sH)
        if img then return img, oo end
        if prev then return prev(o, sW, sH) end
        return nil
    end
    ctx.register("livecpk_make_key", m.make_key)
    ctx.register("livecpk_get_filepath", m.get_filepath)
    ctx.register("set_teams", m.set_teams)
    ctx.register("after_set_conditions", m.after_set_conditions)
    ctx.register("livecpk_data_ready", m.data_ready)
    ctx.register("context_reset", m.context_reset)
    ctx.register("key_down", m.key_down)
    ctx.register("overlay_on", m.overlay_on)
    local nn, nl = 0, 0
    for _ in pairs(NT) do nn = nn + 1 end
    for _ in pairs(LEAGUE_TID) do nl = nl + 1 end
    log(string.format("[FinalExhibition] %s loaded: %d finals, %d national teams, %d leagues from rules.txt", m.version, #LIST, nn, nl))
end

return m
