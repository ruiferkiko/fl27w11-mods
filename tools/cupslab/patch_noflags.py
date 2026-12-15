"""Claude for Bern, 5 Dec 2026. No country flag next to the world's continental leagues in Select Team
(CAF CL/CC 964/965 showed Egypt, ACL Two/Challenge 967/966 Qatar, OFC Pro League 968 New Zealand).
fl26comptab.lua builds its flag list from country= of the world file; this makes it skip those ids.
A Mod Studio build reinstalls the module: run again after every Build. --apply to write."""
import os, sys, time, shutil
p = os.path.expanduser('~/mnt/SP Football Life 2027/SiderAddons/modules/fl26comptab.lua')
s = open(p, encoding='utf-8', newline='').read()
old = '    if L.country then ID_COUNTRY[L.id] = L.country end'
new = ('    -- Claude 5 Dec 2026 (Bern): no flag for the continental leagues (CAF, AFC, OFC)\n'
       '    local NOFLAG = { [964] = true, [965] = true, [966] = true, [967] = true, [968] = true, [11] = true, [49] = true, [60] = true, [61] = true, [62] = true }\n'
       '    if L.country and not NOFLAG[L.id] then ID_COUNTRY[L.id] = L.country end')
if new in s: print('already patched'); sys.exit()
assert s.count(old) == 1, 'pattern not found'
if '--apply' in sys.argv:
    shutil.copy2(p, p + '.before-noflags-' + time.strftime('%Y%m%d-%H%M'))
    open(p + '.tmp', 'w', encoding='utf-8', newline='').write(s.replace(old, new)); os.replace(p + '.tmp', p); print('patched')
else: print('dry run ok')
