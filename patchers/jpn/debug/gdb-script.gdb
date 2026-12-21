# Connect to PCSX-Redux
target remote :3333

# Break at codec interpreter entry
b *0x800486C8

# Break at trampoline (watch 4-byte read happen)
b *0x800C3B28

# Watch the size value after it's computed
b *0x80048700
# then: p/x $s4  (should show 32-bit block size after delay slot)

# Watch the read_dword result
b *0x800C3B7C
# then: p/x $v1  (full 32-bit value read)

# Verify trampolines survive in memory
x/12xw 0x800C3B28
# Should show trampoline B code, NOT zeros or SPU data

# Verify CRT0 BSS clear boundary
x/1xw 0x80099C28
# Should show 0x24633B28 (patched addiu)

# Examine pScript bytes
x/8xb $s3

# Examine current sub-command
x/8xb $s1