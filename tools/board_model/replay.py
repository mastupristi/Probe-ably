"""Record the GPIO writes of the real OpenOCD 0.12.0 and check each state on the model.

OpenOCD runs against tools/fake_ftdi (an FT2232H stand-in loaded with LD_PRELOAD),
so its own ftdi driver decides the pin states. Three things are checked:
- every recorded state passes the always-on checks of the model;
- every clocked transfer happens in a state where its path is open (data out reaches
  TDI or SWDIO, data in comes back from TDO or SWDIO, TMS reaches pin 2);
- the states that ocd.py predicts from its copy of ftdi.c do occur in the recording.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import fake_ftdi
from board_model import ocd
from board_model.netlist import Netlist
from board_model.ocd import AdapterConfig, Gpio, Level, SrstType
from board_model.scenarios import (
    FT_RPU_MIN_OHM,
    SWCLK_TCK,
    SWDIO_TMS,
    SWO_TDO,
    TCK,
    TDI,
    TDI_DO,
    TDO_DI,
    TMS,
    VTREF_CASES_V,
    Check,
    FtEnd,
    Result,
    Scenario,
    TargetEnd,
    follows,
    not_driven,
    pin_state_scenario,
)
from board_model.simulate import Severity

SIO_SET_BITMODE_REQUEST = 11  # FTDI vendor request; low byte of value = output mask
_TIMEOUT_S = 60
_REPLAY = "OpenOCD replay"


class ReplayError(Exception):
    """The fake FT2232H could not be built or OpenOCD could not be run."""


SHIFT_DATA_OUT, SHIFT_DATA_IN, SHIFT_TMS = 1, 2, 4  # flags logged by fake_ftdi.c


@dataclass(frozen=True, slots=True)
class Session:
    name: str
    swd: bool
    commands: tuple[str, ...]


SESSIONS = (
    Session(
        "JTAG, reset push-pull, user LEDs",
        False,
        (
            "transport select jtag",
            "init",
            "adapter assert srst",
            "adapter deassert srst",
            "ftdi set_signal LED_USER1 1",
            "ftdi set_signal LED_USER1 0",
            "ftdi set_signal LED_USER2 1",
            "ftdi set_signal LED_USER2 0",
        ),
    ),
    Session(
        "JTAG, reset open-drain",
        False,
        (
            "transport select jtag",
            "reset_config srst_only srst_open_drain",
            "init",
            "adapter assert srst",
            "adapter deassert srst",
        ),
    ),
    Session(
        "SWD",
        True,
        (
            "transport select swd",
            "swd newdap chip cpu -enable",
            "dap create chip.dap -chain-position chip.cpu",
            "init",
        ),
    ),
)


@dataclass(frozen=True, slots=True)
class Recorded:
    session: str
    states: tuple[Gpio, ...]  # in order, consecutive duplicates removed
    transfers: frozenset[tuple[Gpio, int]] = frozenset()  # (state in effect, shift flags)


def parse_transfers(text: str) -> frozenset[tuple[Gpio, int]]:
    """Distinct (GPIO state, shift flags) pairs: each clocked transfer with the pins it ran on."""
    state = Gpio(0, 0)
    pairs = set()
    for line in text.splitlines():
        words = line.split()
        if words[:1] == ["gpio"]:
            state = Gpio(int(words[1], 16), int(words[2], 16))
        elif words[:1] == ["shift"]:
            pairs.add((state, int(words[2])))
    return frozenset(pairs)


def parse_log(text: str) -> list[Gpio]:
    """GPIO states from a fake_ftdi log, starting with the state set by the bitmode request.

    After SET_BITMODE(MPSSE) the pins in its mask are outputs whose level is not
    known; they are reported low here and as high by bitmode_variants().
    """
    states: list[Gpio] = []
    for line in text.splitlines():
        words = line.split()
        if words[:2] == ["control", str(SIO_SET_BITMODE_REQUEST)]:
            mask = int(words[2], 16) & 0xFF
            states.append(Gpio(0, mask))
        elif words[:1] == ["gpio"]:
            states.append(Gpio(int(words[1], 16), int(words[2], 16)))
    return [s for i, s in enumerate(states) if i == 0 or s != states[i - 1]]


def bitmode_variants(state: Gpio) -> list[Gpio]:
    """The bitmode state with its outputs low and high (latch level unknown)."""
    return [state, Gpio(state.direction, state.direction)]


def record(cfg_path: Path, sessions: tuple[Session, ...] = SESSIONS) -> list[Recorded]:
    with fake_ftdi.library() as library:
        recordings = []
        for session in sessions:
            log = _run_openocd(cfg_path, session, library)
            recordings.append(Recorded(session.name, tuple(parse_log(log)), parse_transfers(log)))
        return recordings


def replay_scenarios(netlist: Netlist, recordings: list[Recorded]) -> list[Scenario]:
    scenarios = []
    for rec in recordings:
        first_index = {state: i for i, state in reversed(list(enumerate(rec.states)))}
        for state, index in sorted(first_index.items(), key=lambda item: item[1]):
            variants = bitmode_variants(state) if index == 0 else [state]
            for gpio in variants:
                for vtref in VTREF_CASES_V:
                    for pullup in (None, FT_RPU_MIN_OHM):
                        name = (
                            f"{_REPLAY}, {rec.session}, state {index} "
                            f"(out 0x{gpio.output:04x}, dir 0x{gpio.direction:04x}), VTref {vtref} V, "
                            f"{'no FT pull-up' if pullup is None else 'FT pull-up 40k'}"
                        )
                        scenarios.append(
                            pin_state_scenario(netlist, name, gpio, vtref=vtref, input_pullup_ohm=pullup)
                        )
    return scenarios


def transfer_scenarios(netlist: Netlist, recordings: list[Recorded]) -> list[Scenario]:
    """Each recorded transfer, checked for an open path in the state it ran in."""
    swd = {s.name: s.swd for s in SESSIONS}
    scenarios = []
    for rec in recordings:
        for gpio, flags in sorted(rec.transfers, key=lambda p: (p[0].output, p[0].direction, p[1])):
            checks = _transfer_checks(flags, swd=swd[rec.session])
            for vtref in VTREF_CASES_V:
                name = (
                    f"{_REPLAY} transfer, {rec.session}, {_describe_shift(flags)} "
                    f"(out 0x{gpio.output:04x}, dir 0x{gpio.direction:04x}), VTref {vtref} V"
                )
                scenarios.append(
                    pin_state_scenario(netlist, name, gpio, vtref=vtref, input_pullup_ohm=None, checks=checks)
                )
    return scenarios


def _transfer_checks(flags: int, *, swd: bool) -> tuple[Check, ...]:
    data_pin = SWDIO_TMS if swd else TDI
    return_pin = SWDIO_TMS if swd else SWO_TDO
    checks: list[Check] = [follows(FtEnd(TCK), TargetEnd(SWCLK_TCK))]
    if flags & SHIFT_DATA_OUT:
        checks.append(follows(FtEnd(TDI_DO), TargetEnd(data_pin)))
    if flags & SHIFT_DATA_IN:
        checks.append(follows(TargetEnd(return_pin), FtEnd(TDO_DI)))
        if swd and not flags & SHIFT_DATA_OUT:
            checks.append(not_driven(SWDIO_TMS))
    if flags & SHIFT_TMS:
        checks.append(_tms_not_in_swd if swd else follows(FtEnd(TMS), TargetEnd(SWDIO_TMS)))
    return tuple(checks)


def _tms_not_in_swd(_ctx: object) -> list[str]:
    return ["TMS shift command in an SWD session"]


def _describe_shift(flags: int) -> str:
    parts = [n for bit, n in ((SHIFT_TMS, "TMS out"), (SHIFT_DATA_OUT, "data out"), (SHIFT_DATA_IN, "data in")) if flags & bit]
    return " + ".join(parts) or "clock only"


def prediction_results(cfg: AdapterConfig, recordings: list[Recorded]) -> list[Result]:
    """States predicted by ocd.py must appear in the recording (activity LED bit ignored)."""
    led = cfg.signals.get("LED")
    ignore = led.data_mask if led else 0
    recorded = {r.session: {_masked(s, ignore) for s in r.states} for r in recordings}
    results = []
    for session, name, predicted in _predictions(cfg):
        found = _masked(predicted, ignore) in recorded.get(session, set())
        message = f"predicted {name} (out 0x{predicted.output:04x}, dir 0x{predicted.direction:04x})"
        severity = None if found else Severity.FAIL
        results.append(Result(f"{_REPLAY}, {session}", severity, message + ("" if found else " not recorded")))
    return results


def _predictions(cfg: AdapterConfig) -> Iterator[tuple[str, str, Gpio]]:
    jtag = ocd.initial_gpio(cfg, swd=False)
    yield SESSIONS[0].name, "JTAG after init", jtag
    yield SESSIONS[0].name, "reset asserted", ocd.reset(jtag, cfg, asserted=True)
    yield SESSIONS[0].name, "user LED 1 on", ocd.set_named(jtag, cfg, "LED_USER1", Level.HIGH)
    yield SESSIONS[0].name, "user LED 2 on", ocd.set_named(jtag, cfg, "LED_USER2", Level.HIGH)
    open_drain = ocd.with_srst_type(cfg, SrstType.OPEN_DRAIN)
    asserted = ocd.reset(jtag, open_drain, asserted=True)
    yield SESSIONS[1].name, "reset released, open-drain", ocd.reset(asserted, open_drain, asserted=False)
    swd = ocd.initial_gpio(cfg, swd=True)
    yield SESSIONS[2].name, "SWD after init", swd
    yield SESSIONS[2].name, "SWDIO write enabled", ocd.swdio_enable(swd, cfg, enable=True)


def _masked(gpio: Gpio, mask: int) -> tuple[int, int]:
    return gpio.output & ~mask, gpio.direction


def _run_openocd(cfg_path: Path, session: Session, library: Path) -> str:
    with tempfile.TemporaryDirectory(prefix="fake_ftdi_log_") as tmp:
        log = Path(tmp) / "gpio.log"
        command = ["openocd", "-f", str(cfg_path)]
        for c in (*session.commands, "shutdown"):
            command += ["-c", c]
        env = {**os.environ, "LD_PRELOAD": str(library), "FAKE_FTDI_LOG": str(log)}
        # No target answers, so OpenOCD may end with an error after init: only the log matters.
        stderr = _run(command, f"OpenOCD session {session.name!r}", check=False, env=env)
        if not log.is_file():
            raise ReplayError(f"OpenOCD session {session.name!r} did not open the fake FT2232H: {stderr[-500:]}")
        return log.read_text(encoding="utf-8")


def _run(command: list[str], what: str, *, check: bool, env: dict[str, str] | None = None) -> str:
    """Run a command, return its stderr; raise ReplayError if it cannot run (or fails, with check)."""
    try:
        done = subprocess.run(command, check=check, capture_output=True, text=True, timeout=_TIMEOUT_S, env=env)
    except FileNotFoundError as exc:
        raise ReplayError(f"{what}: {command[0]} not found") from exc
    except subprocess.CalledProcessError as exc:
        raise ReplayError(f"{what} failed: {exc.stderr.strip()[-500:]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ReplayError(f"{what} did not finish in {_TIMEOUT_S} s") from exc
    return done.stderr
