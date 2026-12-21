#!/usr/bin/env bash
# Retarget STAGE.DIR overlay calls for a RECOMPILED Integral executable
# (mgs_reversing, expand-radio branch). Not needed with ../patch_slpm86247.py,
# which patches in place and moves no functions.
#
#   STAGE_TOOLKIT=/path/to/mgs1-stage-editor ./patch-overlays.sh STAGE.DIR OUT.DIR [WORK_DIR]
#
# Regenerate shifts.json after any source change:
#   python3 diffSymbolMaps.py master/obj/asm.map patched/obj/asm.map -o shifts.json
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
[ $# -ge 2 ] || { echo "Usage: $0 STAGE.DIR OUT.DIR [WORK_DIR]" >&2; exit 1; }
: "${STAGE_TOOLKIT:?set STAGE_TOOLKIT to a checkout of mgs1-stage-editor}"
SHIFTS="${SHIFTS:-$HERE/shifts.json}"
WORK="${3:-$(mktemp -d)}"

python3 "$STAGE_TOOLKIT/mgs_stage_extract.py" "$1" "$WORK"
python3 "$HERE/patchOverlays.py" "$SHIFTS" "$WORK" --in-place --raw
python3 "$HERE/findOverlayRefs.py" "$SHIFTS" "$WORK" --raw
python3 "$STAGE_TOOLKIT/mgs_stage_recompile.py" "$WORK" "$2" --raw
