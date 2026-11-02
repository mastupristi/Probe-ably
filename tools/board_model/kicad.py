"""Netlist export through kicad-cli, always on a temporary copy of the project.

kicad-cli may create or rewrite files in the project folder (for example .kicad_prl), so the
project directory is copied first and only the copy is touched.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

_TIMEOUT_S = 120


class KicadError(Exception):
    """kicad-cli is missing or failed."""


@contextmanager
def exported_netlist(schematic: Path) -> Iterator[Path]:
    """Yield the path of a KiCad XML netlist exported from a copy of the project."""
    if not schematic.is_file():
        raise KicadError(f"schematic {schematic} not found")
    with tempfile.TemporaryDirectory(prefix="board_model_") as tmp:
        copy = Path(tmp) / "project"
        shutil.copytree(schematic.parent, copy, ignore=shutil.ignore_patterns("*-backups", "~*.lck"))
        out = Path(tmp) / "netlist.xml"
        command = ["kicad-cli", "sch", "export", "netlist", "--format", "kicadxml", "-o", str(out), schematic.name]
        try:
            subprocess.run(command, cwd=copy, check=True, capture_output=True, text=True, timeout=_TIMEOUT_S)
        except FileNotFoundError as exc:
            raise KicadError("kicad-cli not found in PATH") from exc
        except subprocess.CalledProcessError as exc:
            raise KicadError(f"kicad-cli failed: {exc.stderr.strip() or exc.stdout.strip()}") from exc
        except subprocess.TimeoutExpired as exc:
            raise KicadError(f"kicad-cli did not finish in {_TIMEOUT_S} s") from exc
        yield out
