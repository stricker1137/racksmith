from itertools import combinations

import pytest

from racksmith.geometry import build_manifest
from racksmith.materials import build_materials
from racksmith.schema import Config, mm


@pytest.mark.parametrize("grain_locked", [False, True])
def test_cut_list_stock_and_sheet_conservation(grain_locked):
    config = Config.model_validate({
        "storage": "mixed", "quantity": 6, "width": 125, "depth": 60,
        "shelves": {"bays": 2, "levels": 3, "width": 30, "depth": 35},
        "stock": {"kerf": 0.125, "grain_locked": grain_locked},
    })
    manifest = build_manifest(config)
    results = build_materials(manifest)
    wood = {part.id for part in manifest.parts if part.material in ("lumber", "plywood")}
    assert {part_id for row in results["cut_list"] for part_id in row["ids"]} == wood
    assert sum(row["quantity"] for row in results["cut_list"]) == len(wood)
    boards = results["lumber"]
    assert not boards["unfit"]
    assert sum(len(board["cuts"]) for board in boards["boards"]) == sum(part.material == "lumber" for part in manifest.parts)
    for board in boards["boards"]:
        end = 0
        for cut in board["cuts"]:
            assert cut["start"] == pytest.approx(end)
            assert 0 <= cut["kerf"] <= mm(config.stock.kerf)
            end = cut["start"] + cut["length"] + cut["kerf"]
        assert end + board["offcut"] == pytest.approx(board["length"])
    assert boards["waste"] + boards["utilization"] == pytest.approx(1)
    assert min(item["cost"] for item in results["comparisons"] if not item["unfit"]) == boards["cost"]

    ply = results["plywood"]
    assert not ply["unfit"]
    assert sum(len(sheet) for sheet in ply["sheets"]) == sum(part.material == "plywood" for part in manifest.parts)
    for sheet in ply["sheets"]:
        for panel in sheet:
            assert panel["x"] >= 0 and panel["y"] >= 0
            assert panel["x"] + panel["width"] <= ply["width"] + 0.0001
            assert panel["y"] + panel["height"] <= ply["height"] + 0.0001
            assert not grain_locked or not panel["rotated"]
        for a, b in combinations(sheet, 2):
            assert any(a[axis] + a[span] + mm(config.stock.kerf) <= b[axis] + 0.0001
                       or b[axis] + b[span] + mm(config.stock.kerf) <= a[axis] + 0.0001
                       for axis, span in (("x", "width"), ("y", "height")))
    assert sum(row["quantity"] for row in results["shopping"] if row["item"].startswith("2×4")) == boards["count"]


def test_parts_too_long_are_listed_as_unplaced():
    config = Config.model_validate({"storage": "shelves", "height": 144, "shelves": {"levels": 5, "spacing": 30},
                                    "stock": {"lengths": [8]}})
    manifest = build_manifest(config)
    rows = build_materials(manifest)["lumber"]["unfit"]
    assert rows == [part.id for part in manifest.parts if part.description == "Vertical post"]
