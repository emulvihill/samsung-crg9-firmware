"""Integration tests for the CCPA port; they use an independently downloaded, untracked Samsung image."""
import hashlib
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zlib


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "patch_crg9_ccpa_dp2.py"
sys.path.insert(0, str(ROOT))
import patch_crg9_ccpa_dp2 as patcher  # noqa: E402
SOURCE_SHA = "1cec199ac2ebda949fda74394628f27814ceab0d131e0be30eaae556db9e5a19"
CCAA_SHA = "8fcc3acf15f2988e2ff7ac025a23c7c7b2df69d1a6fa2c2425dc33ad28b38ec8"
PATCHED_MAIN_SHA = "ad7b1a7a8cea5b652163615d929677ec9adf28311bb16dafaf5b5128d6e980c4"
VERSION_OFFSET = 0x20714C
ORIGINAL_VERSION = b"m-RG949CCPA-1004.6\0"
MAIN_END = 0x14EAA3
FILE_CRC = 0x2D0B30
STANDARD_ZLIB = "ng" not in zlib.ZLIB_RUNTIME_VERSION.lower()


def crc_reference(data, width, polynomial):
    """Independent bit-at-a-time check, intentionally unlike the patcher table."""
    result = 0
    mask = (1 << width) - 1
    for byte in data:
        result ^= byte << (width - 8)
        for _ in range(8):
            top = result & (1 << (width - 1))
            result = ((result << 1) ^ (polynomial if top else 0)) & mask
    return result


class ZlibRuntimeTests(unittest.TestCase):
    """Needs no firmware image, so it also runs in a clean checkout."""

    def test_only_zlib_ng_runtimes_are_refused(self):
        for version in ("1.3.1.zlib-ng", "1.3.1.ZLIB-NG"):
            with self.subTest(version=version):
                with mock.patch.object(patcher.zlib, "ZLIB_RUNTIME_VERSION", version):
                    with self.assertRaisesRegex(ValueError, "zlib-ng"):
                        patcher.require_standard_zlib()
        for version in ("1.2.11", "1.3.1", "1.3.2"):
            with self.subTest(version=version):
                with mock.patch.object(patcher.zlib, "ZLIB_RUNTIME_VERSION", version):
                    patcher.require_standard_zlib()


class CcpaPatcherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(os.environ.get("CRG9_PA_FIRMWARE", ROOT / "firmware/m-RG949CCPA-1004.6[A294].bin"))
        if not path.is_file():
            raise unittest.SkipTest("Set CRG9_PA_FIRMWARE to the original Samsung CCPA 1004.6 BIN")
        cls.original = path.read_bytes()
        if hashlib.sha256(cls.original).hexdigest() != SOURCE_SHA:
            raise AssertionError("Integration fixture is not the exact Samsung original")
        cls.ccaa_path = Path(os.environ.get(
            "CRG9_FIRMWARE", path.with_name("m-RG949CCAA-1007.2[2D8D].bin")))

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.source = self.directory / "original.bin"
        self.source.write_bytes(self.original)
        self.output = self.directory / "patched.bin"

    def run_cli(self, source=None, output=None):
        return subprocess.run(
            [sys.executable, str(SCRIPT), str(source or self.source), str(output or self.output)],
            capture_output=True, text=True, timeout=60,
        )

    @unittest.skipUnless(STANDARD_ZLIB, "needs a Python with standard zlib")
    def test_exact_input_writes_only_the_intended_program_change(self):
        run = self.run_cli()
        self.assertEqual(run.returncode, 0, run.stderr)
        result = self.output.read_bytes()
        self.assertEqual(self.source.read_bytes(), self.original)
        self.assertEqual(len(result), len(self.original))
        end = struct.unpack_from("<I", result, 0x1000c)[0]
        dec = zlib.decompressobj(-15)
        main = dec.decompress(result[0x33880:end])
        self.assertTrue(dec.eof)
        self.assertEqual(len(dec.unused_data), 6)
        self.assertEqual(struct.unpack_from("<I", dec.unused_data)[0], len(main))
        self.assertEqual(hashlib.sha256(main).hexdigest(), PATCHED_MAIN_SHA)
        old = zlib.decompress(self.original[0x33880:], -15)
        changes = {i for i, (a, b) in enumerate(zip(old, main)) if a != b}
        allowed = (set(range(0x6A0CD, 0x6A0D9)) | set(range(0x6A199, 0x6A1AA)) |
                   {VERSION_OFFSET + len(ORIGINAL_VERSION) - 2})
        self.assertTrue(changes)
        self.assertLessEqual(changes, allowed)
        self.assertLessEqual(end, MAIN_END)
        self.assertEqual(struct.unpack_from("<I", result, 0x10008)[0], 0x200000 + end - 0x30080)
        self.assertEqual(struct.unpack_from("<I", result, 0x311ca)[0], end - 0x30080)
        ranges = [(0x10008, 0x10010), (0x10014, 0x10018), (0x311ca, 0x311ce),
                  (0x33880, 0x14EAA8), (FILE_CRC, FILE_CRC + 4)]
        cursor = 0
        for start, stop in ranges:
            self.assertEqual(result[cursor:start], self.original[cursor:start])
            cursor = stop
        self.assertEqual(result[cursor:], self.original[cursor:])
        pre_crc = bytearray(result[0x10000:end - 2])
        pre_crc[0x14:0x18] = bytes(4)
        self.assertEqual(crc_reference(pre_crc, 16, 0x8005), int.from_bytes(result[end - 2:end], "big"))
        self.assertEqual(crc_reference(result[0x30080:end], 32, 0x04c11db7),
                         struct.unpack_from("<I", result, 0x10014)[0])
        self.assertEqual(crc_reference(result[:FILE_CRC], 32, 0x04c11db7),
                         int.from_bytes(result[FILE_CRC:FILE_CRC + 4], "big"))

    def test_original_integrity_fields_follow_the_documented_recipe(self):
        image = self.original
        pre_crc = bytearray(image[0x10000:MAIN_END - 2])
        pre_crc[0x14:0x18] = bytes(4)
        self.assertEqual(crc_reference(pre_crc, 16, 0x8005), 0x6834)
        self.assertEqual(int.from_bytes(image[MAIN_END - 2:MAIN_END], "big"), 0x6834)
        self.assertEqual(crc_reference(image[0x30080:MAIN_END], 32, 0x04c11db7),
                         struct.unpack_from("<I", image, 0x10014)[0])
        self.assertEqual(crc_reference(image[:FILE_CRC], 32, 0x04c11db7),
                         int.from_bytes(image[FILE_CRC:FILE_CRC + 4], "big"))
        self.assertEqual(sum(image[:FILE_CRC + 4]) & 0xffff, 0xA294)
        for offset, expected in ((0x10008, 0x200000 + MAIN_END - 0x30080), (0x1000c, MAIN_END),
                                 (0x311ca, MAIN_END - 0x30080), (0x10020, FILE_CRC)):
            with self.subTest(offset=hex(offset)):
                self.assertEqual(struct.unpack_from("<I", image, offset)[0], expected)

    def test_wrong_hash_and_truncation_create_no_output(self):
        for data in (self.original[:-1], bytes(len(self.original)),
                     self.original[:500000] + bytes([self.original[500000] ^ 1]) + self.original[500001:]):
            with self.subTest(size=len(data)):
                self.source.write_bytes(data)
                run = self.run_cli()
                self.assertNotEqual(run.returncode, 0)
                self.assertIn("SHA-256", run.stderr)
                self.assertFalse(self.output.exists())

    def test_ccaa_family_is_refused_without_output(self):
        if not self.ccaa_path.is_file():
            self.skipTest("Set CRG9_FIRMWARE to the CCAA BIN from the same Samsung archive")
        wrong_family = self.ccaa_path.read_bytes()
        self.assertEqual(hashlib.sha256(wrong_family).hexdigest(), CCAA_SHA)
        self.source.write_bytes(wrong_family)
        run = self.run_cli()
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("SHA-256", run.stderr)
        self.assertFalse(self.output.exists())

    def test_patching_under_zlib_ng_is_refused(self):
        with mock.patch.object(patcher.zlib, "ZLIB_RUNTIME_VERSION", "1.3.1.zlib-ng"):
            with self.assertRaisesRegex(ValueError, "zlib-ng"):
                patcher.patch_bytes(self.original)

    def test_existing_output_and_input_path_are_not_overwritten(self):
        self.output.write_bytes(b"keep this")
        run = self.run_cli()
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(self.output.read_bytes(), b"keep this")
        run = self.run_cli(output=self.source)
        self.assertNotEqual(run.returncode, 0)
        self.assertEqual(self.source.read_bytes(), self.original)

    @unittest.skipUnless(STANDARD_ZLIB, "needs a Python with standard zlib")
    def test_repeated_runs_are_identical_on_one_runtime(self):
        one = self.run_cli()
        self.assertEqual(one.returncode, 0, one.stderr)
        other = self.directory / "second.bin"
        two = self.run_cli(output=other)
        self.assertEqual(two.returncode, 0, two.stderr)
        self.assertEqual(other.read_bytes(), self.output.read_bytes())

    @unittest.skipUnless(STANDARD_ZLIB, "needs a Python with standard zlib")
    def test_default_name_uses_the_computed_checksum(self):
        run = subprocess.run([sys.executable, str(SCRIPT), str(self.source)],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        outputs = list(self.directory.glob("m-RG949CCPA-1004.7[[]*].bin"))
        self.assertEqual(len(outputs), 1)
        checksum = sum(outputs[0].read_bytes()[:FILE_CRC + 4]) & 0xffff
        self.assertEqual(outputs[0].name, f"m-RG949CCPA-1004.7[{checksum:04X}].bin")

    @unittest.skipUnless(STANDARD_ZLIB, "needs a Python with standard zlib")
    def test_a_larger_valid_compression_stream_is_refused(self):
        original_compressor = zlib.compressobj
        def stored_blocks(*args, **kwargs):
            return original_compressor(0, zlib.DEFLATED, -15)
        with mock.patch.object(patcher.zlib, "compressobj", side_effect=stored_blocks):
            with self.assertRaisesRegex(ValueError, "does not fit"):
                patcher.patch_bytes(self.original)


if __name__ == "__main__":
    unittest.main()
