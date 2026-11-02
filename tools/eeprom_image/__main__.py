"""Command line: build and verify one EEPROM image per board. Nothing is flashed."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from eeprom_image.image import ImageError, build
from fake_ftdi import FakeFtdiError


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eeprom_image", description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="output directory")
    parser.add_argument("--first", type=int, default=1, help="first board number (serial PA000001 = 1)")
    parser.add_argument("--count", type=int, default=1, help="number of boards")
    args = parser.parse_args(argv)
    try:
        boards = build(range(args.first, args.first + args.count), args.out)
    except (OSError, ImageError, FakeFtdiError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    for board in boards:
        print(f"{board.serial}: {board.image} (checked), flash with: ftdi_eeprom --flash-eeprom {board.config}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
