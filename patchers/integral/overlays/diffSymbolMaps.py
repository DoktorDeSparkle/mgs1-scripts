#!/usr/bin/env python3
"""
diffSymbolMaps.py — Compare two asm.map files and produce a JSON shift table.

Parses the 'Address  Names' section of PSYQ linker map files, finds symbols
whose addresses changed between master and patched builds, and writes a JSON
file describing the shifts.

Usage:
    python3 diffSymbolMaps.py <master.map> <patched.map> -o <shifts.json>
"""

import argparse
import json
import re
import sys


CODE_RANGE_LO = 0x80010000
CODE_RANGE_HI = 0x800BFFFF


def parse_map(path):
    """Parse an asm.map file, return dict of {symbol_name: address_int}."""
    symbols = {}
    in_symbols = False
    with open(path, "r") as f:
        for line in f:
            line = line.rstrip()
            if not in_symbols:
                if re.match(r"\s*Address\s+Names", line):
                    in_symbols = True
                continue
            m = re.match(r"\s*([0-9A-Fa-f]{8})\s+(\S+)", line)
            if not m:
                continue
            addr = int(m.group(1), 16)
            name = m.group(2)
            if CODE_RANGE_LO <= addr <= CODE_RANGE_HI:
                symbols[name] = addr
    return symbols


def main():
    parser = argparse.ArgumentParser(description="Diff two asm.map files into a shift table.")
    parser.add_argument("master_map", help="Path to master (unmodified) asm.map")
    parser.add_argument("patched_map", help="Path to patched asm.map")
    parser.add_argument("-o", "--output", required=True, help="Output JSON file path")
    args = parser.parse_args()

    master = parse_map(args.master_map)
    patched = parse_map(args.patched_map)

    common = set(master.keys()) & set(patched.keys())
    master_only = set(master.keys()) - set(patched.keys())
    patched_only = set(patched.keys()) - set(master.keys())

    if master_only:
        print(f"Warning: {len(master_only)} symbols only in master", file=sys.stderr)
    if patched_only:
        print(f"Warning: {len(patched_only)} symbols only in patched", file=sys.stderr)

    shifts = []
    unchanged = 0
    for name in sorted(common):
        old = master[name]
        new = patched[name]
        if old != new:
            shifts.append({
                "name": name,
                "old_addr": f"0x{old:08X}",
                "new_addr": f"0x{new:08X}",
                "delta": f"0x{new - old:X}" if new >= old else f"-0x{old - new:X}",
            })
        else:
            unchanged += 1

    # Summarize deltas
    deltas = {}
    for s in shifts:
        d = s["delta"]
        deltas[d] = deltas.get(d, 0) + 1

    output = {
        "metadata": {
            "master_map": args.master_map,
            "patched_map": args.patched_map,
            "total_symbols": len(common),
            "shifted_symbols": len(shifts),
            "unchanged_symbols": unchanged,
            "delta_distribution": deltas,
        },
        "shifts": shifts,
    }

    with open(args.output, "w") as f:
        json.dump(output, f, indent=2)

    print(f"Total symbols in common: {len(common)}", file=sys.stderr)
    print(f"Shifted: {len(shifts)}, Unchanged: {unchanged}", file=sys.stderr)
    print(f"Delta distribution: {deltas}", file=sys.stderr)
    print(f"Written to {args.output}", file=sys.stderr)


if __name__ == "__main__":
    main()
