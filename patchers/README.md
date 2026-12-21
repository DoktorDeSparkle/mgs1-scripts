# Executable patchers

The game reads each codec call's length from a 2-byte field, capping a call at
65535 bytes. These patches widen it to 4 bytes so longer translations fit.
They go together with `RadioDatRecompiler.py --long`: a patched executable
needs a `--long` RADIO.DAT, and the original executable needs a normal one.

| Folder | Release | Executable | Build |
|---|---|---|---|
| `jpn/` | Japanese, disc 1 | SLPM_861.11 | `testing/runJpnBuildTest-patched.sh` |
| `integral/` | Integral, disc 1 | SLPM_862.47 | `integral/build.sh` |

`integral/overlays/` is only for the other Integral route, recompiling the
[mgs_reversing fork](https://github.com/DoktorDeSparkle/mgs_reversing/tree/expand-radio),
which moves functions that stage overlays call.

Status: not yet verified by in-game testing. Disc 2 executables are not covered.
No game files are included; supply your own.
