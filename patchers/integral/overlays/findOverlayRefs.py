#!/usr/bin/env python3
"""
findOverlayRefs.py — Scan stage overlays (.bin, formerly .sb) for JAL instructions that reference
shifted main-exe functions.

Reads a shifts.json (from diffSymbolMaps.py), scans the stage overlay binaries for
MIPS JAL instructions targeting old addresses, and reports what would need
patching.

Usage:
    python3 findOverlayRefs.py <shifts.json> <stage_dir> [--json] [--json-out FILE]
"""

import argparse
import json
import os
import struct
import sys


# A stage overlay is the TOC entry in the .sound region ('s') with extension
# letter 'b' (.bin).
OVERLAY_REGION = 0x73  # 's'
OVERLAY_LETTER = 0x62  # 'b'


def addr_to_jal(addr):
    """Encode a MIPS address into a JAL instruction word (little-endian u32)."""
    return 0x0C000000 | ((addr >> 2) & 0x03FFFFFF)


def jal_to_addr(word):
    """Decode a JAL instruction word back to a target address."""
    return (word & 0x03FFFFFF) << 2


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


def scan_overlay(sb_path, jal_lookup):
    """Scan an overlay file for JAL words in jal_lookup. Returns list of matches."""
    matches = []
    with open(sb_path, "rb") as f:
        data = f.read()
    for offset in range(0, len(data) - 3, 4):
        word = struct.unpack_from("<I", data, offset)[0]
        if word in jal_lookup:
            name, new_jal = jal_lookup[word]
            matches.append({
                "offset": offset,
                "old_jal": f"0x{word:08X}",
                "new_jal": f"0x{new_jal:08X}",
                "function": name,
                "old_addr": f"0x{jal_to_addr(word):08X}",
                "new_addr": f"0x{jal_to_addr(new_jal):08X}",
            })
    return matches


def main():
    parser = argparse.ArgumentParser(description="Find overlay JAL references to shifted functions.")
    parser.add_argument("shifts_json", help="Path to shifts.json from diffSymbolMaps.py")
    parser.add_argument("stage_dir", help="Directory containing extracted stage_*/ subdirs")
    parser.add_argument("--json", action="store_true", help="Output results as JSON")
    parser.add_argument("--json-out", help="Write JSON results to file")
    parser.add_argument("--raw", action="store_true", help="Scan _raw_stage.bin blobs instead of overlay files")
    args = parser.parse_args()

    with open(args.shifts_json) as f:
        shifts_data = json.load(f)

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

    print(f"Scanning {len(target_files)} {file_type} files...", file=sys.stderr)

    all_results = {}
    total_refs = 0
    files_with_refs = 0
    func_counts = {}

    for fpath in target_files:
        matches = scan_overlay(fpath, jal_lookup)
        rel_path = os.path.relpath(fpath, args.stage_dir)
        if matches:
            all_results[rel_path] = matches
            files_with_refs += 1
            total_refs += len(matches)
            for m in matches:
                fn = m["function"]
                func_counts[fn] = func_counts.get(fn, 0) + 1

    # Text output
    if not args.json and not args.json_out:
        for rel_path, matches in sorted(all_results.items()):
            print(f"\n{rel_path}: {len(matches)} refs")
            for m in matches:
                print(f"  offset 0x{m['offset']:04X}: {m['function']}  "
                      f"{m['old_addr']} -> {m['new_addr']}")

    print(f"\n--- Summary ---", file=sys.stderr)
    print(f"Files scanned: {len(target_files)}", file=sys.stderr)
    print(f"Files with refs: {files_with_refs}", file=sys.stderr)
    print(f"Total JAL refs: {total_refs}", file=sys.stderr)
    print(f"Unique functions referenced: {len(func_counts)}", file=sys.stderr)
    for fn, count in sorted(func_counts.items(), key=lambda x: -x[1]):
        print(f"  {fn}: {count}", file=sys.stderr)

    # JSON output
    if args.json or args.json_out:
        json_output = {
            "metadata": {
                "stage_dir": args.stage_dir,
                "shifts_json": args.shifts_json,
                "files_scanned": len(target_files),
                "files_with_refs": files_with_refs,
                "total_jal_refs": total_refs,
                "unique_functions": len(func_counts),
                "function_counts": func_counts,
            },
            "overlays": {
                path: matches for path, matches in sorted(all_results.items())
            },
        }
        if args.json_out:
            with open(args.json_out, "w") as f:
                json.dump(json_output, f, indent=2)
            print(f"JSON written to {args.json_out}", file=sys.stderr)
        else:
            print(json.dumps(json_output, indent=2))


if __name__ == "__main__":
    main()
