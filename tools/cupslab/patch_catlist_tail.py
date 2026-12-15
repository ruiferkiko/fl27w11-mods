"""Claude for Bern, 5 Dec 2026 (TEST). Select Team: the game's "AFC Champions League" row (region 25) and
"Outros Clubes (Asia)" (region 24) below the national teams and Classic Teams, above User data.
How: fl26catlist builds the region list the Select Team sort uses (0x140eadae0: position of a row's region
in that list); rows whose region is not in the list (national teams, Classic Teams) sort after all listed
ones. Leaving 24 and 25 out of the list puts those two rows with them. Side effect: Competition Info
(Master League > Database) loses those two categories. Run after every Mod Studio build. --undo to revert."""
import os, sys, shutil, time
p = os.path.expanduser('~/mnt/SP Football Life 2027/SiderAddons/modules/fl26catlist.lua')
s = open(p, 'rb').read().decode('utf-8')
anchor = '  local ids, have = {}, {}\n'
mark = '  have[24] = true; have[25] = true   -- patch_catlist_tail.py (Claude 5 Dec 2026): rows of regions 24/25 to the bottom\n'
nl = '\r\n' if '\r\n' in s else '\n'
anchor = anchor.replace('\n', nl); mark = mark.replace('\n', nl)
if '--undo' in sys.argv:
    new = s.replace(mark, '')
else:
    if mark in s: print('already patched'); sys.exit()
    assert s.count(anchor) == 1, 'anchor not found'
    new = s.replace(anchor, anchor + mark)
shutil.copy2(p, p + '.before-tail-' + time.strftime('%Y%m%d-%H%M'))
open(p + '.tmp', 'wb').write(new.encode('utf-8')); os.replace(p + '.tmp', p)
print('done', '--undo' in sys.argv)
