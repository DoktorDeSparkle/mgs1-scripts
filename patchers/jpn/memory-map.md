# Japanese Binary Memory Map — SLPM_861.11

## PSX EXE Header

| Field | Value | Notes |
|-------|-------|-------|
| Magic | `PS-X EXE` | |
| Initial PC | `0x80099C1C` | Entry point (CRT0 — zeroes BSS, then jumps to main) |
| Text start | `0x80010000` | Load address in RAM |
| Text size | `0x0009C800` (641,024 bytes) | Loaded from file offset `0x800` — UNCHANGED by patch |
| Text end | `0x800AC800` | |
| SP base | `0x801FFFF0` | Top of stack |
| File size | `0x9D000` (643,072 bytes) | `0x800` header + `0x9C800` text — UNCHANGED by patch |

File-to-memory conversion: `memory_addr = 0x80010000 + (file_offset - 0x800)`

---

## Runtime Memory Layout

```
0x80000000 ┬─────────────────────── PSX RAM base
           │  (kernel / scratch area)
           │
0x80010000 ┬─────────────────────── TEXT SEGMENT START
           │                        Main executable — always resident in RAM.
           │                        Loaded from file by BIOS. Never cleared at runtime.
           │
           │  ... code, rodata, initialized data ...
           │
0x80080190 ┼─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─  TRAMPOLINE REGION (148 bytes)
           │                        Written over dead (unreferenced) code.
           │                        Trampoline B  0x80080190  (48 bytes)
           │                        Trampoline C  0x800801C0  (52 bytes)
           │                        Trampoline F  0x800801F4  (48 bytes)
           │                        Dead code region extends to 0x80080898
           │                        (1820 bytes total, 1672 bytes spare).
           │
           │  ... more code ...
           │
0x800AC208 ┼─────────────────────── BSS START (CRT0 clear begins here)
           │                        Zero-initialized globals.
           │                        CRT0 at entry point zeroes up to 0x800C3BC8.
           │                        A second bzero at 0x8009D170 clears
           │                        0x800C39E0–0x800C3BC0 (480 bytes).
           │                        NEITHER routine is patched — trampolines
           │                        are in the text segment, not BSS.
           │
0x800C3BC8 ┼─────────────────────── OVERLAY LOAD POINT (mts_get_bss_tail)
           │                        UNCHANGED by the patch.
           │                        StageCharacterEntries points here.
           │                        Stage overlays (s01a.bin, etc.) are loaded
           │                        from STAGE.DIR into this address and above.
           │                        Only one overlay is resident at a time.
           │                        Overlays use hardcoded absolute addresses —
           │                        DO NOT change the load point.
           │
           │  ... overlay code & data ...
           │  ... heap / dynamic allocations ...
           │
0x801FFFF0 ┴─────────────────────── STACK TOP (grows downward)
0x80200000 ┴─────────────────────── PSX RAM ceiling (2 MB)
```

---

## Trampoline Placement — Dead Code in Text Segment

Trampolines are placed at `0x80080190`, overwriting an unreferenced function
in the text segment. This approach is robust because:

1. **Text segment is loaded from file** by the BIOS — no clearing routine touches it
2. **No BSS clearing patches needed** — CRT0 and bzero are left unmodified
3. **No file extension needed** — file size is unchanged (643,072 bytes)
4. **Dead code verified** against all 184 stage overlays across both discs

### Dead Code Verification

The region `0x80080190`–`0x80080898` (1820 bytes) was verified to have:
- No `jal` or `j` instruction targeting it from the main binary
- No `jal` or `j` from any of 184 `.sb` overlay files (disc 1 + disc 2)
- No literal pointer values matching any address in the range
- No `lui` + `addiu`/`ori` pair constructing an address in the range

The original code was a proper MIPS function (standard prologue/epilogue) that
was compiled into the binary but never wired up — no call path reaches it.

---

## Key Addresses — Overlay System

| Symbol | Address | Source |
|--------|---------|--------|
| `mts_get_bss_tail` (function) | `0x8008D298` | Returns `0x800C3BC8` — UNCHANGED by patch |
| `StageCharacterEntries` (pointer) | BSS variable | Set to `mts_get_bss_tail()` at init via `chara.c` |
| Overlay load destination | `0x800C3BC8` | Where stage `.bin` overlays get `memcpy`'d to |

Overlays are position-dependent: they contain hardcoded absolute addresses compiled
against the load point `0x800C3BC8`. Changing `mts_get_bss_tail` would break all
overlay code. The patch does NOT modify this function.

---

## Previous Failed Approaches

### 1. Zero-filled regions in text segment (0x800AA138)

Large zero-filled regions were identified as potential trampoline space.
**These are actually zero-initialized global variables** (SPU driver data, MTS
task structures, event buffers) that get written to at runtime.

Placing code there corrupted SPU driver state (causing audio glitches) and the
trampolines themselves were overwritten by runtime writes.

### 2. Tail BSS with extended file (0x800C3B28)

Extended the PSX EXE file and placed trampolines in BSS, with CRT0 patched to
stop clearing before the trampoline region. Failed because:

- A **second BSS-clearing routine** (`bzero` called from `0x8009D170`) also
  wipes the region (`0x800C39E0`–`0x800C3BC0`, 480 bytes)
- A **third initialization routine** (MTS task init at `0x8009D1C4`) writes to
  specific BSS variables overlapping the trampoline start
- BSS is legitimately used by the program — patching each clearing routine is
  a game of whack-a-mole

### 3. Solution: Dead code in text segment (0x80080190)

Overwrite provably dead code in the text segment. The text segment is loaded
from file by the BIOS and never cleared or overwritten at runtime. No
infrastructure patches needed.

---

## Comparison with Integral Binary (SLPM_862.47)

| | Integral | Japanese |
|---|----------|----------|
| Text start | `0x80010000` | `0x80010000` |
| Text size | `0x9C000` (638,976) | `0x9C800` (641,024) |
| Text end | `0x800AC000` | `0x800AC800` |
| File size | 641,024 | 643,072 |
| BSS end / overlay load | `0x800C3208` | `0x800C3BC8` |
| `menu_gcl_exec_block` | `0x800478B4` | `0x800486C8` |
| `radio_moveToNext` | `0x80047880` | `0x8004868C` |
| `menu_gcl_read_word` | `0x80047098` | `0x80047E1C` |
| Address offset (JPN − Integral) | — | `+0xE14` (approx, varies per function) |
