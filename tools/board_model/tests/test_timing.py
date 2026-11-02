"""Timing budget: hand-checked numbers and the link with the cfg speed."""

from __future__ import annotations

import pytest

from board_model.timing import Assumptions, Sampling, budget, mpsse_frequency_at_most, speed_problem


def test_loop_at_1v8_matches_hand_calculation() -> None:
    # 4.5 + 0.825 + 0.693 + 20 + 0.825 + 0.485 + 3.4 + 0.8 + 11 ns
    b = budget(1.8, Sampling.JTAG_RISING, Assumptions())
    assert b.loop_ns == pytest.approx(42.53, abs=0.01)
    assert b.max_tck_hz == pytest.approx(0.5 / 42.53e-9, rel=1e-3)
    assert b.mpsse_tck_hz == 10e6


def test_falling_edge_sampling_doubles_the_limit() -> None:
    rising = budget(3.3, Sampling.JTAG_RISING, Assumptions())
    falling = budget(3.3, Sampling.JTAG_FALLING, Assumptions())
    assert falling.max_tck_hz == pytest.approx(2 * rising.max_tck_hz)


@pytest.mark.parametrize(("limit_hz", "step_hz"), [(30.7e6, 30e6), (15.4e6, 15e6), (9.5e6, 7.5e6), (6.9e6, 6e6)])
def test_mpsse_steps(limit_hz: float, step_hz: float) -> None:
    assert mpsse_frequency_at_most(limit_hz) == step_hz


def test_speed_check() -> None:
    assert speed_problem(5000) is None
    assert speed_problem(15000) is not None
    assert speed_problem(None) is not None
