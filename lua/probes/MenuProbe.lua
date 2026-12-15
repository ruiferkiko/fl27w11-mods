-- MenuProbe.lua (Claude, 5 Dec 2026) - READ ONLY, one run: finds where the game keeps its top-menu rows
-- (event names such as "05_freeTraining" and the label ids) and writes what it finds to
-- content\menu-probe\probe.txt. Changes nothing. Remove its sider.ini line after one run.
local m = {}
local out = {}
local function w(s) out[#out + 1] = s end

local function num(a) if type(a) == "number" then return a end return tonumber(tostring(a)) or tonumber(("%p"):format(a)) end

local function hexdump(a, n)
    local s = memory.read(a, n)
    if not s then return "(unreadable)" end
    local t = {}
    for i = 1, #s, 16 do
        local chunk = string.sub(s, i, i + 15)
        local hx = string.gsub(chunk, ".", function(c) return string.format("%02x ", string.byte(c)) end)
        local asc = string.gsub(chunk, "[^%g ]", ".")
        t[#t + 1] = string.format("%012x  %-48s %s", a + i - 1, hx, asc)
    end
    return table.concat(t, "\n")
end

local function find_all(pat, sections, limit)
    local hits = {}
    for _, sec in ipairs(sections) do
        local s, e = num(sec.start), num(sec.finish)
        local from = s
        while from and e and from < e and #hits < limit do
            local h = memory.search(pat, from, e)
            if not h then break end
            h = num(h)
            hits[#hits + 1] = { addr = h, sec = sec.name or "?" }
            from = h + 1
        end
    end
    return hits
end

local done = false
local function run(ctx)
    if done then return end
    done = true
    local t0 = os.clock()
    local info = memory.get_process_info()
    local secs = info and info.sections or {}
    w(string.format("base %s, %d sections", tostring(info and info.base), #secs))
    for _, s in ipairs(secs) do w(string.format("  %s %s-%s", tostring(s.name), tostring(s.start), tostring(s.finish))) end
    local pats = { "05_freeTraining", "00_exhibition", "21_systemsettings", "TopMenuNew", "TopMenuModeInit", "MDSL1_W_651", "T4_W_293", "T4W_293",
                   "TERMPES_C_057", "MDSL1_W_550", "ExhibiFlowInit", "MatchDirectReplay" }
    for _, p in ipairs(pats) do
        local hits = find_all(p, secs, 12)
        w(string.format("\n== %q: %d hit(s)", p, #hits))
        for _, h in ipairs(hits) do
            w(string.format("-- string at %x (%s)", h.addr, h.sec))
            w(hexdump(h.addr - 64, 192))
            local ptr = memory.pack("u64", h.addr)
            local refs = find_all(ptr, secs, 8)
            for _, r in ipairs(refs) do
                w(string.format("   pointer to it at %x (%s):", r.addr, r.sec))
                w(hexdump(r.addr - 256, 640))
            end
        end
    end
    w(string.format("\nsearch took %.1f s", os.clock() - t0))
    local dir = ctx.sider_dir .. "content\\menu-probe\\"
    local f = io.open(dir .. "probe.txt", "w")
    if f then f:write(table.concat(out, "\n")); f:close(); log("[MenuProbe] wrote " .. dir .. "probe.txt")
    else log("[MenuProbe] could not write " .. dir .. "probe.txt") end
end

function m.data_ready(ctx, filename)
    if not done and type(filename) == "string" and string.find(filename, "TopMenuNew.json", 1, true) then run(ctx) end
end

function m.init(ctx)
    ctx.register("livecpk_data_ready", m.data_ready)
    log("[MenuProbe] waiting for the main menu")
end

return m
