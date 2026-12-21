# Samsung CRG9 DP2 patcher

Experimental patcher for Samsung's **m-RG949CCAA-1007.2**. For monitors running
**m-RG949CCPA-1004.6**, see [CCPA monitors](#ccpa-monitors-m-rg949ccpa-10046).

The CRG9 (CCAA) monitor which I purchased lacks the ability to switch to DisplayPort 2 via DDC, although HDMI and DP1 work fine. This is due to a missing branch in the switching function's mappings from port id -> output.

It produces a local
modified firmware file identified as **1007.3**, and adds DDC/CI input value
`0x0A` for DisplayPort 2, preserving `0x09` for DP1, `0x06` for HDMI, and the
existing behavior of other values. The 1007.3 candidate has installed
successfully on one LC49RG90SSNXZA monitor, and DDC/CI switching to DP2 was
confirmed. The 1007.3 label identifies this modified candidate; it is not a
Samsung release.

The patcher checks the complete original file's SHA-256 before changing anything.
It uses Python's standard library, writes a separate file, and refuses to
overwrite an existing file. It neither downloads nor flashes firmware.

## Required original

```text
m-RG949CCAA-1007.2[2D8D].bin
3145728 bytes
SHA-256: 8fcc3acf15f2988e2ff7ac025a23c7c7b2df69d1a6fa2c2425dc33ad28b38ec8
```

Download Samsung's archive and extract that BIN. The CCPA image in the same
archive is a different input and will be refused; it has its own patcher (see
[CCPA monitors](#ccpa-monitors-m-rg949ccpa-10046)).

```text
https://org.downloadcenter.samsung.com/downloadfile/ContentsFile.aspx?CDSite=US&CttFileID=7978758&CDCttType=FM&ModelType=C&ModelName=LC49RG90SSNXZA&VPath=FM/202302/20230209154454647/CRG9_firmware.zip
```

## Run

```sh
python3 patch_crg9_dp2.py '/path/to/m-RG949CCAA-1007.2[2D8D].bin'
```

The new BIN appears beside the input with its recalculated checksum in the
filename. An optional second argument selects a new output path. Keep the
printed **Samsung filename** if preparing a firmware USB drive: Samsung's
documented naming rule does not include an extra `-dp2` suffix.

The script prints the output SHA-256 and labels it as a candidate. With the
runtime used for this investigation, the output is:

```text
m-RG949CCAA-1007.3[0DF6].bin
SHA-256: ceee9546f260472af1fc73a086902ed8711ac65c9dcf3806aa639e6c00109472
```

Use a Python whose `zlib` is standard zlib, such as 3.12 or 3.13. Python 3.14 on
Windows uses zlib-ng: its output does not fit this image and is not known to
install, so the script refuses to run there.

Compressed bytes can differ between zlib runtimes. Every successful result must
inflate to this exact patched application SHA-256:

```text
fafa1d58d8b2317f53ae172ea717d8a7fba911491d6071b632d7a019b03ea69f
```

The tool refuses a compressed result larger than the original allocation.
Publication is atomic on filesystems with hard links; FAT and similar filesystems
use exclusive file creation and remove the new file if a write reports failure.

## Change and verification

The DP2 fix changes 25 application bytes within two replacement ranges totaling
29 bytes. One additional byte changes the embedded version from 1007.2 to
1007.3, matching the filename. The script recompresses the application and
updates the affected length fields, main CRC16, application CRC32, file CRC32,
and filename checksum. All
resource positions and contents remain unchanged.

## Install on a USB drive

Copy only the generated Samsung-named BIN to the root of an MBR/FAT32 USB drive.
Connect it to the monitor's USB port 1, then follow Samsung's firmware-update
procedure for the CRG9. Do not interrupt power while the update is running.
This repository does not automate installation.

```text
https://org.downloadcenter.samsung.com/downloadfile/ContentsFile.aspx?CDSite=UNI_BD&OriginYN=N&ModelType=N&ModelName=C49RG90SSW&CttFileID=8287226&CDCttType=UM&VPath=UM%2F202108%2F20210824162657906%2FBN46-00901B-Eng.pdf
```

This experimental patch is provided without warranty; see `LICENSE`. Running
the script or flashing modified firmware may damage your monitor. The original
and modified full firmware images are not distributed in this repository.

## CCPA monitors (m-RG949CCPA-1004.6)

Some CRG9 units run the CCPA firmware family instead of CCAA, even with the
same model code (the CCPA test unit is also an LC49RG90SSNXZA, label version
CA03, made June 2022). Check **System → Self Diagnosis** for the software
version before choosing a patcher. The same Samsung archive
contains `m-RG949CCPA-1004.6[A294].bin`, and `patch_crg9_ccpa_dp2.py` adds the
same DP2 case to it, producing an image identified as **1004.7**:

```text
m-RG949CCPA-1004.6[A294].bin
2951988 bytes
SHA-256: 1cec199ac2ebda949fda74394628f27814ceab0d131e0be30eaae556db9e5a19
```

```sh
python3 patch_crg9_ccpa_dp2.py '/path/to/m-RG949CCPA-1004.6[A294].bin'
```

Use a Python whose `zlib` is standard zlib, such as 3.12 or 3.13. Python 3.14
on Windows uses zlib-ng, and a zlib-ng build stalled the monitor's updater at
0%, so the script refuses to run there. With Python 3.12 and zlib 1.3.1 the
output is:

```text
m-RG949CCPA-1004.7[265F].bin
SHA-256: 713e04b602505ac0bb126f1484b4feae02ce696a2ddd1459ad643b67f5731424
```

The 1004.7 candidate installed on one CCPA monitor, and VCP `0x60` value `0x0A`
then selected DP2. See `docs/VALIDATION-CCPA-1004.7.md`. Do not install a CCAA
image on a CCPA monitor, or the reverse.

Do not interrupt power once the progress bar has moved. The stalled zlib-ng
build stayed at 0% for more than 10 minutes; after mains power was removed, that
one monitor started normally on 1004.6. That is a single observation, not a
guarantee that cutting power is safe.

## Automating with display-switch

[display-switch](https://github.com/haimgel/display-switch) changes the input
when a USB switch moves a device between PCs. It skips the command when the
monitor already reports the requested input. On the CCPA test monitor, reads of
VCP `0x60` over DisplayPort always returned `0x0A`, whichever input was showing,
so `on_usb_connect = 0x0A` never switched back to DP2.

Set `0x010A` instead. The monitor uses only the low byte (`0x0A`), while
display-switch sees a value that differs from the reported one and always sends
it:

```ini
usb_device = "046D:C52B"
; DP2 (this PC)
on_usb_connect = 0x010A
; DP1 (the other PC)
on_usb_disconnect = 0x09
```

Replace `usb_device` with your own device's ID. On 1004.7 this worked in both
directions from the DP2 PC alone, because the monitor accepts input commands on
an input it is not showing. It has not been tested on CCAA 1007.3.

## License and trademarks

The patcher and repository documentation are available under the MIT License;
see `LICENSE`. Samsung and DisplayPort are trademarks of their respective
owners. This project is independent and is not affiliated with or endorsed by
Samsung.
