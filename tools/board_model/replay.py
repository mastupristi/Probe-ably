"""Record the GPIO writes of the real OpenOCD 0.12.0 and check each state on the model.

OpenOCD runs against tools/fake_ftdi (an FT2232H stand-in loaded with LD_PRELOAD),
so its own ftdi driver decides the pin states. Two things are checked:
- every recorded state passes the always-on checks of the model;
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
from board_model.scenarios import FT_RPU_MIN_OHM, VTREF_CASES_V, Result, Scenario, pin_state_scenario
from board_model.simulate import Severity

SIO_SET_BITMODE_REQUEST = 11  # FTDI vendor request; low byte of value = output mask
_TIMEOUT_S = 60
_REPLAY = "OpenOCD replay"


class ReplayError(Exception):
    """The fake FT2232H could not be built or OpenOCD could not be run."""


@dataclass(frozen=True, slots=True)
class Session:
    name: str
    commands: tuple[str, ...]


SESSIONS = (
    Session(
        "JTAG, reset push-pull, user LED",
        (
            "transport select jtag",
            "init",
            "adapter assert srst",
            "adapter deassert srst",
            "ftdi set_signal LED_USER 1",
            "ftdi set_signal LED_USER 0",
        ),
    ),
    Session(
        "JTAG, reset open-drain",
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
        return [Recorded(s.name, tuple(parse_log(_run_openocd(cfg_path, s, library)))) for s in sessions]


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
    yield SESSIONS[0].name, "user LED on", ocd.set_named(jtag, cfg, "LED_USER", Level.HIGH)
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
