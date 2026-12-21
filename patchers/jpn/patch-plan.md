# Binary Patch Plan — SLPM_861.11 (Japanese MGS1)

## Goal

Expand the radio codec block size field from **2 bytes to 4 bytes** in the Japanese PSX binary, lifting the 65,535-byte limit on codec call blocks. This enables longer translated dialogue (e.g. the Integral staff calls on freq 140.07).

The RADIO.DAT data files must also be rebuilt with 4-byte size fields — that is a separate tool/step. This document covers only the binary (executable) patch.

---

## Patch Summary

| Patch | Type | What changes | Address |
|-------|------|-------------|---------|
| A | In-place | Payload pointer offset: `pScript+3` → `pScript+5` | `0x800486E0` |
| B | Trampoline | Block header size: 2-byte → 4-byte read | `0x800486F0` → `0x80080190` |
| C | Redirect `jal` | 0xFF cmd size: `read_word` → `read_dword` | `0x8004871C` → `0x800801C0` |
| D | In-place | Post-handler advance: `size - 2` → `size - 4` | `0x80048858` |
| E | Redirect `jal` | `radio_moveToNext` size: reuses trampoline C | `0x800486A0` → `0x800801C0` |
| F | Trampoline | Font address offset: 2-byte → 4-byte read | `0x800489FC` → `0x800801F4` |

No infrastructure patches needed (no header, CRT0, or bzero changes).

---

## Trampoline Placement — Dead Code in Text Segment

Trampolines are written over dead (unreferenced) code at `0x80080190` in the
text segment. Verified against all 184 stage overlays across both discs.

| Trampoline | Address | File Offset | Size |
|------------|---------|-------------|------|
| B (block size read) | `0x80080190` | `0x070990` | 48 bytes |
| C (read_dword func) | `0x800801C0` | `0x0709C0` | 52 bytes |
| F (font offset) | `0x800801F4` | `0x0709F4` | 48 bytes |
| **Total** | | | **148 bytes** |
| Available in region | `0x80080190`–`0x80080898` | | 1820 bytes |

**Why text segment is safe:** The text segment is loaded from file by the BIOS
at boot and never cleared or overwritten at runtime. Unlike BSS (which has
CRT0 clearing, bzero init, and MTS task initialization), text segment code
persists unchanged throughout execution.

---

## Patch A — Block Header Pointer Offset (IN-PLACE)

**What it does:** After reading the block header `[0x80 tag][size field][payload...]`, the code sets a pointer to the start of the payload. With a 2-byte size field, payload starts at byte 3. With 4-byte, it starts at byte 5.

**Address:** `0x800486E0` / file offset `0x38EE0`

```
Before: 26710003  addiu $s1, $s3, 3    ; ptr = pScript + 3
After:  26710005  addiu $s1, $s3, 5    ; ptr = pScript + 5
```

---

## Patch B — Block Header Size Read (TRAMPOLINE)

**What it does:** `menu_gcl_exec_block` reads the total block size from `pScript[1..2]` as a 2-byte big-endian value into `$s4`. We expand this to read `pScript[1..4]` as a 4-byte value.

**Patch site at `0x800486F0` (file offset `0x38EF0`):**

```
0x800486F0: 92620001 → j 0x80080190   (trampoline B)
0x800486F4: 92630002 → 00000000       nop
```

**Trampoline B at `0x80080190` (file offset `0x70990`, 12 instructions / 48 bytes):**

```mips
0x80080190: 92620001  lbu  $v0, 1($s3)      ; byte 1 (MSB)
0x80080194: 92630002  lbu  $v1, 2($s3)      ; byte 2
0x80080198: 00021200  sll  $v0, $v0, 8
0x8008019C: 00621025  or   $v0, $v1, $v0    ; v0 = (b1<<8)|b2
0x800801A0: 92630003  lbu  $v1, 3($s3)      ; byte 3
0x800801A4: 00021200  sll  $v0, $v0, 8
0x800801A8: 00621025  or   $v0, $v1, $v0    ; v0 = (b1<<16)|(b2<<8)|b3
0x800801AC: 92630004  lbu  $v1, 4($s3)      ; byte 4 (LSB)
0x800801B0: 00021200  sll  $v0, $v0, 8      ; v0 = (b1<<24)|(b2<<16)|(b3<<8)
0x800801B4: 92640005  lbu  $a0, 5($s3)      ; first payload byte
0x800801B8: 080121C0  j    0x80048700       ; → beq $a0, $zero, exit
0x800801BC: 00000000  nop
```

---

## Patch C — 0xFF Command Size Read (TRAMPOLINE)

**What it does:** When the interpreter encounters an `0xFF` sub-command, it calls `menu_gcl_read_word` to read a 2-byte command size. We redirect to `read_dword` which reads 4 bytes.

**Patch site at `0x8004871C` (file offset `0x38F1C`):**

```
Before: 0C011F87  jal 0x80047E1C  (menu_gcl_read_word)
After:  0C200070  jal 0x800801C0  (trampoline C — read_dword)
```

**Trampoline C at `0x800801C0` (file offset `0x709C0`, 13 instructions / 52 bytes):**

```mips
0x800801C0: 90A20000  lbu  $v0, 0($a1)      ; byte 0 (MSB)
0x800801C4: 90A30001  lbu  $v1, 1($a1)      ; byte 1
0x800801C8: 00021200  sll  $v0, $v0, 8
0x800801CC: 00621025  or   $v0, $v1, $v0
0x800801D0: 90A30002  lbu  $v1, 2($a1)      ; byte 2
0x800801D4: 00021200  sll  $v0, $v0, 8
0x800801D8: 00621025  or   $v0, $v1, $v0
0x800801DC: 90A30003  lbu  $v1, 3($a1)      ; byte 3 (LSB)
0x800801E0: 00021200  sll  $v0, $v0, 8
0x800801E4: 00621825  or   $v1, $v1, $v0    ; v1 = full 32-bit value
0x800801E8: 24A20004  addiu $v0, $a1, 4     ; v0 = pointer past 4 bytes
0x800801EC: 03E00008  jr   $ra
0x800801F0: AC830000  sw   $v1, 0($a0)      ; *a0 = result (delay slot)
```

---

## Patch D — Post-Handler Pointer Advance (IN-PLACE)

**Address:** `0x80048858` / file offset `0x39058`

```
Before: 2442FFFE  addiu $v0, $v0, -2
After:  2442FFFC  addiu $v0, $v0, -4
```

---

## Patch E — radio_moveToNext Size Read (REUSES TRAMPOLINE C)

**Address:** `0x800486A0` / file offset `0x38EA0`

```
Before: 0C011F87  jal 0x80047E1C  (menu_gcl_read_word)
After:  0C200070  jal 0x800801C0  (trampoline C — read_dword)
```

---

## Patch F — Font Address Offset (TRAMPOLINE)

**Patch site at `0x800489FC` (file offset `0x391FC`):**

```
0x800489FC: 92020001 → j 0x800801F4   (trampoline F)
0x80048A00: 92050002 → 00000000       nop
```

**Trampoline F at `0x800801F4` (file offset `0x709F4`, 12 instructions / 48 bytes):**

```mips
0x800801F4: 92020001  lbu  $v0, 1($s0)      ; byte 1 (MSB)
0x800801F8: 92050002  lbu  $a1, 2($s0)      ; byte 2
0x800801FC: 00021200  sll  $v0, $v0, 8
0x80080200: 00A21025  or   $v0, $a1, $v0
0x80080204: 92050003  lbu  $a1, 3($s0)      ; byte 3
0x80080208: 00021200  sll  $v0, $v0, 8
0x8008020C: 00A21025  or   $v0, $a1, $v0
0x80080210: 92050004  lbu  $a1, 4($s0)      ; byte 4 (LSB)
0x80080214: 00021200  sll  $v0, $v0, 8
0x80080218: 00A22825  or   $a1, $a1, $v0    ; a1 = full 32-bit size
0x8008021C: 08012283  j    0x80048A0C       ; → addiu $a1, $a1, 1
0x80080220: 00000000  nop
```

---

## Complete Byte-Level Change Table

| Patch | File Offset | Len | Original | Replacement | Description |
|-------|-------------|-----|----------|-------------|-------------|
| A | `0x38EE0` | 4 | `03007126` | `05007126` | ptr offset 3→5 |
| B (jmp) | `0x38EF0` | 8 | `01006292 02006392` | `j 0x80080190` + nop | j trampoline_B |
| C (jal) | `0x38F1C` | 4 | `871F010C` | `jal 0x800801C0` | jal → read_dword |
| D | `0x39058` | 4 | `FEFF4224` | `FCFF4224` | advance -2→-4 |
| E (jal) | `0x38EA0` | 4 | `871F010C` | `jal 0x800801C0` | jal → read_dword |
| F (jmp) | `0x391FC` | 8 | `01000292 02000592` | `j 0x800801F4` + nop | j trampoline_F |
| Tramp B | `0x70990` | 48 | (dead code) | See assembly above | 4-byte block size read |
| Tramp C | `0x709C0` | 52 | (dead code) | See assembly above | read_dword function |
| Tramp F | `0x709F4` | 48 | (dead code) | See assembly above | 4-byte font offset read |

Total bytes modified: 155. File size unchanged (643,072 bytes).

---

## Important: What NOT to Patch

`menu_gcl_read_word` (`0x80047E1C`) is called from **many** functions for reading 2-byte data values (face codes, contact frequencies, animation IDs, etc.) that are genuinely 16-bit. Only the specific call sites in `menu_gcl_exec_block` (Patch C) and `radio_moveToNext` (Patch E) read **size fields** that need expansion. Do **not** modify `menu_gcl_read_word` itself or any of its other callers.

---

## Verification

- **Pre-patch:** SHA-256 of original, byte-exact match at every patch site
- **Post-patch:** Re-read and confirm all modified bytes, confirm file size unchanged
- **Runtime:** Load in PCSX-Redux, trigger a radio call, verify dialogue plays without crash or truncation
- **Quick GDB check:** `x/12xw 0x80080190` — should show trampoline B instructions
