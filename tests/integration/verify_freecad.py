import json
import math
from pathlib import Path
import sys

import FreeCAD
import Part


folder = Path(sys.argv[1])
manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
doc = FreeCAD.openDocument(str(folder / "racksmith.FCStd"))
assert json.loads(doc.DesignConfiguration.ConfigurationJSON) == manifest["config"]
by_id = {obj.PartID: obj for obj in doc.Objects if hasattr(obj, "PartID")}
assert set(by_id) == {part["id"] for part in manifest["parts"]}
for part in manifest["parts"]:
    obj = by_id[part["id"]]
    assert obj.Shape.isValid() and len(obj.Shape.Solids) == 1
    assert math.isclose(obj.Shape.Volume, math.prod(part["dimensions"]), rel_tol=1e-8)
    x, y, z = part["position"]
    center = obj.Shape.CenterOfMass
    assert (center - FreeCAD.Vector(x, -z, y)).Length < 0.0001
    assert obj.InList[0].Label == part["assembly"]
    assert math.isclose(obj.Placement.Rotation.multVec(FreeCAD.Vector(1, 0, 0)).z,
                        math.sin(part["rotation"][2]), abs_tol=1e-8)
FreeCAD.closeDocument(doc.Name)
step = Part.read(str(folder / "racksmith.step"))
assert step.isValid() and len(step.Solids) == len(manifest["parts"])
expected = sorted(math.prod(part["dimensions"]) for part in manifest["parts"])
actual = sorted(solid.Volume for solid in step.Solids)
assert all(math.isclose(a, b, rel_tol=1e-8) for a, b in zip(actual, expected))
width, height, depth = manifest["dimensions"]
box = step.BoundBox
assert all(abs(a - b) < 0.001 for a, b in zip((box.XLength, box.ZLength, box.YLength), (width, height, depth)))
