#!/usr/bin/env python3
"""
Binary patch for MGS1 Integral executable (SLPM_862.47)
Expands radio codec block size fields from 2 bytes to 4 bytes.

Strategy:
  Trampolines are placed over dead code at 0x800918B4 (600 bytes available).
  This is an unreferenced function in the text segment — never called from
  the main binary or any stage overlay across both Integral discs.
  Since the text segment is loaded from file and never cleared/overwritten
  at runtime, the trampolines persist without needing CRT0/bzero patches
  or file extension.

  No changes to file size, header, CRT0, or BSS clearing routines.

Usage:
    python3 patch_slpm86247.py <input_binary> [output_binary] [--ips output.ips]

If output_binary is omitted, writes to <input>_patched.
"""

import struct
import hashlib
import sys
import os

# =============================================================================
# Constants
# =============================================================================

EXPECTED_SIZE = 641024  # 0x9C800
# Executables this patch is known to apply to (see patchers/README.md).
SUPPORTED_SHA256 = {
    "4b8252b65953a02021486406cfcdca1c7670d1d1a8f3cf6e750ef6e360dc3a2f":
        "Integral SLPM_862.47 / SLPM_862.48 (identical files, discs 1 and 2)",
}
TEXT_START = 0x80010000
FILE_HEADER_SIZE = 0x800

def mem_to_file(addr):
    """Convert PSX memory address to file offset."""
    return addr - TEXT_START + FILE_HEADER_SIZE

def file_to_mem(offset):
    """Convert file offset to PSX memory address."""
    return TEXT_START + (offset - FILE_HEADER_SIZE)

def encode_j(target):
    """Encode MIPS j instruction."""
    return struct.pack('<I', 0x08000000 | ((target & 0x0FFFFFFF) >> 2))

def encode_jal(target):
    """Encode MIPS jal instruction."""
    return struct.pack('<I', 0x0C000000 | ((target & 0x0FFFFFFF) >> 2))

NOP = struct.pack('<I', 0x00000000)

# =============================================================================
# Trampoline assembly — placed over dead code in text segment
# =============================================================================

# Dead code region: 0x800918B4–0x80091B0C (600 bytes, unreferenced function)
# Verified: no JAL/J/pointer/LUI+ADDIU references from main binary or any
# stage overlay across both Integral discs (d1 + d2).
# We only need 148 bytes (B=48, C=52, F=48).
TRAMPOLINE_BASE = 0x800918B4

# --- Trampoline B: 4-byte block header size read ---
# Called via j from menu_gcl_exec_block (Patch B site at 0x800478E0)
# Input: $s3 = pScript
#
# Original code at 0x800478E0:
#   lbu  $v0, 1($s3)      ; byte 1
#   lbu  $v1, 2($s3)      ; byte 2
#   lbu  $a0, 3($s3)      ; first payload byte (loop guard)
#   sll  $v0, $v0, 8
#   beq  $a0, $zero, exit ; if payload empty, skip loop
#   or   $s4, $v0, $v1    ; s4 = 16-bit size (delay slot)
#
# Trampoline reads pScript[1..4] as 32-bit big-endian.
# Sets up $v0 (upper 24 bits << 8) and $v1 (LSB) so the existing
# delay slot "or $s4, $v0, $v1" at 0x800478F4 produces full 32-bit size.
# Also loads pScript[5] into $a0 for the loop guard check.
# Returns to 0x800478F0 (the beq instruction).

TRAMP_B_ADDR = TRAMPOLINE_BASE  # 0x800918B4
TRAMP_B = struct.pack('<12I',
    0x92620001,  # lbu  $v0, 1($s3)      ; byte 1 (MSB)
    0x92630002,  # lbu  $v1, 2($s3)      ; byte 2
    0x00021200,  # sll  $v0, $v0, 8
    0x00621025,  # or   $v0, $v1, $v0    ; v0 = (b1<<8)|b2
    0x92630003,  # lbu  $v1, 3($s3)      ; byte 3
    0x00021200,  # sll  $v0, $v0, 8
    0x00621025,  # or   $v0, $v1, $v0    ; v0 = (b1<<16)|(b2<<8)|b3
    0x92630004,  # lbu  $v1, 4($s3)      ; byte 4 (LSB)
    0x00021200,  # sll  $v0, $v0, 8      ; v0 = (b1<<24)|(b2<<16)|(b3<<8)
    0x92640005,  # lbu  $a0, 5($s3)      ; first payload byte (loop guard)
    struct.unpack('<I', encode_j(0x800478F0))[0],  # j 0x800478F0 (→ beq)
    0x00000000,  # nop
)

# --- Trampoline C: menu_gcl_read_dword (drop-in for menu_gcl_read_word) ---
# Called via jal from Patch C and Patch E sites
# Input: $a0 = &output, $a1 = pointer to 4-byte big-endian data
# Output: $v0 = $a1 + 4, *$a0 = 32-bit value

TRAMP_C_ADDR = TRAMP_B_ADDR + len(TRAMP_B)  # 0x800918E4
TRAMP_C = struct.pack('<13I',
    0x90A20000,  # lbu  $v0, 0($a1)      ; byte 0 (MSB)
    0x90A30001,  # lbu  $v1, 1($a1)      ; byte 1
    0x00021200,  # sll  $v0, $v0, 8
    0x00621025,  # or   $v0, $v1, $v0    ; v0 = (b0<<8)|b1
    0x90A30002,  # lbu  $v1, 2($a1)      ; byte 2
    0x00021200,  # sll  $v0, $v0, 8
    0x00621025,  # or   $v0, $v1, $v0    ; v0 = (b0<<16)|(b1<<8)|b2
    0x90A30003,  # lbu  $v1, 3($a1)      ; byte 3 (LSB)
    0x00021200,  # sll  $v0, $v0, 8
    0x00621825,  # or   $v1, $v1, $v0    ; v1 = full 32-bit value
    0x24A20004,  # addiu $v0, $a1, 4     ; return ptr past 4-byte field
    0x03E00008,  # jr   $ra
    0xAC830000,  # sw   $v1, 0($a0)      ; *a0 = result (delay slot)
)

# --- Trampoline F: 4-byte font address offset read ---
# Replaces the 2-byte read at 0x80047BE4 in menu_radio_codec_task_proc
#
# Original code:
#   0x80047BE4: lbu  $v0, 1($s0)      ; byte 1
#   0x80047BE8: lbu  $a1, 2($s0)      ; byte 2
#   0x80047BEC: sll  $v0, $v0, 8
#   0x80047BF0: or   $a1, $a1, $v0    ; a1 = 16-bit size
#   0x80047BF4: addu $a1, $a1, $a0    ; a1 += 1 (a0 was set to 1)
#
# Trampoline reads s0[1..4] as 32-bit into $a1, returns to 0x80047BF4.

TRAMP_F_ADDR = TRAMP_C_ADDR + len(TRAMP_C)  # 0x80091918
TRAMP_F = struct.pack('<12I',
    0x92020001,  # lbu  $v0, 1($s0)      ; byte 1 (MSB)
    0x92050002,  # lbu  $a1, 2($s0)      ; byte 2
    0x00021200,  # sll  $v0, $v0, 8
    0x00A21025,  # or   $v0, $a1, $v0    ; v0 = (b1<<8)|b2
    0x92050003,  # lbu  $a1, 3($s0)      ; byte 3
    0x00021200,  # sll  $v0, $v0, 8
    0x00A21025,  # or   $v0, $a1, $v0    ; v0 = (b1<<16)|(b2<<8)|b3
    0x92050004,  # lbu  $a1, 4($s0)      ; byte 4 (LSB)
    0x00021200,  # sll  $v0, $v0, 8
    0x00A22825,  # or   $a1, $a1, $v0    ; a1 = full 32-bit size
    struct.unpack('<I', encode_j(0x80047BF4))[0],  # j 0x80047BF4 (→ addu)
    0x00000000,  # nop
)

TRAMP_END = TRAMP_F_ADDR + len(TRAMP_F)

# Verify we fit within the dead code region
DEAD_CODE_END = 0x80091B0C
assert TRAMP_END <= DEAD_CODE_END, \
    f"Trampolines (end 0x{TRAMP_END:08X}) exceed dead code region (end 0x{DEAD_CODE_END:08X})"

# =============================================================================
# Patch definitions — all in-place, no file extension needed
# =============================================================================

PATCHES = [
    # --- Code patches A–F ---
    {
        "name": "Patch A — ptr offset pScript+3 → pScript+5",
        "file_offset": mem_to_file(0x800478CC),
        "original": struct.pack('<I', 0x26710003),  # addiu $s1, $s3, 3
        "replacement": struct.pack('<I', 0x26710005),  # addiu $s1, $s3, 5
    },
    {
        "name": "Patch B — j trampoline_B (replace 2-byte block size read)",
        "file_offset": mem_to_file(0x800478E0),
        "original": struct.pack('<2I', 0x92620001, 0x92630002),  # lbu v0,1(s3); lbu v1,2(s3)
        "replacement": encode_j(TRAMP_B_ADDR) + NOP,
    },
    {
        "name": "Patch C — jal read_dword (0xFF cmd size)",
        "file_offset": mem_to_file(0x80047918),
        "original": struct.pack('<I', 0x0C011C26),  # jal 0x80047098 (menu_gcl_read_word)
        "replacement": encode_jal(TRAMP_C_ADDR),
    },
    {
        "name": "Patch D — advance size-2 → size-4",
        "file_offset": mem_to_file(0x80047A4C),
        "original": struct.pack('<I', 0x2442FFFE),  # addiu $v0, $v0, -2
        "replacement": struct.pack('<I', 0x2442FFFC),  # addiu $v0, $v0, -4
    },
    {
        "name": "Patch E — jal read_dword (radio_moveToNext)",
        "file_offset": mem_to_file(0x80047894),
        "original": struct.pack('<I', 0x0C011C26),  # jal 0x80047098 (menu_gcl_read_word)
        "replacement": encode_jal(TRAMP_C_ADDR),
    },
    {
        "name": "Patch F — j trampoline_F (font address offset)",
        "file_offset": mem_to_file(0x80047BE4),
        "original": struct.pack('<2I', 0x92020001, 0x92050002),  # lbu v0,1(s0); lbu a1,2(s0)
        "replacement": encode_j(TRAMP_F_ADDR) + NOP,
    },

    # --- Trampolines written over dead code ---
    {
        "name": "Trampoline B — 4-byte block size read",
        "file_offset": mem_to_file(TRAMP_B_ADDR),
        "original": None,  # dead code — don't verify original contents
        "replacement": TRAMP_B,
    },
    {
        "name": "Trampoline C — menu_gcl_read_dword",
        "file_offset": mem_to_file(TRAMP_C_ADDR),
        "original": None,
        "replacement": TRAMP_C,
    },
    {
        "name": "Trampoline F — 4-byte font offset read",
        "file_offset": mem_to_file(TRAMP_F_ADDR),
        "original": None,
        "replacement": TRAMP_F,
    },
]

# =============================================================================
# IPS patch generation
# =============================================================================

def generate_ips(original, patched):
    """Generate IPS format patch."""
    ips = bytearray(b'PATCH')

    max_len = max(len(original), len(patched))
    orig = original + b'\x00' * (max_len - len(original))
    patch = patched + b'\x00' * (max_len - len(patched))

    i = 0
    while i < max_len:
        if orig[i] != patch[i]:
            start = i
            while i < max_len and orig[i] != patch[i] and (i - start) < 0xFFFF:
                i += 1
            length = i - start
            if start > 0xFFFFFF:
                print(f"  WARNING: IPS offset 0x{start:X} exceeds 3-byte limit, skipping")
                continue
            ips += struct.pack('>I', start)[1:]  # 3-byte offset
            ips += struct.pack('>H', length)
            ips += patch[start:start + length]
        else:
            i += 1

    ips += b'EOF'
    return bytes(ips)

# =============================================================================
# Main
# =============================================================================

def main():
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <SLPM_862.47> [output] [--ips file.ips]")
        sys.exit(1)

    input_path = sys.argv[1]
    output_path = None
    ips_path = None

    i = 2
    while i < len(sys.argv):
        if sys.argv[i] == '--ips' and i + 1 < len(sys.argv):
            ips_path = sys.argv[i + 1]
            i += 2
        else:
            output_path = sys.argv[i]
            i += 1

    if output_path is None:
        base, ext = os.path.splitext(input_path)
        output_path = base + "_patched" + ext

    # Read input
    with open(input_path, 'rb') as f:
        data = bytearray(f.read())

    if len(data) != EXPECTED_SIZE:
        print(f"ERROR: Expected {EXPECTED_SIZE} bytes, got {len(data)}")
        sys.exit(1)

    orig_hash = hashlib.sha256(bytes(data)).hexdigest()
    print(f"Input:  {input_path}")
    print(f"SHA256: {orig_hash}")
    print(f"Size:   {len(data)} bytes (0x{len(data):X})")

    if orig_hash in SUPPORTED_SHA256:
        print(f"Known:  {SUPPORTED_SHA256[orig_hash]}")
    else:
        print(f"WARNING: SHA256 is not in SUPPORTED_SHA256!")
        for h, label in SUPPORTED_SHA256.items():
            print(f"  Supported: {h}  {label}")
        print(f"  Got:       {orig_hash}")
        print(f"  Continuing anyway — patch site verification will catch problems.")
    print()

    original_data = bytes(data)  # keep for IPS diff

    # Apply patches
    print("Applying patches...")
    errors = []

    for patch in PATCHES:
        name = patch["name"]
        offset = patch["file_offset"]
        expected = patch["original"]
        replacement = patch["replacement"]
        length = len(replacement)

        if expected is not None:
            actual = bytes(data[offset:offset + len(expected)])
            if actual != expected:
                errors.append(
                    f"  {name}\n"
                    f"    File 0x{offset:05X}\n"
                    f"    Expected: {expected.hex()}\n"
                    f"    Found:    {actual.hex()}"
                )
                continue

        data[offset:offset + length] = replacement
        mem_addr = file_to_mem(offset)
        print(f"  OK: {name}")
        print(f"      Mem 0x{mem_addr:08X}, file 0x{offset:05X}, {length} bytes")

    if errors:
        print()
        print("ERRORS — the following patches failed verification:")
        for e in errors:
            print(e)
        sys.exit(1)

    # Verify
    print()
    changed_bytes = sum(1 for a, b in zip(original_data, data) if a != b)
    print(f"Total bytes changed: {changed_bytes}")
    print(f"File size: {len(data)} bytes (unchanged)")

    # Write output
    with open(output_path, 'wb') as f:
        f.write(data)
    print(f"Output: {output_path}")

    patched_hash = hashlib.sha256(bytes(data)).hexdigest()
    print(f"SHA256: {patched_hash}")

    if ips_path:
        ips_data = generate_ips(original_data, bytes(data))
        with open(ips_path, 'wb') as f:
            f.write(ips_data)
        print(f"IPS:    {ips_path} ({len(ips_data)} bytes)")

    print()
    print("Done. Patch applied successfully.")

    # Debugger reference
    print()
    print("=" * 66)
    print("DEBUGGER BREAKPOINT REFERENCE")
    print("=" * 66)
    print()
    print("Patched functions (Integral SLPM_862.47):")
    print()
    print(f"  menu_gcl_exec_block    0x800478B4  (main radio interpreter)")
    print(f"    Patch A (ptr offset) 0x800478CC  addiu $s1, $s3, 5")
    print(f"    Patch B (j tramp)    0x800478E0  j 0x{TRAMP_B_ADDR:08X}")
    print(f"    Patch C (jal dword)  0x80047918  jal 0x{TRAMP_C_ADDR:08X}")
    print(f"    Patch D (advance)    0x80047A4C  addiu $v0, $v0, -4")
    print()
    print(f"  radio_moveToNext       0x80047880")
    print(f"    Patch E (jal dword)  0x80047894  jal 0x{TRAMP_C_ADDR:08X}")
    print()
    print(f"  menu_radio_codec_task  0x80047AA0  (approx prologue)")
    print(f"    Patch F (j tramp)    0x80047BE4  j 0x{TRAMP_F_ADDR:08X}")
    print()
    print(f"  Trampolines (dead code at 0x{TRAMPOLINE_BASE:08X}):")
    print(f"    trampoline_B         0x{TRAMP_B_ADDR:08X}  block size 4-byte read")
    print(f"    trampoline_C         0x{TRAMP_C_ADDR:08X}  read_dword function")
    print(f"    trampoline_F         0x{TRAMP_F_ADDR:08X}  font offset 4-byte read")
    print(f"    (dead code region:   0x{TRAMPOLINE_BASE:08X}–0x{DEAD_CODE_END:08X}, {DEAD_CODE_END - TRAMPOLINE_BASE} bytes available)")
    print()
    print(f"  Unpatched reference functions:")
    print(f"    menu_gcl_read_word   0x80047098  (original 2-byte read, kept)")


if __name__ == '__main__':
    main()
