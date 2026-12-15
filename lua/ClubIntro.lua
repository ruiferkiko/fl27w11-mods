--[[
	ClubIntro 1.4 - Claude for Rui (Bern), 2026-11-29
	1.6 (30 Nov): two goal cards in a row for the clubs in double_goal (config.ini): the premium card, then the
	     club's own animated card. On the Afandix PL scoreboard those clubs get one card (their own animated one)
	     right after the Afandix strip has finished (Animation.lua tells when: ctx.claude_goal_strip).
	1.5: fix (Sider has no rawget: screen size now passed by Animation.lua) + small Golazo sign in the top-right corner
	     while the overlay is on (indicator, indicator_alpha in config.ini).
	1.4: a little transparency on everything (intro_alpha, team_alpha, card_alpha in config.ini) and
	     placement from the real screen size (16:10 screens like 2560x1600: picture centred, nothing cut off).

	1) Club intros: while a match is loading, the home club's intro animation plays full screen,
	   then the away club's. A club without an intro is skipped.
	2) Goal cards: when a team scores, its animated GOAL card plays as a box on the screen,
	   on any scoreboard (not in penalty shoot-outs). Skipped when the Afandix Premier League scoreboard
	   is on and the club has its own Afandix goal strip (that one plays instead).
	3) Team cards (1.3): during the entrance, a line-up card for each team (crest, name, 3-letter code,
	   club colours) slides in at the bottom of the screen. They start when the game loads the entrance
	   files set in config.ini (team_card_home / team_card_away). Skipped for Afandix PL clubs on the
	   Afandix Premier League scoreboard (its own formation cards play instead).
	4) Premium clubs (1.3): clubs in premium-map.txt use their own longer intro and goal card
	   (premium\<id>\ and premium\goal\<id>\).

	Files:   content\club-intros\<team id>\0001.jpg ...           intros (960x540, 24 per second)   map.txt
	         content\club-intros\goal\<team id>\0001.jpg ...      goal cards (640x360)               goal-map.txt
	         content\club-intros\team\<team id>\0001.png ...      team cards (1920x1080 with transparency) team-map.txt
	         content\club-intros\premium\<team id>\, premium\goal\<team id>\                         premium-map.txt
	         content\club-intros\config.ini                         switches, card size/place, team card triggers
	Drawing: through Animation.lua's overlay page (Animation.lua asks ctx.club_intro_frame(opts) every frame).
	Keys:    Esc or Enter stops an intro.
	Off:     intros = 0 / goal_cards = 0 / team_cards = 0 in config.ini, or remove  lua.module = "ClubIntro.lua"  from sider.ini.
]]

local m = { version = "1.6" }

local root = ".\\content\\club-intros\\"
local FPS = 24
local MAX_SECONDS = 16.0
local intros_on = true
local cards_on = true
local tcards_on = true
local premium_on = true
local CARD_W = 0.36       -- goal card width, part of the screen width
local CARD_TOP = 0.045    -- goal card gap, part of the screen width
local CARD_ALPHA = 0.85
local INDICATOR = true
local INDICATOR_ALPHA = 0.35
local INTRO_ALPHA = 0.85
local TEAM_ALPHA = 0.9
local TC_HOME = "ent_020_order02_st000_mob.fdc"
local TC_AWAY = "ent_022_pl_cmn_home.fdc"
local LOG_FILES = 0         -- log the cut-scene files of each match (to find the moment for team cards); 0 = off
local log_left, log_t0 = 0, 0

local CTX
local clips, cards, tcards, afandix = {}, {}, {}, {}
local pintro, pgoal = {}, {}
local home_id, away_id
local queue, t0                    -- running intro
local card_id, card_n, card_t0, card_dir     -- running goal card
local card_q, goal_t = nil, 0                -- 1.6: goal cards still to come {n, dir, after_strip}
local double_goal = {}
local tc_id, tc_n, tc_t0           -- running team card
local tc_done_h, tc_done_a = false, false
local cur_h, cur_a = 0, 0
local last_poll = 0
local full_o, team_o, card_o, last_key

local function load_config()
	local f = io.open(root .. "config.ini", "r")
	if not f then return end
	for line in f:lines() do
		local k, v = line:match("^%s*([%w_]+)%s*=%s*([^%s;]+)")
		if k == "enabled" or k == "intros" then intros_on = (v ~= "0") end
		if k == "goal_cards" then cards_on = (v ~= "0") end
		if k == "team_cards" then tcards_on = (v ~= "0") end
		if k == "premium" then premium_on = (v ~= "0") end
		if k == "fps" and tonumber(v) then FPS = tonumber(v) end
		if k == "max_seconds" and tonumber(v) then MAX_SECONDS = tonumber(v) end
		if k == "card_width" and tonumber(v) then CARD_W = tonumber(v) end
		if k == "card_top" and tonumber(v) then CARD_TOP = tonumber(v) end
		if k == "card_alpha" and tonumber(v) then CARD_ALPHA = tonumber(v) end
		if k == "intro_alpha" and tonumber(v) then INTRO_ALPHA = tonumber(v) end
		if k == "team_alpha" and tonumber(v) then TEAM_ALPHA = tonumber(v) end
		if k == "indicator" then INDICATOR = (v ~= "0") end
		if k == "indicator_alpha" and tonumber(v) then INDICATOR_ALPHA = tonumber(v) end
		if k == "log_files" and tonumber(v) then LOG_FILES = tonumber(v) end
		if k == "team_card_home" then TC_HOME = v end
		if k == "team_card_away" then TC_AWAY = v end
		if k == "double_goal" then
			for id in v:gmatch("%d+") do double_goal[tonumber(id)] = true end
		end
	end
	f:close()
end

local function load_list(path, t)
	local n = 0
	local f = io.open(path, "r")
	if not f then return 0 end
	for line in f:lines() do
		local id, cnt = line:match("^%s*(%d+)%s*,%s*(%d+)")
		if id then
			t[tonumber(id)] = tonumber(cnt)
			n = n + 1
		end
	end
	f:close()
	return n
end

local function load_premium(path)
	local n = 0
	local f = io.open(path, "r")
	if not f then return 0 end
	for line in f:lines() do
		local id, a, b = line:match("^%s*(%d+)%s*,%s*(%d+)%s*,%s*(%d+)")
		if id then
			id = tonumber(id)
			if tonumber(a) > 0 then pintro[id] = tonumber(a) end
			if tonumber(b) > 0 then pgoal[id] = tonumber(b) end
			n = n + 1
		end
	end
	f:close()
	return n
end

local function load_afandix()
	local f = io.open(CTX.sider_dir .. "content\\goal-animation\\map.txt", "r")
	if not f then return end
	for line in f:lines() do
		local id = line:match("^%s*(%d+)%s*,")
		if id then afandix[tonumber(id)] = true end
	end
	f:close()
end

local function afandix_plays(id)
	if not afandix[id] then return false end
	local sb = CTX.scoreboard_server and CTX.scoreboard_server["active_scoreboard"] or ""
	return sb:match("Afandix Premier League$") ~= nil
end

local function set_teams(ctx, home, away)
	home_id = tonumber(home)
	away_id = tonumber(away)
end

local function intro_entry(id)
	if not id then return nil end
	if premium_on and pintro[id] then return { dir = root .. "premium\\" .. id .. "\\", frames = pintro[id], id = id } end
	if clips[id] then return { dir = root .. id .. "\\", frames = clips[id], id = id } end
	return nil
end

local function after_set_conditions(ctx)
	queue, t0 = nil, nil
	card_id = nil
	card_q = nil
	tc_id = nil
	tc_done_h, tc_done_a = false, false
	cur_h, cur_a = 0, 0
	log_left, log_t0 = LOG_FILES, os.clock()
	if not intros_on then return end
	local q = {}
	local e1 = intro_entry(home_id)
	local e2 = (away_id ~= home_id) and intro_entry(away_id) or nil
	if e1 then q[#q + 1] = e1 end
	if e2 then q[#q + 1] = e2 end
	if #q == 0 then
		log(string.format("ClubIntro: no intro for %s / %s", tostring(home_id), tostring(away_id)))
		return
	end
	queue = q
	t0 = os.clock()
	log(string.format("ClubIntro: playing %s%s", q[1].id, q[2] and (" then " .. q[2].id) or ""))
end

local function make_opts(o, sW, sH)
	local sw = (o and o.image_width) or 1920
	local W = tonumber(sW) or 0
	local H = tonumber(sH) or 0
	local key = sw .. "x" .. W .. "x" .. H
	if key == last_key then return end
	local fw, hm, vm
	if W > 0 and H > 0 then
		if W * 9 <= H * 16 then             -- 16:9 or taller (16:10): full width, centred up/down
			fw = W; hm = 0; vm = math.floor((H - W * 9 / 16) / 2)
		else                                -- wider than 16:9: full height, centred left/right
			fw = math.floor(H * 16 / 9); hm = math.floor((W - fw) / 2); vm = 0
		end
	else
		W = sw
		fw = sw; hm = (o and o.image_hmargin) or 0; vm = (o and o.image_vmargin) or 0
	end
	full_o = { image_width = fw, image_hmargin = hm, image_vmargin = vm, image_alpha = INTRO_ALPHA }
	team_o = { image_width = fw, image_hmargin = hm, image_vmargin = vm, image_alpha = TEAM_ALPHA }
	local w = math.floor(W * CARD_W + 0.5)
	card_o = { image_width = w, image_hmargin = math.floor((W - w) / 2), image_vmargin = math.floor(W * CARD_TOP), image_alpha = CARD_ALPHA }
	last_key = key
	log(string.format("ClubIntro: screen %dx%d, full picture %d wide at %d,%d", W, H, fw, hm, vm))
end

local function poll_goals()
	local now = os.clock()
	if now - last_poll < 0.25 then return end
	last_poll = now
	if not (match and match.stats) then return end
	local st = match.stats()
	if not st then return end
	local h, a = st.home_score or 0, st.away_score or 0
	if h < cur_h or a < cur_a then
		cur_h, cur_a = h, a
		return
	end
	if h == cur_h and a == cur_a then return end
	local who = (h > cur_h) and home_id or away_id
	cur_h, cur_a = h, a
	if (st.period or 0) >= 5 or not who then return end
	local prem = premium_on and pgoal[who] and { n = pgoal[who], dir = root .. "premium\\goal\\" .. who .. "\\" } or nil
	local own = cards[who] and { n = cards[who], dir = root .. "goal\\" .. who .. "\\" } or nil
	local q = {}
	if afandix_plays(who) then
		if double_goal[who] and (own or prem) then
			local c = own or prem
			q[1] = { n = c.n, dir = c.dir, after_strip = true }
			log("ClubIntro: goal by " .. who .. " - Afandix strip first, then the club card")
		else
			log("ClubIntro: goal by " .. who .. " - Afandix strip plays instead")
			return
		end
	else
		if prem then q[#q + 1] = prem end
		if double_goal[who] and own and (prem or #q == 0) then q[#q + 1] = own end
		if #q == 0 and own then q[1] = own end
		if #q == 0 then return end
	end
	card_id = nil
	card_q, goal_t = q, now
	log("ClubIntro: goal card for " .. who .. " (" .. #q .. " card" .. (#q > 1 and "s" or "") .. ")")
end

-- 1.6: start the next goal card from the queue when it may start
local function next_card(now)
	if not card_q or #card_q == 0 then card_q = nil return end
	local c = card_q[1]
	if c.after_strip then
		if now - goal_t < 1.0 then return end
		if CTX.claude_goal_strip and now - goal_t < 15 then return end
	end
	table.remove(card_q, 1)
	card_id, card_n, card_t0, card_dir = c.dir, c.n, now, c.dir
end

local function start_team_card(id, side)
	if not (tcards_on and id and tcards[id]) then return end
	if afandix_plays(id) then
		log("ClubIntro: " .. side .. " team card " .. id .. " - Afandix formation card plays instead")
		return
	end
	tc_id, tc_n, tc_t0 = id, tcards[id], os.clock()
	log("ClubIntro: " .. side .. " team card for " .. id)
end

-- called by Animation.lua every overlay frame: returns picture and options to show now, or nil
local function frame_now(o, sW, sH)
	if queue then
		local t = os.clock() - t0
		if t < 0 or t > MAX_SECONDS then
			queue = nil
		else
			local idx = math.floor(t * FPS) + 1
			for i = 1, #queue do
				local c = queue[i]
				if idx <= c.frames then
					make_opts(o, sW, sH)
					return string.format("%s%04d.jpg", c.dir, idx), full_o
				end
				idx = idx - c.frames
			end
			queue = nil
		end
	end
	if tc_id then
		local idx = math.floor((os.clock() - tc_t0) * FPS) + 1
		if idx >= 1 and idx <= tc_n then
			make_opts(o, sW, sH)
			return string.format("%steam\\%d\\%04d.png", root, tc_id, idx), team_o
		end
		tc_id = nil
	end
	if cards_on then
		poll_goals()
		if not card_id and card_q then next_card(os.clock()) end
		if card_id then
			local idx = math.floor((os.clock() - card_t0) * FPS) + 1
			if idx >= 1 and idx <= card_n then
				make_opts(o, sW, sH)
				return string.format("%s%04d.jpg", card_dir, idx), card_o
			end
			card_id = nil
			if card_q then
				next_card(os.clock())
				if card_id then
					make_opts(o, sW, sH)
					return string.format("%s%04d.jpg", card_dir, 1), card_o
				end
			end
		end
	end
	return nil
end


-- 1.5: small sign in the top-right corner while the overlay is on (Animation.lua asks when it has nothing to show)
local ind_key, ind_path, ind_o
local function idle_frame(o, sW, sH)
	if not INDICATOR then return nil end
	local W = tonumber(sW) or 0
	local H = tonumber(sH) or 0
	local key = tostring(W) .. "x" .. tostring(H)
	if key ~= ind_key then
		local name = "16x9"
		if W > 0 and H > 0 then
			local r = W / H
			if r < 1.7 then name = "16x10"
			elseif r > 3.0 then name = "32x9"
			elseif r > 2.1 then name = "21x9" end
		else
			W = (o and o.image_width) or 1920
		end
		ind_path = root .. "indicator\\golazo_" .. name .. ".png"
		ind_o = { image_width = W, image_hmargin = 0, image_vmargin = 0, image_alpha = INDICATOR_ALPHA }
		ind_key = key
	end
	return ind_path, ind_o
end

local function data_ready(ctx, filename)
	if type(filename) ~= "string" then return end
	if not tc_done_h and filename:find(TC_HOME, 1, true) then
		tc_done_h = true
		start_team_card(home_id, "home")
	elseif not tc_done_a and filename:find(TC_AWAY, 1, true) then
		tc_done_a = true
		start_team_card(away_id, "away")
	end
	if log_left <= 0 then return end
	if filename:find("%.fdc$") or filename:find("\\script\\flow\\Match\\") then
		log_left = log_left - 1
		log(string.format("ClubIntro: %.1fs %s", os.clock() - log_t0, filename))
	end
end

local function key_down(ctx, vkey)
	if queue and (vkey == 0x1B or vkey == 0x0D) then
		queue = nil
		log("ClubIntro: intro stopped by key")
	end
end

local function init(ctx)
	CTX = ctx
	if root:sub(1, 1) == "." then root = ctx.sider_dir .. root end
	load_config()
	local n1 = load_list(root .. "map.txt", clips)
	local n2 = load_list(root .. "goal-map.txt", cards)
	local n3 = load_list(root .. "team-map.txt", tcards)
	local n4 = load_premium(root .. "premium-map.txt")
	load_afandix()
	log(string.format("ClubIntro %s: %d intros (on=%s), %d goal cards (on=%s), %d team cards (on=%s), %d premium clubs (on=%s)",
		m.version, n1, tostring(intros_on), n2, tostring(cards_on), n3, tostring(tcards_on), n4, tostring(premium_on)))
	ctx.club_intro_frame = frame_now
	ctx.club_intro_idle = idle_frame
	ctx.register("set_teams", set_teams)
	ctx.register("after_set_conditions", after_set_conditions)
	ctx.register("key_down", key_down)
	ctx.register("livecpk_data_ready", data_ready)
end

m.init = init
return m
