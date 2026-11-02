"""EEPROM image tool: pure helpers, and a real build through the fake FT2232H."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from eeprom_image.image import (
    TEMPLATE,
    ImageError,
    board_config,
    build,
    check_decoded,
    parse_decoded,
    serial_number,
)

needs_tools = pytest.mark.skipif(
    shutil.which("gcc") is None or shutil.which("ftdi_eeprom") is None, reason="needs gcc and ftdi_eeprom"
)


def test_serial_number_format_and_range() -> None:
    assert serial_number(1) == "PA000001"
    with pytest.raises(ImageError):
        serial_number(0)


def test_board_config_sets_serial_and_filename() -> None:
    text = board_config(TEMPLATE.read_text(encoding="utf-8"), "PA000042", "x.bin")
    assert 'serial="PA000042"' in text and 'filename="x.bin"' in text


def test_check_decoded_reports_wrong_fields() -> None:
    expected = {
        "vendor_id": "0x0403", "product_id": "0x6010", "manufacturer": "M", "product": "P",
        "serial": "PA000001", "max_power": "300", "eeprom_type": "0x56",
        "cha_type": "UART", "cha_vcp": "false", "chb_type": "UART", "chb_vcp": "true",
    }  # fmt: skip
    fields = parse_decoded("VID:     0x0403\nPID: 0x6010\nSerial: PA000002\nChannel A has Mode UART\n")
    problems = check_decoded(fields, expected)
    assert any(p.startswith("Serial") for p in problems)
    assert not any(p.startswith("VID") for p in problems)


@needs_tools
def test_build_two_boards_and_read_them_back(tmp_path: Path) -> None:
    boards = build(range(1, 3), tmp_path)
    assert [b.serial for b in boards] == ["PA000001", "PA000002"]
    assert all(b.image.stat().st_size == 256 for b in boards)
    assert boards[0].image.read_bytes() != boards[1].image.read_bytes()


@needs_tools
def test_verify_rejects_a_corrupted_image(tmp_path: Path) -> None:
    import fake_ftdi
    from eeprom_image.image import _settings, verify

    board = build(range(7, 8), tmp_path)[0]
    data = bytearray(board.image.read_bytes())
    serial_at = data.index("PA000007".encode("utf-16-le"))
    data[serial_at + 2 * 7] = ord("9")  # PA000007 -> PA000009
    board.image.write_bytes(bytes(data))
    expected = {**_settings(TEMPLATE.read_text(encoding="utf-8")), "serial": "PA000007"}
    with fake_ftdi.library() as library, pytest.raises(ImageError):
        verify(library, board.image, expected)
