"""CupsLab stage 2 (Claude for Bern, 4 Dec 2026): after Mod Studio builds the world, turn its fixed-club July cups
into cups of real qualifiers. Read out of fl26swiss.dll (Ghidra, FUN_180048bf0 = the cup filler) and fl26swiss.lua:
  entry=<reg>:0        the winner of that competition (the game's own 'rights' lookup, the way the game fills the
                       UEFA Super Cup; Mod Studio's Recopa line is entry=10:0,622:0)
  alt=<n>:<league>:<from>   if entry n has no winner, or its club is already in the cup: the next free place of
                       that league's last table, from place <from> (kept table -> squad strength -> list order)
  first=<team>,...     per entry, the club used when both fail (season one)
A cup whose entries cannot all be found is simply not started that season (DLL: 'only N of M clubs found').
Also (LPRE below): the CONCACAF Champions Cup pre-round takes four clubs of the Other North America pool, as
'association sources' (32768 + country id : rank; the DLL ranks that country's pool clubs by squad strength - the
mechanism Mod Studio uses for Bolivia/Ecuador/Paraguay/Venezuela). They are the SECOND club of their tie, so if one
cannot be found the tie falls back to its first club (the MLS one), as the DLL does for a pre-round that is not played.
Status 4 Dec 2026: read in the decompiled DLL and in fl26swiss.lua, not yet seen running - check sider.log in a career.
Patches both copies of fl26world.txt (line ends kept as they are); the file as Mod Studio wrote it is kept once
beside each as fl26world.txt.modstudio-<build time>. Re-run after every Mod Studio Build.
Usage: python3 patch_ccups.py [--apply]"""
import os, re, sys, shutil, time
HOME = os.path.expanduser('~')
SA = HOME + '/mnt/SP Football Life 2027/SiderAddons/'
FILES = [SA + 'modules/fl26world.txt', SA + 'livecpk/_FL26Megapack/fl26world.txt']
CUPS = {
    'FIFA Intercontinental Cup': dict(
        # UCL final, Libertadores final, AFC CL Elite knockout, CONCACAF Champions Cup, CAF CL (league) champion,
        # OFC Pro League champion, Copa Sudamericana, Europa League final
        entry=['4:0', '10:0', '16:0', '623:0', '964:0', '968:0', '622:0', '6:0'],
        alt=['5:964:1', '6:968:1'],
        first=[109, 1248, 1489, 1778, 73029, 72290, 1237, 179]),
    'Leagues Cup': dict(
        # Liga MX: Clausura champion, Apertura champion, then the next best of the last table (x2)
        # MLS: champion, U.S. Open Cup winner, then the next best of the table (x2)
        entry=['749:0', '748:0', '221:0', '221:0', '51:0', '54:0', '51:0', '51:0'],
        alt=['1:221:1', '2:221:1', '3:221:1', '4:221:1', '5:51:1', '6:51:1', '7:51:1', '8:51:1'],
        # season one, if nothing else is found: the clubs Mod Studio built the cup with (none of them is in the
        # Intercontinental Cup's list, so no club starts in both July cups)
        first=[73241, 1265, 73242, 73243, 4163, 5738, 5741, 4151]),
}
# league lines: extra key=value put in front of ' name=' (only if the key is not on the line yet)
# Campeones Cup (259) is Liga MX's own super cup (scup=259): fl26swiss plays it between the Liga MX champion and the
# winner of the line's first cup= (fl26swiss.lua 290/995; the DLL keeps 'cup reg N won by ...' in its July teardown).
# Mod Studio leaves cup= off (Liga MX's Copa MX is filled by region), so cup=166 makes the second club the MLS
# champion. Read in fl26swiss.lua / fl26chain.lua / fl26joindll.lua: no other module uses cup=166 on this line
# (fl26chain needs cuptop/cuplow or above=, fl26joindll only cups > 175, fl26swiss 831 only with cupall=1).
LEAGUE_EXTRA = {221: {'cup': '166'}}
# pre-round lines by regulation id: the whole entry list (pairs = ties)
LPRE = {
    # CONCACAF Champions Cup pre-round (v7, 5 Dec 2026): 16 clubs = Liga MX 5, MLS 5, CONCACAF Central American Cup
    # (reg 11) 4, CONCACAF Caribbean Cup (reg 60) 2 - the real 18 / 6 / 3 split scaled to 16. The Central American
    # and Caribbean clubs are the SECOND club of their tie (a failed lookup falls back to the first club).
    # Was (v3-v6): Liga MX 1-4 v MLS 1-4, MLS 5-8 v pool associations 32880/32889/32896/32878 (pools gone in v7).
    707: ['221:1', '60:2', '51:1', '11:4', '221:2', '11:3', '51:2', '60:1',
          '221:3', '11:2', '51:3', '11:1', '221:4', '51:5', '51:4', '221:5'],
}
apply = '--apply' in sys.argv
for f in FILES:
    raw = open(f, 'rb').read().decode('utf-8')
    eol = '\r\n' if '\r\n' in raw else '\n'
    out, n = [], 0
    for line in raw.split(eol):
        name = re.search(r'\sname=(.*)$', line)
        lg = re.match(r'league (\d+) ', line)
        if lg and int(lg.group(1)) in LEAGUE_EXTRA and name:
            add = ''.join(' %s=%s' % kv for kv in LEAGUE_EXTRA[int(lg.group(1))].items()
                          if not re.search(r'\s%s=' % kv[0], line))
            if add:
                line = line[:name.start()] + add + line[name.start():]
                n += 1
                print('  ', line[:260])
        pre = re.match(r'lpre (\d+) ', line)
        if pre and int(pre.group(1)) in LPRE:
            new = re.sub(r'(\s)entry=[\d:,]+', lambda m: m.group(1) + 'entry=' + ','.join(LPRE[int(pre.group(1))]), line, count=1)
            if new != line: n += 1
            line = new
            print('  ', line[:260])
        if line.startswith('ccup ') and name and name.group(1).strip() in CUPS:
            c = CUPS[name.group(1).strip()]
            head = re.sub(r'\s(entry|clubs|first|alt)=[\d:,]+', '', line[:name.start()])
            head += ' entry=' + ','.join(c['entry'])
            if c.get('alt'): head += ' alt=' + ','.join(c['alt'])
            if c.get('first'): head += ' first=' + ','.join(map(str, c['first']))
            new = head + ' name=' + name.group(1).strip()
            if new != line: n += 1
            line = new
            print('  ', line[:260])
        out.append(line)
    print(os.path.relpath(f, SA), '-', n, 'line(s)', 'patched' if apply else 'would change (dry run)', '| line ends', repr(eol))
    if apply and n:
        bk = f + '.modstudio-' + time.strftime('%Y%m%d-%H%M', time.localtime(os.path.getmtime(f)))
        if not os.path.exists(bk) and 'first=' not in raw.split('name=FIFA Intercontinental Cup')[0][-400:]:
            shutil.copy2(f, bk)
        open(f + '.tmp', 'wb').write(eol.join(out).encode('utf-8'))
        os.replace(f + '.tmp', f)
