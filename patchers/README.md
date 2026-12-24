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

Status: not yet verified by in-game testing. No game files are included;
supply your own.

## Supported hashes for patching

SHA-256 of the **unmodified** executable. Check yours with `shasum -a 256 <file>`.
Each patcher prints the hash of its input and warns if it is not listed here.

| Release | File(s) | Size | SHA-256 |
|---|---|---|---|
| Japanese | `SLPM_861.11` (disc 1), `SLPM_861.12` (disc 2) | 643072 | `e3902d09992cb7f3f903a411743f27f65701089602931370e6b15b7532afb477` |
| Integral | `SLPM_862.47` (disc 1), `SLPM_862.48` (disc 2) | 641024 | `4b8252b65953a02021486406cfcdca1c7670d1d1a8f3cf6e750ef6e360dc3a2f` |

Each disc pair shares one identical executable, so the patch applies to both
discs. The build scripts only handle disc 1 so far.

Patched output, to confirm a run (the patch is deterministic):

| Release | SHA-256 of patched executable |
|---|---|
| Japanese | `46598803ae57623973ca5a1c4b13ef65df261ffa5b342c16e7f5e2ab25c90f9d` |
| Integral | `a8642f51c105c8363f28ae5209e95c9e3361c5abe11d9622619dbb87b0a563d6` |

### Not supported

- **USA** (`SLUS_005.94`, `SLUS_007.76`): there is no patcher for USA, and none
  is needed for the undub. If you need one, please
  [open a GitHub issue](https://github.com/DoktorDeSparkle/mgs1-scripts/issues).
  The copy used for the undub work has SHA-256
  `3342f75717c5134aec832547691c2354e67a253abfcfa9e0e823e2133bb1fc32`.
  Other USA revisions are not catalogued here.
- **Integral VR disc** (`SLPM_862.49`, 630784 bytes): different executable.
- Any executable with a different size or hash. The Japanese patcher also
  checks the original bytes at each patch site and refuses to patch on a mismatch.

### Adding a version

1. Run the patcher on the new executable and read the warnings.
2. If every patch site verifies, test the result in game.
3. Add the hash to `SUPPORTED_SHA256` in the patcher script and to the tables above.

## Calls that are too long

Without `--long`, `RadioDatRecompiler.py` refuses to write a RADIO.DAT when any
call exceeds the 2-byte size limit (65535 bytes). It lists the calls, exits with
code 2 and writes nothing, so `set -e` build scripts stop there. To build a
deliberately broken disc for crash testing, pass `--allow-oversize` or set
`RECOMPILER_ALLOW_OVERSIZE=1`; the call then gets a clamped `FFFF` size.
