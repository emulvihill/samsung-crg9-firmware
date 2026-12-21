"""CCPA 1004.6 counterpart of aeon_block.py.

The CCPA input-setter blocks are the CCAA blocks moved by +0x2C2. Only three
absolute operands differ: the input byte (0x4930C4 -> 0x493A54), the selector
byte (0x49FE1F -> 0x4A07D3) and the shared call target (0x26A9E6 -> 0x26AC89).
The decoder and interpreter are reused unchanged from aeon_block.py; this module
only swaps the addresses and embedded original blocks.
"""
import aeon_block as _ccaa
from aeon_block import InterpretationError, Result, decode_instruction  # noqa: F401

ENTRY = 0x26D8BE
OUTLINE_ENTRY = 0x26D999
RETURN_ADDRESS = 0x26D785
CALL_TARGET = 0x26AC89
INPUT_ADDRESS = 0x493A54
SELECTOR_ADDRESS = 0x4A07D3

ORIGINAL_BLOCKS = {
    ENTRY: bytes.fromhex(
        "c0 e0 09 21 f0 e7 3a 54 20 ec 4c d0 e6 06 82 "
        "d0 e9 f5 c6 c0 e0 09 41 f8 c7 07 d3 e7 ff a7 60 92 a8"
    ),
    OUTLINE_ENTRY: bytes.fromhex(
        "98 c3 c0 e0 09 41 f8 c7 07 d3 e7 ff a5 cc 2f fd de"
    ),
}

_BLOCK_LENGTHS = {ENTRY: 0x21, OUTLINE_ENTRY: 0x11}
RUNTIME_BASE = _ccaa.RUNTIME_BASE

_NAMES = ("ENTRY", "OUTLINE_ENTRY", "RETURN_ADDRESS", "CALL_TARGET",
          "INPUT_ADDRESS", "SELECTOR_ADDRESS", "_BLOCK_LENGTHS")


def blocks_from_main(main):
    blocks = {}
    for address, length in _BLOCK_LENGTHS.items():
        offset = address - RUNTIME_BASE
        end = offset + length
        if offset < 0 or end > len(main):
            raise InterpretationError(f"application does not contain block at 0x{address:06X}")
        blocks[address] = bytes(main[offset:end])
    return blocks


def run(blocks, value, previous_selector):
    """Run aeon_block.run with the CCPA addresses, then restore the CCAA ones."""
    saved = {name: getattr(_ccaa, name) for name in _NAMES}
    try:
        for name in _NAMES:
            setattr(_ccaa, name, globals()[name])
        return _ccaa.run(blocks, value, previous_selector)
    finally:
        for name, value_ in saved.items():
            setattr(_ccaa, name, value_)
