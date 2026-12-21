# CCPA 1004.7 port validation

Date: 2026-12-06. This is a locally modified candidate, not a Samsung release.
Firmware installation and DDC/CI switching to DP2 succeeded on one
LC49RG90SSNXZA monitor (model C49RG90SSN, label version CA03, manufactured
June 2022) running the CCPA family firmware.

This is the **same model code** as the CCAA test monitor. The model code does
not identify the firmware family, so owners must check the software version
under System → Self Diagnosis (`m-RG949CCAA-…` or `m-RG949CCPA-…`).

## Source image

The CCPA image ships in the same Samsung archive as the CCAA image
(`CRG9_firmware.zip`, file ID 7978758):

```text
m-RG949CCPA-1004.6[A294].bin
2951988 bytes
SHA-256: 1cec199ac2ebda949fda74394628f27814ceab0d131e0be30eaae556db9e5a19
decompressed application SHA-256: d266c60c3a39c8741a495b40144b21d693f1f345baf52066e18a234cb3e9f87c
```

## Same bug, same function

Before patching, the monitor behaved exactly as described for CCAA 1007.2:
VCP `0x60` = `0x09` selected DP1, `0x06` selected HDMI, `0x03` caused a brief
flicker without switching, and every other value from `0x00` to `0xFF`,
including `0x0A`, was ignored. Reads of `0x60` returned `0x0A` while DP2 was
displayed.

The CCPA input setter is the CCAA setter moved by **+0x2C2** in the
decompressed application (runtime `0x26D8BE`/`0x26D999` versus
`0x26D5FC`/`0x26D6D7`). The 0x21-byte entry block and 0x11-byte outline block
are byte-identical except for three absolute operands:

| Operand | CCAA 1007.2 | CCPA 1004.6 |
| --- | --- | --- |
| input byte (`movhi`/`lbz`) | `0x4930C4` | `0x493A54` |
| selector byte (`movhi`/`sb`) | `0x49FE1F` | `0x4A07D3` |
| shared selection call (`bg.jal`) | `0x26A9E6` | `0x26AC89` |

The HDMI branch and the shared call site both call `0x26AC89`, as in CCAA.

## Change

The two replacements are the CCAA replacements at +0x2C2. All PC-relative
displacements are unchanged because both endpoints moved together. The only
operand that differs is the copied byte store, taken from this image's own
HDMI branch (`f8c707d3` instead of `f8c7fe1f`).

```text
stream 0x6a0cd  old d0e9f5c6 c0e00941 f8c707d3
                new d0ea0682 d0e9f5a6 90ca 9002
stream 0x6a199  old 98c3 c0e00941 f8c707d3 e7ffa5cc 2ffdde
                new 98c3 9004 98c2 c0e00941 f8c707d3 2fff32
```

The embedded version string at decompressed offset `0x20714c` changes from
`m-RG949CCPA-1004.6` to `m-RG949CCPA-1004.7`. Relative to Samsung's original,
26 application bytes differ: 25 instruction bytes and the version digit.

## Container

The CCAA integrity recipe in `analysis/PATCH-DESIGN.md` reproduces every
stored field of the original CCPA image: main CRC16 `0x6834`, application
CRC32, file CRC32 at `0x2d0b30`, filename checksum `A294`, and the three fields
derived from the stream length (`0x10008`, `0x1000c`, `0x311ca`). The CCPA image
is 2,951,988 bytes, its main stream ends at `0x14eaa3`, and the used-image
endpoint at `0x10020` is `0x2d0b30`.

## Generated artifact

```text
m-RG949CCPA-1004.7[265F].bin
SHA-256: 713e04b602505ac0bb126f1484b4feae02ce696a2ddd1459ad643b67f5731424
patched application SHA-256: ad7b1a7a8cea5b652163615d929677ec9adf28311bb16dafaf5b5128d6e980c4
zlib: 1.3.1 (Python 3.12, standard zlib)
```

The rebuilt stream fits the original allocation with 1,942 bytes to spare. The
same toolchain reproduces the published CCAA 1007.3 artifact byte-for-byte
(`ceee9546…`, `[0DF6]`).

## Offline checks

`tests/test_patch_crg9_ccpa.py` and `tests/test_input_patch_ccpa.py`, with both
Samsung images present: the contributor's 14 tests pass on Python 3.12. After
integration, 15 pass on Python 3.14.8 with standard zlib 1.3.2, which also
reproduces the artifact above byte-for-byte.

- The CCPA blocks decode instruction-for-instruction like the CCAA blocks,
  with every branch target shifted by exactly +0x2C2.
- `aeon_block.py`, run with the CCPA addresses (`tests/aeon_block_ccpa.py`),
  passes all 65,536 input/previous-selector pairs: only `0x0A` changes
  (selector 2, one call to `0x26AC89`, one store); every other pair matches
  the original.
- The CCPA and CCAA candidates take the same path and store the same selector
  for every input.
- A scan of the whole original application at every byte offset for direct
  branches, jumps and calls into the two replaced ranges finds one real
  instruction, the setter's own HDMI branch to `0x26D999`. The only other match,
  at `0x26B8BD`, straddles two instructions and is not executed as a jump. CCAA
  1007.2 gives the same picture. (Added on integration, 2026-12-21.)
- Exact-input, wrong-hash, truncation, wrong-family (CCAA), overwrite, repeat
  and default-name checks mirror `test_patch_crg9.py`.

## Hardware test

1. The monitor was first updated to Samsung's official 1004.6 from 1003.2. The
   official update's progress bar started moving almost immediately.
2. **A first candidate built with zlib-ng stalled.** Python 3.14 on Windows
   uses zlib-ng (`1.3.1.zlib-ng`). The resulting
   `m-RG949CCPA-1004.7[526A].bin` (same decompressed application, different
   DEFLATE bytes) was found and accepted by the updater, but the progress bar
   stayed at 0% for more than 10 minutes. Removing the USB disk changed
   nothing. After unplugging mains power, the monitor started normally on
   1004.6 with no apparent damage.
3. The standard-zlib build `m-RG949CCPA-1004.7[265F].bin` installed normally.
   Self Diagnosis then showed `m-RG949CCPA-1004.7`.
4. From the PC on DP2, `0x60 = 0x09` switched to DP1. With DP1 displayed, the
   same PC sent `0x60 = 0x0A` over its now-inactive DP2 link, and the monitor
   switched back to DP2. (This monitor accepts input-switch commands on an
   input it is not displaying.) The PC used Windows `SetVCPFeature` (dxva2).

5. HDMI still works: `0x60 = 0x06` switched to HDMI (no source connected, so
   "No Signal"), and `0x0A` sent 6 seconds later over the inactive DP2 link
   switched back to DP2.

6. Selecting DisplayPort 1, DisplayPort 2 and HDMI from the monitor's own
   Source menu still works.

7. `0x03` stays unpredictable, as before the patch. The patch leaves its
   branch byte-identical (it jumps to the shared selection call without storing
   a selector; `aeon_block` shows the same path before and after). Observed:

   | Firmware | Situation | Result of `0x03` |
   | --- | --- | --- |
   | 1004.6 | DP1 shown, last DDC set `0x09` | brief flicker, stayed on DP1 |
   | 1004.6 | DP2 shown via Source menu, last DDC set `0x06` | switched to HDMI |
   | 1004.6 | HDMI shown (no signal) | no visible change |
   | 1004.7 | DP2 shown, last DDC set `0x0A` | no visible change |
   | 1004.7 | `0x06`, standby on HDMI, Source menu back to DP2 | brief flicker, stayed on DP2 |

   The two DP2-via-Source-menu cases differ, so `0x03` is not a usable input
   command on either firmware.

8. Reported by the same owner in issue #2 on 2026-12-07, for use with
   display-switch: reads of `0x60` over DisplayPort return `0x0A` whichever
   input is showing, and setting `0x010A` selects DP2 like `0x0A`. The setter
   loads a single input byte (`bg.lbz`), which is consistent with only the low
   byte being used. With `0x010A` for DP2 and `0x09` for DP1, switching worked
   in both directions from the DP2 PC. Individual readings were not recorded.

The patcher therefore refuses to run under zlib-ng. One stalled attempt is not
proof that zlib-ng output is always rejected, but it was the only difference
from the build that installed.
