#!/usr/bin/env bash
# Build an Integral disc 1 image with 4-byte RADIO.DAT size fields.
#
#   ./build.sh [SOURCE_DIR] [WORK_DIR]
#
# SOURCE_DIR: unmodified dumpsxiso extraction (rebuild.xml + MGS/).
#             Default: build-src/integral-d1
# WORK_DIR:   scratch copy that gets modified. Default: build/integral-d1
# Run from the project root for the defaults. Output: integral-mod-d1.bin/.cue
set -euo pipefail

PATCHER_DIR="$(cd "$(dirname "$0")" && pwd)"
SCRIPTS="$(cd "$PATCHER_DIR/../.." && pwd)"
SRC="${1:-build-src/integral-d1}"
WORK="${2:-build/integral-d1}"
PYTHON="${PYTHON:-python3}"

for f in "$SRC/rebuild.xml" "$SRC/MGS/RADIO.DAT" "$SRC/MGS/STAGE.DIR" "$SRC/MGS/SLPM_862.47"; do
    [ -f "$f" ] || { echo "ERROR: $f not found" >&2; exit 1; }
done
command -v mkpsxiso >/dev/null || { echo "ERROR: mkpsxiso not in PATH" >&2; exit 1; }

mkdir -p "$WORK"
[ "$SRC" -ef "$WORK" ] && { echo "ERROR: WORK_DIR must differ from SOURCE_DIR" >&2; exit 1; }
cp -R "$SRC"/. "$WORK"/

# RADIO.DAT -> XML -> RADIO.DAT with 4-byte sizes, updating STAGE.DIR offsets
"$PYTHON" "$SCRIPTS/RadioDatTools.py" "$SRC/MGS/RADIO.DAT" "$WORK/radio-long-src" --xmloutput
"$PYTHON" "$SCRIPTS/RadioDatRecompiler.py" "$WORK/radio-long-src.xml" "$WORK/MGS/RADIO.DAT" \
    --long --integral --stage "$SRC/MGS/STAGE.DIR" --stageOut "$WORK/MGS/STAGE.DIR"

# Matching executable patch
"$PYTHON" "$PATCHER_DIR/patch_slpm86247.py" "$SRC/MGS/SLPM_862.47" "$WORK/MGS/SLPM_862.47"

(cd "$WORK" && mkpsxiso rebuild.xml -o integral-mod-d1.bin -c integral-mod-d1.cue -y)
echo "Built $WORK/integral-mod-d1.cue"
