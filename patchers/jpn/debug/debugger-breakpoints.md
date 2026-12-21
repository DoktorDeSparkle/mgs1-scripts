# Debugger Breakpoint Reference — Patched SLPM_861.11

## Binary Hashes

| Version | SHA-256 |
|---------|---------|
| Original | `e3902d09992cb7f3f903a411743f27f65701089602931370e6b15b7532afb477` |
| Patched | `46598803ae57623973ca5a1c4b13ef65df261ffa5b342c16e7f5e2ab25c90f9d` |

---

## Patched Function Addresses

### menu_gcl_exec_block — `0x800486C8`

The main radio script interpreter. Reads block headers and dispatches sub-commands (TALK, VOICE, ANIM, etc.).

| Offset | Patch | Instruction | What to watch |
|--------|-------|-------------|---------------|
| `0x800486E0` | A | `addiu $s1, $s3, 5` | `$s1` = payload pointer (should be `pScript+5`) |
| `0x800486F0` | B | `j 0x80080190` | Jumps to trampoline for 4-byte size read |
| `0x80048700` | — | `beq $a0, $zero, exit` | `$a0` = first payload byte; `$s4` = block size (set in delay slot) |
| `0x8004871C` | C | `jal 0x800801C0` | Calls read_dword for 0xFF cmd size; check `$v0` return (ptr+4) |
| `0x80048724` | — | `addu $s1, $v0, $zero` | `$s1` = pointer past the 4-byte size field |
| `0x80048850` | — | `lw $v0, 16($sp)` | Loads the 32-bit size from stack |
| `0x80048858` | D | `addiu $v0, $v0, -4` | `$v0` = advance distance (`size - 4`) |
| `0x80048860` | — | `addu $s1, $s1, $v0` | `$s1` advances past the sub-command payload |

### radio_moveToNext — `0x8004868C`

Skips past a sub-block by reading its size.

| Offset | Patch | Instruction | What to watch |
|--------|-------|-------------|---------------|
| `0x800486A0` | E | `jal 0x800801C0` | Calls read_dword; `$a1` = data ptr, `$a0` = &output |
| `0x800486A8` | — | `lw $v0, 16($sp)` | `$v0` = 32-bit size read from stack |
| `0x800486B0` | — | `addu $v0, $s0, $v0` | `$v0` = return pointer (base + size) |

### menu_radio_codec_task_proc — `0x800488B4` (approx)

Sets up the radio codec task, including font address calculation.

| Offset | Patch | Instruction | What to watch |
|--------|-------|-------------|---------------|
| `0x800489FC` | F | `j 0x800801F4` | Jumps to trampoline for 4-byte font offset read |
| `0x80048A0C` | — | `addiu $a1, $a1, 1` | `$a1` = 32-bit size + 1 (font addr offset) |
| `0x80048A10` | — | `jal 0x80045978` | font_set_font_addr(`1`, `$s0 + $a1`) |

---

## Trampoline Addresses

Trampolines are written over dead (unreferenced) code at `0x80080190` in the
text segment. Since the text segment is loaded from file and never cleared at
runtime, no infrastructure patches (CRT0, bzero, header) are needed.

Dead code region: `0x80080190`–`0x80080898` (1820 bytes, 148 used).

### trampoline_B — `0x80080190` (block header size)

Reads `pScript[1..4]` as 4-byte big-endian into `$v0`/`$v1`.

| Offset | Instruction | Register state |
|--------|-------------|----------------|
| `0x80080190` | `lbu $v0, 1($s3)` | Entry — `$s3` = pScript |
| `0x800801B0` | `sll $v0, $v0, 8` | `$v0` = upper 24 bits |
| `0x800801B4` | `lbu $a0, 5($s3)` | `$a0` = first payload byte |
| `0x800801B8` | `j 0x80048700` | Returns to beq; delay slot merges `$s4` |

### trampoline_C — `0x800801C0` (read_dword function)

Drop-in replacement for `menu_gcl_read_word`. Called by both Patch C and Patch E.

| Offset | Instruction | Register state |
|--------|-------------|----------------|
| `0x800801C0` | `lbu $v0, 0($a1)` | Entry — `$a1` = data ptr, `$a0` = &output |
| `0x800801E4` | `or $v1, $v1, $v0` | `$v1` = full 32-bit value |
| `0x800801E8` | `addiu $v0, $a1, 4` | `$v0` = pointer past 4 bytes |
| `0x800801EC` | `jr $ra` | Returns; delay slot stores `$v1` → `*$a0` |

### trampoline_F — `0x800801F4` (font offset read)

Reads `radioDatIter[1..4]` as 4-byte big-endian into `$a1`.

| Offset | Instruction | Register state |
|--------|-------------|----------------|
| `0x800801F4` | `lbu $v0, 1($s0)` | Entry — `$s0` = radioDatIter |
| `0x80080218` | `or $a1, $a1, $v0` | `$a1` = full 32-bit size |
| `0x8008021C` | `j 0x80048A0C` | Returns to `addiu $a1, $a1, 1` |

---

## Unpatched Reference Functions

| Function | Address | Purpose |
|----------|---------|---------|
| `menu_gcl_read_word` | `0x80047E1C` | Original 2-byte read (still used by other callers) |
| `font_set_font_addr` | `0x80045978` | Sets font rendering address |
| `mts_get_bss_tail` | `0x8008D298` | Returns `0x800C3BC8` — UNCHANGED |
| `menu_gcl_exec_block` (original entry) | `0x800486C8` | Break here to catch all codec calls |

---

## GDB Quick Reference

```gdb
# Connect to PCSX-Redux
target remote :3333

# Break at codec interpreter entry
b *0x800486C8

# Break at trampoline (watch 4-byte read happen)
b *0x80080190

# Watch the size value after it's computed
b *0x80048700
# then: p/x $s4  (should show 32-bit block size after delay slot)

# Watch the read_dword result
b *0x800801E4
# then: p/x $v1  (full 32-bit value read)

# Verify trampolines are intact
x/12xw 0x80080190
# Should show trampoline B code

# Examine pScript bytes
x/8xb $s3

# Examine current sub-command
x/8xb $s1
```
