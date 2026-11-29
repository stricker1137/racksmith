"""Build Racksmith solids under FreeCAD's own Python interpreter."""

import json
import math
import sys
from pathlib import Path

import FreeCAD as App
import Part


FORMATS = {"fcstd": "racksmith.FCStd", "step": "racksmith.step"}


def build(manifest, directory, format_name):
    doc = App.newDocument("Racksmith")
    try:
        doc.Label = "Racksmith storage rack"
        metadata = doc.addObject("App::FeaturePython", "DesignConfiguration")
        metadata.Label = "Racksmith configuration"
        metadata.addProperty("App::PropertyString", "ConfigurationJSON", "Racksmith")
        metadata.ConfigurationJSON = json.dumps(manifest["config"], separators=(",", ":"))
        metadata.addProperty("App::PropertyString", "GeometrySource", "Racksmith")
        metadata.GeometrySource = "Racksmith v1 manifest"
        groups = {}
        solids = []
        rack_to_cad = App.Rotation(App.Vector(1, 0, 0), 90)
        for index, part in enumerate(manifest["parts"], 1):
            assembly = part["assembly"]
            if assembly not in groups:
                group = doc.addObject("App::DocumentObjectGroup", f"Assembly{len(groups) + 1}")
                group.Label = assembly
                groups[assembly] = group
            dx, dy, dz = part["dimensions"]
            x, y, z = part["position"]
            rx, ry, rz = part["rotation"]
            around_x = App.Rotation(App.Vector(1, 0, 0), math.degrees(rx))
            around_y = App.Rotation(App.Vector(0, 1, 0), math.degrees(ry))
            around_z = App.Rotation(App.Vector(0, 0, 1), math.degrees(rz))
            rotation = rack_to_cad.multiply(around_x.multiply(around_y.multiply(around_z)))
            solid = doc.addObject("Part::Feature", f"Member{index:04}")
            solid.Label = f'{part["id"]} | {part["description"]}'
            solid.Shape = Part.makeBox(dx, dy, dz, App.Vector(-dx / 2, -dy / 2, -dz / 2))
            solid.Placement = App.Placement(App.Vector(x, -z, y), rotation)
            for name, key in (("PartID", "id"), ("Material", "material"), ("StructuralFunction", "function")):
                solid.addProperty("App::PropertyString", name, "Racksmith")
                setattr(solid, name, part[key])
            solid.addProperty("App::PropertyLength", "CutLength", "Racksmith")
            solid.CutLength = part["cut_length"]
            groups[assembly].addObject(solid)
            solids.append(solid)
        doc.recompute()
        for item in solids:
            shape = item.Shape
            if shape.isNull() or not shape.isValid() or len(shape.Solids) != 1 or shape.Volume <= 0:
                raise ValueError(f"FreeCAD rejected the solid for {item.PartID}")
        destination = str(directory / FORMATS[format_name])
        if format_name == "step":
            Part.export(solids, destination)
        else:
            doc.saveAs(destination)
    finally:
        App.closeDocument(doc.Name)


if __name__ == "__main__":
    folder, format_name = Path(sys.argv[1]).resolve(), sys.argv[2]
    payload = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    build(payload, folder, format_name)
