"""Power budget: value parsing and the limit checks."""

from __future__ import annotations

import dataclasses

import pytest

from board_model.power import FIXED_LOADS, PowerReport, _farad, problems
from board_model.simulate import Severity


@pytest.mark.parametrize(("text", "farad"), [("100nF", 100e-9), ("4.7uF", 4.7e-6), ("18pF", 18e-12), ("1uF", 1e-6)])
def test_farad(text: str, farad: float) -> None:
    assert _farad(text) == pytest.approx(farad)


GOOD = PowerReport(
    loads_typ=FIXED_LOADS,
    total_typ_ma=90.0,
    total_max_ma=220.0,
    suspend_min_ma=0.4,
    suspend_idle_ma=1.5,
    vbus_uf=4.7,
    ldo_input_uf=4.7,
    ldo_output_uf=11.0,
    declared_ma=300.0,
    ldo_tj_max_c=95.0,
    ldo_headroom_v=0.8,
    target_load_ma=0.1,
)


def test_a_compliant_report_has_no_problems() -> None:
    assert problems(GOOD) == []


@pytest.mark.parametrize(
    ("change", "severity"),
    [
        ({"vbus_uf": 12.0}, Severity.FAIL),
        ({"ldo_output_uf": 0.5}, Severity.FAIL),
        ({"total_max_ma": 320.0}, Severity.FAIL),
        ({"ldo_tj_max_c": 130.0}, Severity.FAIL),
        ({"ldo_headroom_v": -0.1}, Severity.FAIL),
        ({"ldo_input_uf": 1.0}, Severity.WARN),
        ({"total_typ_ma": 104.0}, Severity.WARN),
        ({"suspend_idle_ma": 3.0}, Severity.WARN),
    ],
)
def test_each_limit_is_checked(change: dict[str, float], severity: Severity) -> None:
    found = problems(dataclasses.replace(GOOD, **change))
    assert [s for s, _ in found] == [severity]
