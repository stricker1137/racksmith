import os
from pathlib import Path
import subprocess

import pytest

from racksmith.geometry import build_manifest
from racksmith.schema import Config


ROOT = Path(__file__).resolve().parents[2]
FREECAD = os.getenv("RACKSMITH_FREECAD_PYTHON")
pytestmark = pytest.mark.skipif(not FREECAD, reason="Set RACKSMITH_FREECAD_PYTHON to an interpreter with FreeCAD and Part.")


@pytest.mark.parametrize("config", [Config(), Config.model_validate({
    "storage": "mixed", "quantity": 2, "depth": 50, "shelves": {"levels": 2, "width": 30},
    "bench": {"enabled": True, "height": 43, "depth": 36},
})])
def test_actual_freecad_and_step_solids_match_manifest(tmp_path, config):
    manifest = build_manifest(config)
    (tmp_path / "manifest.json").write_text(manifest.model_dump_json(), encoding="utf-8")
    for kind in ("fcstd", "step"):
        subprocess.run([FREECAD, "-P", str(ROOT / "cad-worker" / "build.py"), str(tmp_path), kind],
                       check=True, cwd=tmp_path, timeout=65)
    subprocess.run([FREECAD, "-P", str(Path(__file__).with_name("verify_freecad.py")), str(tmp_path)],
                   check=True, cwd=tmp_path, timeout=65)
