"""Input-setter checks for the CCPA 1004.6 port, mirroring test_input_patch.py."""
import os
from pathlib import Path
import sys
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import patch_crg9_ccpa_dp2 as patcher  # noqa: E402
import aeon_block as ccaa  # noqa: E402
import aeon_block_ccpa as ccpa  # noqa: E402

OLD_SEGMENT_1 = bytes.fromhex("d0 e9 f5 c6 c0 e0 09 41 f8 c7 07 d3")
NEW_SEGMENT_1 = bytes.fromhex("d0 ea 06 82 d0 e9 f5 a6 90 ca 90 02")
OLD_SEGMENT_2 = bytes.fromhex("98 c3 c0 e0 09 41 f8 c7 07 d3 e7 ff a5 cc 2f fd de")
NEW_SEGMENT_2 = bytes.fromhex("98 c3 90 04 98 c2 c0 e0 09 41 f8 c7 07 d3 2f ff 32")
SHIFT = 0x2C2
FIRMWARE = ROOT / "firmware/m-RG949CCPA-1004.6[A294].bin"
STANDARD_ZLIB = "ng" not in zlib.ZLIB_RUNTIME_VERSION.lower()


class CcpaInputBlockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = Path(os.environ.get("CRG9_PA_FIRMWARE", FIRMWARE))
        if not path.is_file():
            raise unittest.SkipTest("Set CRG9_PA_FIRMWARE to the original Samsung CCPA 1004.6 BIN")
        image = path.read_bytes()
        if patcher.sha256(image) != patcher.SOURCE_SHA256:
            raise AssertionError("Integration fixture is not the exact Samsung original")
        cls.original_blocks = ccpa.blocks_from_main(patcher.extract_main(image))
        if STANDARD_ZLIB:
            cls.candidate_blocks = ccpa.blocks_from_main(patcher.extract_main(patcher.patch_bytes(image)))

    def test_00_blocks_match_the_ccaa_blocks_except_absolute_operands(self):
        self.assertEqual(self.original_blocks, ccpa.ORIGINAL_BLOCKS)
        self.assertEqual(ccpa.ENTRY - ccaa.ENTRY, SHIFT)
        self.assertEqual(ccpa.OUTLINE_ENTRY - ccaa.OUTLINE_ENTRY, SHIFT)
        self.assertEqual(ccpa.RETURN_ADDRESS - ccaa.RETURN_ADDRESS, SHIFT)
        # Decode both families and compare instruction by instruction.
        for start in (ccaa.ENTRY, ccaa.OUTLINE_ENTRY):
            a, p = ccaa.ORIGINAL_BLOCKS[start], ccpa.ORIGINAL_BLOCKS[start + SHIFT]
            offset = 0
            while offset < len(a):
                ia = ccaa.decode_instruction(a[offset:], start + offset)
                ip = ccpa.decode_instruction(p[offset:], start + SHIFT + offset)
                self.assertEqual((ia.name, ia.size), (ip.name, ip.size))
                if ia.name in {"bt.j", "bn.j", "bn.beqi", "bn.bnei", "bg.beqi", "bg.bnei"}:
                    self.assertEqual(ia.operands[:-1], ip.operands[:-1])
                    self.assertEqual(ip.operands[-1] - ia.operands[-1], SHIFT)
                offset += ia.size

    @unittest.skipUnless(STANDARD_ZLIB, "needs a Python with standard zlib")
    def test_01_candidate_blocks_are_the_declared_replacements(self):
        primary = ccpa.ORIGINAL_BLOCKS[ccpa.ENTRY]
        start = 0x26D8CD - ccpa.ENTRY
        self.assertEqual(primary[start:start + 12], OLD_SEGMENT_1)
        expected = {
            ccpa.ENTRY: primary[:start] + NEW_SEGMENT_1 + primary[start + 12:],
            ccpa.OUTLINE_ENTRY: NEW_SEGMENT_2,
        }
        self.assertEqual(ccpa.ORIGINAL_BLOCKS[ccpa.OUTLINE_ENTRY], OLD_SEGMENT_2)
        self.assertEqual(self.candidate_blocks, expected)

    @unittest.skipUnless(STANDARD_ZLIB, "needs a Python with standard zlib")
    def test_02_dp2_fails_on_original_then_passes_on_candidate(self):
        original = ccpa.run(self.original_blocks, 0x0A, 0x7C)
        self.assertEqual((original.selection, original.calls, original.writes), (0x7C, (), ()))
        candidate = ccpa.run(self.candidate_blocks, 0x0A, 0x7C)
        self.assertEqual(candidate.selection, 2)
        self.assertEqual(candidate.calls, (ccpa.CALL_TARGET,))
        self.assertEqual(candidate.writes, ((ccpa.SELECTOR_ADDRESS, 2),))

    @unittest.skipUnless(STANDARD_ZLIB, "needs a Python with standard zlib")
    def test_03_all_non_dp2_inputs_preserve_original_behavior(self):
        comparisons = 0
        for value in range(256):
            for previous_selector in range(256):
                original = ccpa.run(self.original_blocks, value, previous_selector)
                candidate = ccpa.run(self.candidate_blocks, value, previous_selector)
                if value == 0x0A:
                    self.assertEqual(candidate.selection, 2)
                    self.assertEqual(candidate.calls, (ccpa.CALL_TARGET,))
                    self.assertEqual(candidate.writes, ((ccpa.SELECTOR_ADDRESS, 2),))
                else:
                    self.assertEqual(
                        (candidate.selection, candidate.calls, candidate.writes),
                        (original.selection, original.calls, original.writes),
                    )
                comparisons += 1
        self.assertEqual(comparisons, 256 * 256)

    @unittest.skipUnless(STANDARD_ZLIB, "needs a Python with standard zlib")
    def test_04_ccpa_and_ccaa_candidates_behave_identically(self):
        ccaa_candidate = dict(ccaa.ORIGINAL_BLOCKS)
        primary = ccaa_candidate[ccaa.ENTRY]
        start = 0x26D60B - ccaa.ENTRY
        ccaa_candidate[ccaa.ENTRY] = primary[:start] + NEW_SEGMENT_1 + primary[start + 12:]
        ccaa_candidate[ccaa.OUTLINE_ENTRY] = bytes.fromhex("98c3900498c2c0e00941f8c7fe1f2fff32")
        for value in range(256):
            for previous_selector in (0, 1, 2, 3, 0x7C, 0xFF):
                a = ccaa.run(ccaa_candidate, value, previous_selector)
                p = ccpa.run(self.candidate_blocks, value, previous_selector)
                self.assertEqual(a.selection, p.selection)
                self.assertEqual(len(a.calls), len(p.calls))
                self.assertEqual([v for _, v in a.writes], [v for _, v in p.writes])
                self.assertEqual([pc - ccaa.ENTRY for pc in a.pcs if pc != ccaa.CALL_TARGET],
                                 [pc - ccpa.ENTRY for pc in p.pcs if pc != ccpa.CALL_TARGET])


if __name__ == "__main__":
    unittest.main()
