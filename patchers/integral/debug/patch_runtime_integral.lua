-- Runtime patch for MGS1 Integral (SLPM_862.47) via PCSX-Redux Lua
-- Writes trampoline code and patches jump sites directly in RAM.
-- Run after CRT0 finishes but before any radio calls.
--
-- Trampolines are placed at 0x800918B4 (dead code in text segment).
-- No infrastructure patches needed — text segment is never cleared.
--
-- Usage in PCSX-Redux: Load this script from the Lua console,
-- then call apply_patch() when the game is paused at a suitable point.

local function write32(addr, value)
    PCSX.writeMem32(addr, value)
end

local function read32(addr)
    return PCSX.readMem32(addr)
end

function apply_patch()
    print("=== MGS1 Integral 4-byte codec size patch ===")

    -- Verify we're patching the right binary
    local check = read32(0x800478CC)
    if check ~= 0x26710003 then
        -- Maybe already patched?
        if check == 0x26710005 then
            print("Already patched!")
            return
        end
        print(string.format("ERROR: unexpected value at 0x800478CC: 0x%08X", check))
        print("Is the Integral binary (SLPM_862.47) loaded?")
        return
    end

    -- =====================================================================
    -- Trampoline B — 4-byte block header size read (48 bytes at 0x800918B4)
    -- =====================================================================
    write32(0x800918B4, 0x92620001)  -- lbu  $v0, 1($s3)
    write32(0x800918B8, 0x92630002)  -- lbu  $v1, 2($s3)
    write32(0x800918BC, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x800918C0, 0x00621025)  -- or   $v0, $v1, $v0
    write32(0x800918C4, 0x92630003)  -- lbu  $v1, 3($s3)
    write32(0x800918C8, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x800918CC, 0x00621025)  -- or   $v0, $v1, $v0
    write32(0x800918D0, 0x92630004)  -- lbu  $v1, 4($s3)
    write32(0x800918D4, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x800918D8, 0x92640005)  -- lbu  $a0, 5($s3)
    write32(0x800918DC, 0x08011E3C)  -- j    0x800478F0
    write32(0x800918E0, 0x00000000)  -- nop
    print("  Trampoline B written at 0x800918B4")

    -- =====================================================================
    -- Trampoline C — read_dword function (52 bytes at 0x800918E4)
    -- =====================================================================
    write32(0x800918E4, 0x90A20000)  -- lbu  $v0, 0($a1)
    write32(0x800918E8, 0x90A30001)  -- lbu  $v1, 1($a1)
    write32(0x800918EC, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x800918F0, 0x00621025)  -- or   $v0, $v1, $v0
    write32(0x800918F4, 0x90A30002)  -- lbu  $v1, 2($a1)
    write32(0x800918F8, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x800918FC, 0x00621025)  -- or   $v0, $v1, $v0
    write32(0x80091900, 0x90A30003)  -- lbu  $v1, 3($a1)
    write32(0x80091904, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x80091908, 0x00621825)  -- or   $v1, $v1, $v0
    write32(0x8009190C, 0x24A20004)  -- addiu $v0, $a1, 4
    write32(0x80091910, 0x03E00008)  -- jr   $ra
    write32(0x80091914, 0xAC830000)  -- sw   $v1, 0($a0)  (delay slot)
    print("  Trampoline C written at 0x800918E4")

    -- =====================================================================
    -- Trampoline F — 4-byte font offset read (48 bytes at 0x80091918)
    -- =====================================================================
    write32(0x80091918, 0x92020001)  -- lbu  $v0, 1($s0)
    write32(0x8009191C, 0x92050002)  -- lbu  $a1, 2($s0)
    write32(0x80091920, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x80091924, 0x00A21025)  -- or   $v0, $a1, $v0
    write32(0x80091928, 0x92050003)  -- lbu  $a1, 3($s0)
    write32(0x8009192C, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x80091930, 0x00A21025)  -- or   $v0, $a1, $v0
    write32(0x80091934, 0x92050004)  -- lbu  $a1, 4($s0)
    write32(0x80091938, 0x00021200)  -- sll  $v0, $v0, 8
    write32(0x8009193C, 0x00A22825)  -- or   $a1, $a1, $v0
    write32(0x80091940, 0x08011EFD)  -- j    0x80047BF4
    write32(0x80091944, 0x00000000)  -- nop
    print("  Trampoline F written at 0x80091918")

    -- =====================================================================
    -- Patch sites — redirect to trampolines
    -- =====================================================================

    -- Patch A: ptr offset pScript+3 → pScript+5
    write32(0x800478CC, 0x26710005)
    print("  Patch A applied (ptr offset +5)")

    -- Patch B: j trampoline_B
    write32(0x800478E0, 0x0802462D)  -- j 0x800918B4
    write32(0x800478E4, 0x00000000)  -- nop
    print("  Patch B applied (j trampoline_B)")

    -- Patch C: jal read_dword
    write32(0x80047918, 0x0C024639)  -- jal 0x800918E4
    print("  Patch C applied (jal read_dword)")

    -- Patch D: advance size-2 → size-4
    write32(0x80047A4C, 0x2442FFFC)
    print("  Patch D applied (advance -4)")

    -- Patch E: jal read_dword (radio_moveToNext)
    write32(0x80047894, 0x0C024639)  -- jal 0x800918E4
    print("  Patch E applied (jal read_dword)")

    -- Patch F: j trampoline_F
    write32(0x80047BE4, 0x08024646)  -- j 0x80091918
    write32(0x80047BE8, 0x00000000)  -- nop
    print("  Patch F applied (j trampoline_F)")

    print()
    print("All patches applied! Safe to resume.")
    print("Verify: x/12xw 0x800918B4  (should show trampoline B)")
end

print("MGS1 Integral patch loaded. Call apply_patch() when game is paused.")
