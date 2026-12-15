# Making FL27 (and other old DirectX games) lighter: what works, what doesn't yet

Notes from tuning a heavily modded SP Football Life 2027 (PES 2021 engine, Direct3D 11) on an
RTX 4070 Laptop (8 GB VRAM). Everything here is open (MIT) and meant to be reused for other games.
Each idea is marked **Done** (we did it), **Try** (should work, not measured yet) or **Research** (an idea).

## 1. Disk: hard links for duplicate files (Done)
Mod packs copy the same files again and again (stadium textures, goal nets, face packs).
We hashed every file, compared candidates byte by byte, and replaced duplicates with NTFS hard
links: 81,706 files, **146 GB freed**, nothing changed for the game.
- Never edit a hard-linked file in place: that changes every copy. Write a new file and rename it.
- Explorer's folder size still counts every link; only the drive's free space shows the gain.
- Works for any game on NTFS. A tool for this is a good next addition to this repo.

## 2. VRAM: block-compress and mipmap mod textures (Try)
The game itself ships compressed textures, but many mods ship **uncompressed RGBA** (32 bits per
pixel) or **no mipmaps**. A 2048x2048 RGBA texture is 16 MB in VRAM; as BC1 with mips it is 2.7 MB,
as BC3/BC7 5.3 MB. Missing mipmaps also cause shimmering in the distance.
- [`tools/texture-audit/dds_audit.py`](../tools/texture-audit/dds_audit.py) lists every .dds in a
  folder with its format, mips, VRAM size and the saving from compression. It only reads headers.
- Convert with Microsoft's open-source **texconv** (DirectXTex): BC1 for opaque, BC7 for alpha or
  quality-critical textures (kits, crests, scoreboards), always `-m 0` for a full mip chain.
- Test in game first: a few textures (UI, some scoreboards) must stay uncompressed or sharp.

## 3. VRAM: resize by importance (Try)
Not every stadium needs 4K. Plan: keep 100% for the big clubs and the game's own stadiums,
90-50% for the rest, decided per club. Halving a texture's side cuts its VRAM by 75%.

## 4. DXVK: Direct3D 11 to Vulkan (Research for FL27)
**DXVK** (open source) translates D3D11 to Vulkan. On some old D3D11 games it lowers CPU overhead
and stutter. For FL27 it is unproven: Sider, ReShade and DLSS/upscaler injectors all hook D3D11, so
each must be tested with DXVK. Undo is deleting `d3d11.dll` and `dxgi.dll` from the game folder.

## 5. Neural Texture Compression (NTC) (Research)
NVIDIA's open RTX NTC SDK (beta, github.com/NVIDIA-RTX/RTXNTC) stores textures as small neural
networks. Two ways to use it:
- **Inference on sample** (the big VRAM saving): shaders decode texels while rendering. This needs
  the game's own shaders and Vulkan or Direct3D 12 with cooperative vectors. A closed D3D11 game
  like FL27 cannot do this without its source code, so it is not possible today.
- **Inference on load**: NTC files are decoded to normal BC textures when loaded. This saves **disk
  and download size**, not VRAM. A loader (for example a Sider module or a DXVK-side hook) could
  in theory transcode at load time. This is an open research idea, not something we have built.

Honest summary: for old games the reliable VRAM wins today are sections 2 and 3. NTC matters for
new engines and for shrinking mod downloads.

## 6. Other notes
- Laptop: make sure the game runs on the NVIDIA GPU, not the integrated one (Windows Graphics
  settings, "High performance" for the game exe and its launcher). Ours was starting on the iGPU.
- Logging modules that write to disk every frame cause stutter in cutscenes. Turn them off when
  you are not debugging.

## Reusing this for other games
The audit tool and the hard-link method know nothing about football: they work on any folder of
.dds files on Windows. Pull requests with results from other games are welcome.
