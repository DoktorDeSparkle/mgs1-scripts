#!/usr/bin/env python3
"""
patchOverlays.py — Patch stage overlays (.bin, formerly .sb), replacing old JAL instructions with
new ones based on a shift table.

Reads shifts.json (from diffSymbolMaps.py), scans the stage overlay binaries, and
rewrites JAL instructions that target shifted main-exe functions.

Usage:
    python3 patchOverlays.py <shifts.json> <stage_dir> -o <output_dir> [--dry-run] [--in-place]
"""

import argparse
import json
import os
import shutil
import struct
import sys


# A stage overlay is the TOC entry in the .sound region ('s') with extension
# letter 'b' (.bin).
OVERLAY_REGION = 0x73  # 's'
OVERLAY_LETTER = 0x62  # 'b'


def addr_to_jal(addr):
    """Encode a MIPS address into a JAL instruction word."""
    return 0x0C000000 | ((addr >> 2) & 0x03FFFFFF)



def find_sb_region_in_manifest(stage_dir):
    """Read _manifest.json and return (offset, size) of the overlay entry, or None."""
    manifest_path = os.path.join(stage_dir, "_manifest.json")
    if not os.path.exists(manifest_path):
        return None
    with open(manifest_path) as f:
        manifest = json.load(f)
    for entry in manifest.get("files", []):
        if entry.get("family") == OVERLAY_REGION and entry.get("type") == OVERLAY_LETTER:
            return (entry["offset"], entry["size"])
    return None


def find_target_files(stage_dir, raw_mode=False):
    """Walk stage_dir and return sorted list of target file paths.

    In raw mode, targets _raw_stage.bin files.  Otherwise targets each stage's
    overlay, found through _manifest.json as the entry with region 's' and
    extension letter 'b' -- older undub-claude-stage extractions named it
    NNNN.sb, newer ones name it d03a.bin, and matching "*.bin" by name would
    also pick up _raw_stage.bin.  Directories without a manifest fall back to
    the old .sb suffix, and any .bin files there are reported as skipped.
    """
    results = []
    for root, dirs, files in os.walk(stage_dir):
        dirs.sort()
        if raw_mode:
            if "_raw_stage.bin" in files:
                results.append(os.path.join(root, "_raw_stage.bin"))
            continue
        if "_manifest.json" in files:
            with open(os.path.join(root, "_manifest.json")) as f:
                manifest = json.load(f)
            for entry in manifest.get("files", []):
                if (entry.get("family") == OVERLAY_REGION
                        and entry.get("type") == OVERLAY_LETTER
                        and entry.get("filename")):
                    path = os.path.join(root, entry["filename"])
                    if not os.path.isfile(path):
                        print(f"Error: {path} is the overlay in _manifest.json "
                              f"but is missing", file=sys.stderr)
                        sys.exit(1)
                    results.append(path)
            continue
        for fname in sorted(files):
            if fname.endswith(".sb"):
                results.append(os.path.join(root, fname))
            elif fname.endswith(".bin") and fname != "_raw_stage.bin":
                print(f"  Warning: {os.path.join(root, fname)} skipped: no "
                      f"_manifest.json to confirm it is an overlay", file=sys.stderr)
    return sorted(results)


def patch_overlay(data, jal_lookup, start=0, end=None):
    """Patch a bytearray in the range [start, end), replacing old JAL words.
    Returns list of (offset, old_word, new_word, function_name) tuples."""
    if end is None:
        end = len(data)
    patches = []
    for offset in range(start, min(end, len(data)) - 3, 4):
        word = struct.unpack_from("<I", data, offset)[0]
        if word in jal_lookup:
            name, new_jal = jal_lookup[word]
            struct.pack_into("<I", data, offset, new_jal)
            patches.append((offset, word, new_jal, name))
    return patches


def main():
    parser = argparse.ArgumentParser(description="Patch stage overlays with updated JAL targets.")
    parser.add_argument("shifts_json", help="Path to shifts.json from diffSymbolMaps.py")
    parser.add_argument("stage_dir", help="Directory containing extracted stage_*/ subdirs")
    parser.add_argument("-o", "--output", help="Output directory for patched files (mirrors stage_dir structure)")
    parser.add_argument("--dry-run", action="store_true", help="Report changes without writing files")
    parser.add_argument("--in-place", action="store_true", help="Modify files in place (creates .bak backups)")
    parser.add_argument("--raw", action="store_true",
                        help="Patch _raw_stage.bin blobs (only within the overlay region, using manifest)")
    args = parser.parse_args()

    if not args.dry_run and not args.output and not args.in_place:
        print("Error: Must specify --output, --in-place, or --dry-run", file=sys.stderr)
        sys.exit(1)

    if args.output and args.in_place:
        print("Error: Cannot use both --output and --in-place", file=sys.stderr)
        sys.exit(1)

    with open(args.shifts_json) as f:
        shifts_data = json.load(f)

    if not shifts_data["shifts"]:
        print("Error: No shifts found in shifts.json", file=sys.stderr)
        sys.exit(1)

    # Build JAL lookup: {old_jal_word: (symbol_name, new_jal_word)}
    jal_lookup = {}
    for s in shifts_data["shifts"]:
        old_addr = int(s["old_addr"], 16)
        new_addr = int(s["new_addr"], 16)
        old_jal = addr_to_jal(old_addr)
        new_jal = addr_to_jal(new_addr)
        jal_lookup[old_jal] = (s["name"], new_jal)

    file_type = "_raw_stage.bin" if args.raw else "overlay"
    target_files = find_target_files(args.stage_dir, raw_mode=args.raw)
    if not target_files:
        print(f"Error: No {file_type} files found in {args.stage_dir}", file=sys.stderr)
        sys.exit(1)

    print(f"Processing {len(target_files)} {file_type} files with {len(jal_lookup)} shift entries...", file=sys.stderr)

    total_patches = 0
    files_patched = 0
    files_unchanged = 0
    files_no_sb = 0

    for fpath in target_files:
        with open(fpath, "rb") as f:
            data = bytearray(f.read())

        rel_path = os.path.relpath(fpath, args.stage_dir)

        # In raw mode, restrict patching to the overlay region only
        sb_start = 0
        sb_end = len(data)
        if args.raw:
            stage_dir_path = os.path.dirname(fpath)
            region = find_sb_region_in_manifest(stage_dir_path)
            if region is None:
                files_no_sb += 1
                print(f"  {rel_path}: no overlay entry in manifest, skipping", file=sys.stderr)
                if not args.dry_run and args.output:
                    out_path = os.path.join(args.output, rel_path)
                    os.makedirs(os.path.dirname(out_path), exist_ok=True)
                    shutil.copy2(fpath, out_path)
                continue
            sb_start, sb_size = region
            sb_end = sb_start + sb_size
            print(f"  {rel_path}: overlay region 0x{sb_start:X}-0x{sb_end:X} ({sb_size} bytes)", file=sys.stderr)

        patches = patch_overlay(data, jal_lookup, sb_start, sb_end)

        if patches:
            files_patched += 1
            total_patches += len(patches)
            if not args.raw:
                print(f"  {rel_path}: {len(patches)} patches", file=sys.stderr)
            else:
                print(f"    {len(patches)} patches", file=sys.stderr)
            for offset, old_w, new_w, name in patches:
                print(f"    0x{offset:04X}: {name}  0x{old_w:08X} -> 0x{new_w:08X}", file=sys.stderr)

            if not args.dry_run:
                if args.in_place:
                    backup_path = fpath + ".bak"
                    if not os.path.exists(backup_path):
                        shutil.copy2(fpath, backup_path)
                    with open(fpath, "wb") as f:
                        f.write(data)
                elif args.output:
                    out_path = os.path.join(args.output, rel_path)
                    os.makedirs(os.path.dirname(out_path), exist_ok=True)
                    with open(out_path, "wb") as f:
                        f.write(data)
        else:
            files_unchanged += 1
            if not args.dry_run and args.output:
                out_path = os.path.join(args.output, rel_path)
                os.makedirs(os.path.dirname(out_path), exist_ok=True)
                shutil.copy2(fpath, out_path)

    print(f"\n--- Summary ---", file=sys.stderr)
    print(f"Files processed: {len(target_files)}", file=sys.stderr)
    print(f"Files patched: {files_patched}", file=sys.stderr)
    print(f"Files unchanged: {files_unchanged}", file=sys.stderr)
    if files_no_sb:
        print(f"Files with no overlay region: {files_no_sb}", file=sys.stderr)
    print(f"Total JAL patches: {total_patches}", file=sys.stderr)
    if args.dry_run:
        print("(dry run — no files written)", file=sys.stderr)
    elif args.in_place:
        print(f"Files modified in place (backups at *.bak)", file=sys.stderr)
    elif args.output:
        print(f"Output written to {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()
