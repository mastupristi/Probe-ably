"""Systematic mutation scan: how many generated faults does the model catch?

The hand-picked variants in tests/test_mutations.py show that the model catches
the faults its author thought of. This scan generates faults mechanically, so
the kill rate does not depend on the author's guesses:

  swap    two pins of one component exchange nets (wrong pin mapping)
  open    one pin on a net of its own (missing connection)
  short   one pin moved to GND, +3V3 or VTREF (wrong net)
  dnp     one resistor or capacitor not fitted
  value   one resistor at x10 or /10
  cfg     one bit of layout_init (data or direction) or of a signal mask flipped

A mutant is "killed" when check() reports at least one FAIL (or, with
--warn-kills, a WARN) that the real design does not have. Survivors are listed
by class; each one is either equivalent (no effect on the circuit), outside
what the model represents (static logic levels and DC voltages only: no timing, edges,
ESD or LED currents), or a missing check.

Usage (from tools/):  python3 -m board_model.mutation_scan [--netlist FILE] [--only CLASS] [--list]
"""

from __future__ import annotations

import argparse
import itertools
import multiprocessing
import re
import sys
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace

from board_model.cli import DEFAULT_CFG, check, _load_netlist  # noqa: PLC2701
from board_model.netlist import Netlist, NetlistError, PinRef, mark_dnp, rewire
from board_model.ocd import CfgError, OcdError, parse_cfg
from board_model.simulate import ModelError, Severity

# Parts on the signal path or in the logic the model represents.
SIGNAL_PARTS = ("U4", "U5", "U6", "U7", "Q1", "J2", "J3")
SHORT_NETS = ("GND", "+3V3", "/VTREF")


@dataclass(frozen=True)
class Mutant:
    kind: str
    name: str
    netlist: Callable[[Netlist], Netlist] | None = None
    cfg: Callable[[str], str] | None = None


def _swap(a: PinRef, b: PinRef) -> Callable[[Netlist], Netlist]:
    def f(n: Netlist) -> Netlist:
        na, nb = n.pin_net[a], n.pin_net[b]
        return rewire(rewire(n, a, nb), b, na)
    return f


def _move(p: PinRef, net: str) -> Callable[[Netlist], Netlist]:
    return lambda n: rewire(n, p, net)


def _value(ref: str, value: str) -> Callable[[Netlist], Netlist]:
    def f(n: Netlist) -> Netlist:
        comp = replace(n.components[ref], value=value)
        return replace(n, components={**n.components, ref: comp})
    return f


_UNITS = {"": 1, "R": 1, "k": 1e3, "K": 1e3, "M": 1e6}


def _parse_ohms(v: str) -> float | None:
    m = re.fullmatch(r"(\d+)([RkKM]?)(\d*)", v)
    if not m:
        return None
    whole, unit, frac = m.groups()
    return float(f"{whole}.{frac or 0}") * _UNITS[unit]


def _fmt_ohms(x: float) -> str:
    for unit, mult in (("M", 1e6), ("k", 1e3)):
        if x >= mult:
            s = f"{x / mult:g}"
            return s.replace(".", unit) if "." in s else s + unit
    s = f"{x:g}"
    return s.replace(".", "R")  # 2.2 -> 2R2, the notation board.py parses


def _is_unconnected(net: str) -> bool:
    return net.startswith("unconnected-")


def netlist_mutants(n: Netlist) -> Iterator[Mutant]:
    for ref in SIGNAL_PARTS:
        pins = {p: net for p, net in n.pin_net.items() if p.ref == ref}
        for a, b in itertools.combinations(sorted(pins, key=lambda p: p.pin), 2):
            na, nb = pins[a], pins[b]
            if na == nb or (_is_unconnected(na) and _is_unconnected(nb)):
                continue
            yield Mutant("swap", f"{ref} pins {a.pin} ({na}) <-> {b.pin} ({nb})", _swap(a, b))
    for p, net in sorted(n.pin_net.items(), key=lambda x: (x[0].ref, x[0].pin)):
        comp = n.components.get(p.ref)
        if comp is None or comp.dnp or _is_unconnected(net) or p.ref.startswith(("#", "TP")):
            continue
        yield Mutant("open", f"{p} open (was {net})", _move(p, f"/__open_{p.ref}_{p.pin}"))
        for target in SHORT_NETS:
            if target != net:
                yield Mutant("short", f"{p} ({net}) to {target}", _move(p, target))
    for ref, comp in sorted(n.components.items()):
        if comp.dnp or not ref[0] in "RC" or not ref[1:].isdigit():
            continue
        yield Mutant("dnp", f"{ref} ({comp.value}) not fitted", lambda m, r=ref: mark_dnp(m, r))
        if ref[0] == "R":
            ohms = _parse_ohms(comp.value)
            if ohms:
                for factor in (10, 0.1):
                    v = _fmt_ohms(ohms * factor) if ohms * factor >= 1 else "0R1"
                    yield Mutant("value", f"{ref} {comp.value} -> {v}", _value(ref, v))


_HEX = re.compile(r"0x[0-9a-fA-F]+")


def cfg_mutants(cfg_text: str) -> Iterator[Mutant]:
    lines = cfg_text.splitlines()
    for i, line in enumerate(lines):
        code = line.split("#", 1)[0]
        if not code.strip().startswith(("ftdi layout_init", "ftdi layout_signal")):
            continue
        for m in _HEX.finditer(code):
            value = int(m.group(), 16)
            for bit in range(16):
                new = f"0x{value ^ (1 << bit):04x}"
                new_line = line[: m.start()] + new + line[m.end():]
                label = f"cfg line {i + 1}: {m.group()} -> {new} ({'AC' if bit >= 8 else 'AD'}BUS{bit % 8})"

                def f(text: str, i: int = i, new_line: str = new_line) -> str:
                    out = text.splitlines()
                    out[i] = new_line
                    return "\n".join(out) + "\n"
                yield Mutant("cfg", f"{label}  [{code.strip().split()[1]} {code.strip().split()[2]}]", cfg=f)


_JOB = None


def _evaluate(i: int) -> tuple[str, str]:
    netlist, cfg_text, base, warn, mutants = _JOB
    m = mutants[i]
    try:
        n = m.netlist(netlist) if m.netlist else netlist
        c = m.cfg(cfg_text) if m.cfg else cfg_text
        new = problems(n, c, warn) - base
    except (ModelError, NetlistError, OcdError, CfgError) as exc:
        return "model-error", str(exc)
    except Exception as exc:  # noqa: BLE001 - reported, never counted as caught
        return "crash", f"{type(exc).__name__}: {exc}"
    return ("killed", "") if new else ("survived", "")


def problems(netlist: Netlist, cfg_text: str, warn: bool) -> set[tuple[str, str]]:
    found = set()
    for r in check(netlist, parse_cfg(cfg_text)):
        if r.severity is Severity.FAIL or (warn and r.severity is Severity.WARN):
            found.add((r.scenario, r.message))
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="board_model.mutation_scan", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--netlist", type=_path)
    ap.add_argument("--schematic", type=_path, default=None)
    ap.add_argument("--cfg", type=_path, default=DEFAULT_CFG)
    ap.add_argument("--only", choices=("swap", "open", "short", "dnp", "value", "cfg"))
    ap.add_argument("--warn-kills", action="store_true", help="a new WARN also kills a mutant")
    ap.add_argument("--list", action="store_true", help="list every survivor")
    args = ap.parse_args(argv)
    from board_model.cli import DEFAULT_SCHEMATIC
    ns = argparse.Namespace(netlist=args.netlist, schematic=args.schematic or DEFAULT_SCHEMATIC)
    netlist = _load_netlist(ns)
    cfg_text = args.cfg.read_text(encoding="utf-8")
    base = problems(netlist, cfg_text, args.warn_kills)
    mutants = [*netlist_mutants(netlist), *cfg_mutants(cfg_text)]
    if args.only:
        mutants = [m for m in mutants if m.kind == args.only]
    global _JOB
    _JOB = (netlist, cfg_text, base, args.warn_kills, mutants)
    with multiprocessing.get_context("fork").Pool() as pool:
        outcomes = pool.map(_evaluate, range(len(mutants)), chunksize=8)
    total, killed, errors = Counter(), Counter(), Counter()
    survivors: dict[str, list[str]] = {}
    crashes: list[str] = []
    for m, (outcome, detail) in zip(mutants, outcomes):
        total[m.kind] += 1
        if outcome == "killed":
            killed[m.kind] += 1
        elif outcome == "model-error":   # the model refuses the broken board: caught
            killed[m.kind] += 1
            errors[m.kind] += 1
        elif outcome == "crash":
            crashes.append(f"{m.name}: {detail}")
        else:
            survivors.setdefault(m.kind, []).append(m.name)
    print(f"{'class':<6} {'mutants':>7} {'killed':>7} {'rate':>6}  (model errors counted as killed)")
    for k in total:
        print(f"{k:<6} {total[k]:>7} {killed[k]:>7} {killed[k] / total[k]:>6.0%}   errors: {errors[k]}")
    t, kk = sum(total.values()), sum(killed.values())
    print(f"{'all':<6} {t:>7} {kk:>7} {kk / t:>6.0%}")
    if crashes:
        print(f"\n{len(crashes)} mutants crashed the scan or the model (not counted as caught):")
        for c in crashes[:20]:
            print("  ", c)
    if args.list:
        for kind, names in survivors.items():
            print(f"\n-- survivors: {kind} ({len(names)})")
            for name in names:
                print("  ", name)
    return 0


def _path(s: str):
    from pathlib import Path
    return Path(s)


if __name__ == "__main__":
    sys.exit(main())
