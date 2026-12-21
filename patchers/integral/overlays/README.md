# Overlay Address Patcher Toolkit

Only needed for a recompiled executable. `patch-overlays.sh STAGE.DIR OUT.DIR` runs extract, patch and repack; set `STAGE_TOOLKIT` to a checkout of [mgs1-stage-editor](https://github.com/DoktorDeSparkle/mgs1-stage-editor).

When the mgs_reversing project is recompiled with source changes, function addresses shift in the main exe. The 35 undecompiled stage overlays (the `.bin` in each stage's `.sound` region of STAGE.DIR; older extractions named them `.sb`) contain hardcoded MIPS `JAL` instructions targeting original addresses — they crash with a recompiled exe.

This toolkit fixes that with three scripts that diff symbol maps, find affected instructions, and patch overlay binaries.

## Quick Start

```bash
# 1. Generate shift table from master vs patched builds
python3 diffSymbolMaps.py path/to/master/asm.map path/to/patched/asm.map -o shifts.json

# 2. Preview what would change (dry-run)
python3 patchOverlays.py shifts.json path/to/extracted/stage_dirs/ --dry-run

# 3. Patch overlays in-place (creates .bak backups)
python3 patchOverlays.py shifts.json path/to/extracted/stage_dirs/ --in-place

# 4. Verify no old references remain
python3 findOverlayRefs.py shifts.json path/to/extracted/stage_dirs/
```

## Scripts

### `diffSymbolMaps.py`

Parses two PSYQ `asm.map` files and outputs a JSON shift table of symbols whose addresses changed.

```
python3 diffSymbolMaps.py <master.map> <patched.map> -o <shifts.json>
```

- Filters to code-range addresses (0x80010000–0x800BFFFF)
- Emits only shifted symbols
- Prints summary and delta distribution to stderr

### `findOverlayRefs.py`

Scans stage overlay binaries for JAL instructions that reference old (pre-shift) addresses. Read-only analysis tool.

```
python3 findOverlayRefs.py <shifts.json> <stage_dir> [--json] [--json-out FILE]
```

- Reports per-overlay: file path, offset, old/new function, counts
- `--json` outputs structured JSON to stdout
- `--json-out FILE` writes JSON to a file

### `patchOverlays.py`

Rewrites JAL instructions in stage overlays to target new addresses.

Overlays are located through each stage's `_manifest.json` (region `s`, extension letter `b`), so both `NNNN.sb` and named `d03a.bin` extractions work and `_raw_stage.bin` is never mistaken for one.

```
python3 patchOverlays.py <shifts.json> <stage_dir> -o <output_dir>
python3 patchOverlays.py <shifts.json> <stage_dir> --in-place
python3 patchOverlays.py <shifts.json> <stage_dir> --dry-run
```

- `-o <dir>`: write patched files to output directory (mirrors stage_dir structure, copies unchanged files too)
- `--in-place`: modify files directly, saving originals as `*.bak` (mgs_stage_recompile.py ignores these)
- `--dry-run`: report what would change without writing

## How It Works

MIPS `JAL` (Jump And Link) instructions encode the target address directly:

```
JAL encoding: 0x0C000000 | ((address >> 2) & 0x03FFFFFF)
```

The toolkit builds a lookup table mapping every old JAL word to its new JAL word, then does a single linear scan of each overlay binary. Only exact 4-byte-aligned matches are replaced.

LUI+ADDIU indirect references were checked and confirmed absent — JAL-only patching is sufficient.

## Verified Results (2026-03-13)

Using `mgs_reversing_master/obj/asm.map` vs `mgs_reversing/obj/asm.map`:

| Metric | Value |
|--------|-------|
| Symbols compared | 3,091 |
| Shifted symbols | 3,086 |
| Shift deltas | +0x248 (907), +0x294 (1), +0x398 (5), +0x3B0 (2,173) |
| Overlay files scanned | 92 |
| Overlays with refs | 80 |
| Total JAL patches | 2,843 |
| Unique functions referenced | 10 |
| Old refs after patching | 0 |

The 10 main-exe functions called from overlays:
AverageZ4, DG_DequeuePrim, DG_RotVector, DG_SetLightMatrix, DpqColor3,
GCL_ChangeSenerioCode, GV_NearExp8PV, PCclose, PCopen, SetCameraLookAtBody.
