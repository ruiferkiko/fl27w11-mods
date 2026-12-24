# Claude Rules

A reverse-engineering and diagnosis workbench for **SP Football Life 2027** mod setups (Sider + Lua modules).
It reads the game executable, `sider.dll`, the Sider configuration, every Lua module, `sider.log` and Windows
crash dumps, and keeps what it learns between sessions. Full manual (Portuguese): [`LEIA-ME.md`](LEIA-ME.md).

What it does:

- **Atlas** of an executable: functions (from `.pdata`), strings, RTTI class names, imports, call and data
  cross-references, stored in SQLite. `where`, `dis`, `callers`, `refs`, `str`, `cls`, `iat`, `find`.
- **Hook map** of the installed Lua modules: every fixed address or byte pattern a module uses is checked against
  your executable (instruction boundary, expected bytes, pattern present), and modules that touch the same game
  function are listed together.
- **Crash dumps**: x64 unwinding through `.pdata`, names from the atlas, and hints (for example a crash inside
  the embedded LuaJIT VM while Sider was dispatching a given event).
- **Log memory**: each `sider.log` is stored and compared with the previous session (new messages, Lua errors,
  modules added or removed).
- **Patch bench**: describe an in-memory change in JSON; it is checked against the executable and against the
  other modules, then emitted as a Sider Lua module. The executable file on disk is never modified.
- **Live probe** (`probe/cr_probe.lua`): a Sider module that answers read-only questions from a command file
  while the game runs (typed reads, pointer chains, watches, frame-time histogram) and keeps a small black box.
  Memory writes are compiled out by default (`ALLOW_WRITE = false`).

Requirements: Python 3.8+ and `capstone` (`pip install capstone`). No game files are included.

Scope: mod interoperability, crash debugging and your own modding of a game you own. It does not touch or
work around the executable's protection layer.
