"""Command line: check the Probe-ably schematic against the OpenOCD cfg, offline."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from board_model.board import build_board
from fake_ftdi import FakeFtdiError
from board_model.kicad import KicadError, exported_netlist
from board_model.netlist import Netlist, NetlistError, load_kicad_xml
from board_model.ocd import AdapterConfig, CfgError, parse_cfg
from board_model.replay import ReplayError, prediction_results, record, replay_scenarios, transfer_scenarios
from board_model import power
from board_model.ocd import OcdError
from board_model.scenarios import Result, all_scenarios, jtag_idle_stimulus, run
from board_model.simulate import ModelError, Severity
from board_model.timing import report as timing_report
from board_model.timing import speed_problem

_REPO = Path(__file__).resolve().parents[2]
DEFAULT_SCHEMATIC = _REPO / "Probe-ably" / "Probe-ably.kicad_sch"
DEFAULT_CFG = _REPO / "tools" / "openocd" / "probe-ably.cfg"
EXIT_FAIL, EXIT_ERROR = 1, 2


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.timing:
        print(timing_report())
        return 0
    if args.power:
        try:
            netlist = _load_netlist(args)
            cfg = parse_cfg(args.cfg.read_text(encoding="utf-8"))
            print(power.text(power_report(netlist, cfg)))
        except (OSError, CfgError, NetlistError, KicadError, ModelError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return EXIT_ERROR
        return 0
    try:
        cfg = parse_cfg(args.cfg.read_text(encoding="utf-8"))
        netlist = _load_netlist(args)
        results = check(netlist, cfg)
        if args.replay_openocd:
            results += replay(netlist, cfg, args.cfg)
    except (OSError, CfgError, NetlistError, KicadError, ModelError, ReplayError, FakeFtdiError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    _print(results, verbose=args.verbose)
    return EXIT_FAIL if any(r.severity is Severity.FAIL for r in results) else 0


def check(netlist: Netlist, cfg: AdapterConfig) -> list[Result]:
    board = build_board(netlist)
    results = [result for scenario in all_scenarios(netlist, cfg) for result in run(board, netlist, scenario)]
    from board_model import rules
    problem = speed_problem(cfg.speed_khz, rules.series_ohm(netlist))
    timing = Result("TCK speed vs timing budget", Severity.FAIL if problem else None, problem or "within budget")
    found = power.problems(power_report(netlist, cfg))
    power_results = [Result("power budget and USB limits", s, m) for s, m in found] or [
        Result("power budget and USB limits", None, "within limits")
    ]
    rule_results = [Result(rules.SCENARIO, Severity.FAIL, m) for m in rules.check_connections(netlist)] or [
        Result(rules.SCENARIO, None, "all rules hold")
    ]
    mask_results = [Result(rules.CFG_SCENARIO, Severity.FAIL, m) for m in rules.check_cfg_masks(cfg, netlist)] or [
        Result(rules.CFG_SCENARIO, None, "one bit per mask, AN_129 start state")
    ]
    return [*results, timing, *power_results, *rule_results, *mask_results]


def power_report(netlist: Netlist, cfg: AdapterConfig) -> power.PowerReport:
    board = build_board(netlist)
    stimuli = []
    for scenario in all_scenarios(netlist, cfg):
        try:
            stimuli.append(scenario.stimulus())
        except OcdError:
            continue  # reported by the scenario itself
    return power.build_report(netlist, board, jtag_idle_stimulus(netlist, cfg), stimuli)


def replay(netlist: Netlist, cfg: AdapterConfig, cfg_path: Path) -> list[Result]:
    """Check every GPIO state recorded from the real OpenOCD (tools/fake_ftdi)."""
    recordings = record(cfg_path)
    board = build_board(netlist)
    scenarios = replay_scenarios(netlist, recordings) + transfer_scenarios(netlist, recordings)
    results = [r for s in scenarios for r in run(board, netlist, s)]
    return results + prediction_results(cfg, recordings)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="board_model", description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--schematic", type=Path, default=DEFAULT_SCHEMATIC, help="KiCad schematic (exported on a temporary copy)")
    source.add_argument("--netlist", type=Path, help="KiCad XML netlist, instead of exporting one")
    parser.add_argument("--cfg", type=Path, default=DEFAULT_CFG, help="OpenOCD interface cfg")
    parser.add_argument(
        "--replay-openocd",
        action="store_true",
        help="also run OpenOCD against a fake FT2232H and check every recorded pin state (needs gcc, openocd)",
    )
    parser.add_argument("--power", action="store_true", help="print the power budget and exit")
    parser.add_argument("--timing", action="store_true", help="print the TCK timing budget table and exit")
    parser.add_argument("-v", "--verbose", action="store_true", help="also list passing scenarios")
    return parser


def _load_netlist(args: argparse.Namespace) -> Netlist:
    if args.netlist is not None:
        return load_kicad_xml(args.netlist)
    with exported_netlist(args.schematic) as path:
        return load_kicad_xml(path)


def _print(results: list[Result], *, verbose: bool) -> None:
    scenarios: dict[str, list[Result]] = {}
    for r in results:
        scenarios.setdefault(r.scenario, []).append(r)
    for name, items in scenarios.items():
        problems = [(r.severity, r.message) for r in items if r.severity is not None]
        if not problems and verbose:
            print(f"PASS  {name}")
        for severity, message in problems:
            print(f"{severity.value}  {name}: {message}")
    counts = {s: sum(1 for items in scenarios.values() if any(r.severity is s for r in items)) for s in Severity}
    passed = sum(1 for items in scenarios.values() if all(r.severity is None for r in items))
    print(f"\n{len(scenarios)} scenarios: {passed} pass, {counts[Severity.WARN]} with warnings, {counts[Severity.FAIL]} failing")
