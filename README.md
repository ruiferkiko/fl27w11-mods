# fl27-mods

Our own tools, Lua modules and notes for modding **SP Football Life 2027 (FL27)** on PC.

This repo contains only code and text we wrote. It does **not** contain game files, other people's mods,
logos, kits, crests, sponsor or club branding, videos, or save files. You need your own copy of the game.
Not affiliated with Konami, the SP Football Life team or any club or competition named in the code.

## What is here

| Folder | What it does |
| --- | --- |
| `lua/` | Sider Lua modules. `TondelaAdboards.lua` serves a custom LED advertising-board movie for one club's home matches. |
| `tools/` | Python helpers for the game's menu `.bin` files (`fl27bin.py`, `txp2.py`, `lzss.c`). |
| `tools/scoreboards/` | Scripts that generate and validate scoreboard packs from JSON configs. |
| `tools/cupslab/` | The "Cups Lab" chain: patches and checks (`check_world.py`) that run after a Mod Studio build to add custom cups. |
| `tools/tondela-adboards/` | Builds the LED-board `.usm` movie (video-only muxer, tile replacement). |
| `tools/texture-audit/` | `dds_audit.py`: finds uncompressed or mipmap-less textures and the VRAM a compressed copy would save. Works for any game that uses .dds. |
| `docs/` | Working notes: `cupslab-chain.txt`, and `performance-ideas.md` (disk, VRAM, DXVK, Neural Texture Compression). |

## Notes

- Scripts were written for a Windows setup and still contain the author's example paths (for example `C:\FL27Tools\...`). Adjust them for your machine.
- Several scripts edit game data. **Always make a backup first.**
- Written with help from Claude (Anthropic). Provided as is, no warranty.

## License

MIT, see `LICENSE`.
