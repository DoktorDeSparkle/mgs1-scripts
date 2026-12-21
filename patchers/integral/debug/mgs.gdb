### mgs.gdb — PCSX-Redux remote debug session for mgs_reversing dev build
### Usage: gdb -x mgs.gdb
### Output is logged to /tmp/mgs-debug.log
###
### Dev build addresses (from obj_dev/asm.map):
###   menu_gcl_exec_block_800478B4  -> 0x800692E8
###   radio_moveToNext_80047880     -> 0x800692B4
###   menu_radio_codec_task_proc    -> 0x800694D4
###   menu_gcl_read_word_80047098   -> 0x80068ACC

set architecture mips
set endian big
set pagination off
set print pretty on

### Log all GDB output to a file so we can inspect after a crash
set logging file /tmp/mgs-debug.log
set logging overwrite on
set logging redirect off
set logging enabled on

### Suppress BIOS/exception-vector SIGTRAPs (0x80000080, 0xb0000000, etc.)
### Must be set before connecting so GDB never tries to "pass" an in-flight signal
handle SIGTRAP nostop noprint nopass

### Convenience labels (no ELF debug info available)
set $fn_exec_block    = 0x800692E8
set $fn_moveToNext    = 0x800692B4
set $fn_codec_task    = 0x800694D4
set $fn_read_word     = 0x80068ACC
set $exc_vector       = 0x80000080

echo \nConnecting to PCSX-Redux GDB server on localhost:3333...\n
target remote localhost:3333

echo \nSetting breakpoints (hardware breakpoints — required by PCSX-Redux GDB stub)...\n

### BP 1 — exception vector: disabled until after exec_block fires
### Once armed, fires on the FIRST exception and stops so we can see root cause
hbreak *$exc_vector
commands 1
  echo \n=== EXCEPTION VECTOR HIT (0x80000080) — likely first fault ===\n
  info registers
  echo \n---- CP0 state ----\n
  printf "  EPC    = 0x%08X  (faulting instruction)\n", $pc
  printf "  Cause  = 0x%08X\n", $cause
  printf "  BadVA  = 0x%08X\n", $badvaddr
  printf "  SP     = 0x%08X\n", $sp
  echo \n---- 16 bytes at faulting PC (EPC in Cause before handler ran) ----\n
  echo NOTE: $pc here is already the handler entry, check Cause/EPC above\n
  echo Type 'c' to continue or examine state manually.\n
end
disable 1

### BP 2 — entry to exec_block
hbreak *$fn_exec_block
commands 2
  silent
  echo \n=== HIT: menu_gcl_exec_block_800478B4 ===\n
  printf "  pScript       = 0x%08X\n", $a0
  printf "  pScript[0]    = 0x%02X  (expect 0x80)\n", *(unsigned char*)($a0)
  printf "  pScript[1..4] = 0x%02X 0x%02X 0x%02X 0x%02X  (4-byte totalSize)\n", \
         *(unsigned char*)($a0+1), *(unsigned char*)($a0+2), \
         *(unsigned char*)($a0+3), *(unsigned char*)($a0+4)
  printf "  totalSize     = %d (0x%X)\n", \
         ((*(unsigned char*)($a0+1) << 24) | (*(unsigned char*)($a0+2) << 16) | \
          (*(unsigned char*)($a0+3) << 8)  |  *(unsigned char*)($a0+4)), \
         ((*(unsigned char*)($a0+1) << 24) | (*(unsigned char*)($a0+2) << 16) | \
          (*(unsigned char*)($a0+3) << 8)  |  *(unsigned char*)($a0+4))
  printf "  Caller ($ra)  = 0x%08X\n", $ra
  echo ---- first 24 bytes of pScript ----\n
  x/24xb $a0
  echo \n---- Arming exception-vector breakpoint ----\n
  enable 1
  continue
end

### BP 3 — codec_task_proc entry
hbreak *$fn_codec_task
commands 3
  silent
  echo \n=== HIT: menu_radio_codec_task_proc_80047AA0 ===\n
  printf "  sp = 0x%08X\n", $sp
  printf "  ra = 0x%08X\n", $ra
  echo ---- Arming exception-vector breakpoint ----\n
  enable 1
  continue
end

### BP 4 — radio_moveToNext
hbreak *$fn_moveToNext
commands 4
  silent
  echo \n=== HIT: radio_moveToNext_80047880 ===\n
  printf "  pScript       = 0x%08X\n", $a0
  printf "  pScript[1..4] = 0x%02X 0x%02X 0x%02X 0x%02X\n", \
         *(unsigned char*)($a0+1), *(unsigned char*)($a0+2), \
         *(unsigned char*)($a0+3), *(unsigned char*)($a0+4)
  continue
end

### WP 5 — write watchpoint on PSX kernel ToT[1].head (0x80000108)
### Fires when ANYTHING writes to address 0x108 — catches the corruption
### before the crash instruction in mts_isend.
### NOTE: PCSX-Redux GDB stub may not support hardware data watchpoints.
###       If GDB prints "Cannot insert watchpoint" or hangs, delete WP 5
###       and use the conditional hbreak at the crash site below instead.
watch *(int*)0x80000108
commands 5
  echo \n=== WRITE TO KERNEL 0x80000108 (ToT[1].head) DETECTED ===\n
  printf "  PC writing     = 0x%08X\n", $pc
  printf "  value written  = 0x%08X\n", *(int*)0x80000108
  printf "  SP             = 0x%08X\n", $sp
  printf "  RA             = 0x%08X\n", $ra
  info registers
  echo Type 'bt' for backtrace or 'c' to continue.\n
end
disable 5

### Enable WP 5 from exec_block so it only arms during GCL execution.
### Update BP 2 commands to also enable the watchpoint.
### (Re-define BP 2 to include the enable.)
commands 2
  silent
  echo \n=== HIT: menu_gcl_exec_block_800478B4 ===\n
  printf "  pScript       = 0x%08X\n", $a0
  printf "  pScript[0]    = 0x%02X  (expect 0x80)\n", *(unsigned char*)($a0)
  printf "  pScript[1..4] = 0x%02X 0x%02X 0x%02X 0x%02X  (4-byte totalSize)\n", \
         *(unsigned char*)($a0+1), *(unsigned char*)($a0+2), \
         *(unsigned char*)($a0+3), *(unsigned char*)($a0+4)
  printf "  totalSize     = %d (0x%X)\n", \
         ((*(unsigned char*)($a0+1) << 24) | (*(unsigned char*)($a0+2) << 16) | \
          (*(unsigned char*)($a0+3) << 8)  |  *(unsigned char*)($a0+4)), \
         ((*(unsigned char*)($a0+1) << 24) | (*(unsigned char*)($a0+2) << 16) | \
          (*(unsigned char*)($a0+3) << 8)  |  *(unsigned char*)($a0+4))
  printf "  Caller ($ra)  = 0x%08X\n", $ra
  echo ---- first 24 bytes of pScript ----\n
  x/24xb $a0
  echo \n---- Arming exception-vector BP and kernel-write watchpoint ----\n
  enable 1
  enable 5
  continue
end

echo \nBreakpoints set. Exception BP and kernel-write WP are disabled until exec_block fires.\n
echo All output is also being written to /tmp/mgs-debug.log\n
echo After a crash: cat /tmp/mgs-debug.log | tail -100\n\n
echo NOTE: if GDB reports watchpoint unsupported, remove WP 5 block from mgs.gdb\n\n

continue
