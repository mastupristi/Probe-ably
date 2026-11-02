"""Command line: check the Probe-ably schematic against the OpenOCD cfg, offline."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from board_model.board import build_board
from board_model.kicad import KicadError, exported_netlist
from board_model.netlist import Netlist, NetlistError, load_kicad_xml
from board_model.ocd import AdapterConfig, CfgError, parse_cfg
from board_model.scenarios import Result, all_scenarios, run
from board_model.simulate import ModelError, Severity

_REPO = Path(__file__).resolve().parents[2]
DEFAULT_SCHEMATIC = _REPO / "Probe-ably" / "Probe-ably.kicad_sch"
DEFAULT_CFG = _REPO / "tools" / "openocd" / "probe-ably.cfg"
EXIT_FAIL, EXIT_ERROR = 1, 2


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        cfg = parse_cfg(args.cfg.read_text(encoding="utf-8"))
        netlist = _load_netlist(args)
        results = check(netlist, cfg)
    except (OSError, CfgError, NetlistError, KicadError, ModelError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    _print(results, verbose=args.verbose)
    return EXIT_FAIL if any(r.severity is Severity.FAIL for r in results) else 0


def check(netlist: Netlist, cfg: AdapterConfig) -> list[Result]:
    board = build_board(netlist)
    return [result for scenario in all_scenarios(netlist, cfg) for result in run(board, netlist, scenario)]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="board_model", description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--schematic", type=Path, default=DEFAULT_SCHEMATIC, help="KiCad schematic (exported on a temporary copy)")
    source.add_argument("--netlist", type=Path, help="KiCad XML netlist, instead of exporting one")
    parser.add_argument("--cfg", type=Path, default=DEFAULT_CFG, help="OpenOCD interface cfg")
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
