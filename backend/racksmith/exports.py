import csv
from fractions import Fraction
from io import StringIO

from .schema import MM_PER_INCH


def fraction(length: float) -> str:
    sixteenths = round(length / MM_PER_INCH * 16)
    whole, remainder = divmod(sixteenths, 16)
    if remainder:
        suffix = str(Fraction(remainder, 16))
        return f"{whole} {suffix}" if whole else suffix
    return str(whole)


def csv_document(kind, materials):
    stream = StringIO()
    writer = csv.writer(stream)
    if kind == "cut-list":
        writer.writerow(["Part number", "Part IDs", "Description", "Material", "Quantity", "Length (in)", "Width (in)", "Thickness (in)", "Assembly"])
        for row in materials["cut_list"]:
            writer.writerow([row["number"], " ".join(row["ids"]), row["description"], row["material"], row["quantity"],
                             *(fraction(size) for size in row["size"]), row["assembly"]])
    elif kind == "shopping":
        writer.writerow(["Item", "Quantity", "Unit price", "Subtotal", "Basis"])
        for row in materials["shopping"]:
            writer.writerow([row["item"], row["quantity"], row["unit_price"], row["subtotal"], row["basis"]])
        writer.writerow(["Estimated total", "", "", materials["total"]])
    elif kind == "lumber":
        writer.writerow(["Board", "Stock (ft)", "Part ID", "Description", "Start (mm)", "Length (mm)", "Length (in)", "Kerf (mm)", "Board offcut (mm)"])
        for index, board in enumerate(materials["lumber"]["boards"], 1):
            for cut in board["cuts"]:
                writer.writerow([index, board["feet"], cut["id"], cut["description"], round(cut["start"], 6),
                                 round(cut["length"], 6), fraction(cut["length"]), round(cut["kerf"], 6), round(board["offcut"], 6)])
        for part in materials["lumber"]["unfit"]:
            writer.writerow(["Unplaced", "", part])
    elif kind == "plywood":
        writer.writerow(["Sheet", "Part ID", "Description", "X (mm)", "Y (mm)", "Width (mm)", "Height (mm)", "Rotated"])
        for index, sheet in enumerate(materials["plywood"]["sheets"], 1):
            for p in sheet:
                writer.writerow([index, p["id"], p["description"], round(p["x"], 6), round(p["y"], 6),
                                 round(p["width"], 6), round(p["height"], 6), "yes" if p["rotated"] else "no"])
        for part in materials["plywood"]["unfit"]:
            writer.writerow(["Unplaced", part])
    return stream.getvalue()
