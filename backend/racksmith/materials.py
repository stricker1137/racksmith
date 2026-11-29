from collections import Counter, defaultdict
from dataclasses import dataclass

from .geometry import PRESETS
from .schema import Manifest, mm


EPS = 0.000001
SHEET = (mm(96), mm(48))


def cut_list(manifest: Manifest):
    groups = defaultdict(list)
    for part in manifest.parts:
        if part.material in ("lumber", "plywood"):
            groups[(part.assembly, part.material, part.group, part.cut_size)].append(part)
    return [
        {"number": items[0].id, "ids": [part.id for part in items], "description": group,
         "material": material, "quantity": len(items), "size": size, "assembly": assembly}
        for (assembly, material, group, size), items in groups.items()
    ]


@dataclass
class Board:
    feet: int
    remaining: float
    cuts: list
    kerf_loss: float = 0

    @property
    def length(self):
        return mm(12 * self.feet)

    def add(self, part, kerf):
        length = part.cut_length
        loss = min(kerf, max(0, self.remaining - length))
        self.cuts.append({"id": part.id, "description": part.description, "start": self.length - self.remaining,
                          "length": length, "kerf": loss})
        self.kerf_loss += loss
        self.remaining = max(0, self.remaining - length - loss)


def pack_boards(parts, lengths, kerf, choice):
    boards = []
    unfit = []
    for part in parts:
        length = part.cut_length
        fits = [board for board in boards if board.remaining >= length - EPS]
        if fits:
            min(fits, key=lambda board: board.remaining).add(part, kerf)
            continue
        available = [feet for feet in lengths if mm(feet * 12) >= length - EPS]
        if not available:
            unfit.append(part.id)
            continue
        feet = min(available, key=choice)
        board = Board(feet, mm(feet * 12), [])
        board.add(part, kerf)
        boards.append(board)
    return boards, unfit


def lumber_plans(manifest: Manifest):
    stock = manifest.config.stock
    lengths = sorted(set(stock.lengths))
    kerf = mm(stock.kerf)
    parts = sorted((part for part in manifest.parts if part.material == "lumber"), key=lambda part: -part.cut_length)
    prices = {length: getattr(stock.prices, f"board_{length}") for length in lengths}

    def summarize(label, boards, unfit):
        capacity = sum(board.length for board in boards)
        cut_total = sum(cut["length"] for board in boards for cut in board.cuts)
        return {
            "label": label, "count": len(boards), "length": capacity, "unfit": unfit,
            "cost": round(sum(prices[board.feet] for board in boards), 2),
            "utilization": cut_total / capacity if capacity else 0,
            "waste": (capacity - cut_total) / capacity if capacity else 0,
            "offcut": sum(board.remaining for board in boards),
            "kerf_loss": sum(board.kerf_loss for board in boards),
            "boards": [{"feet": board.feet, "length": board.length, "offcut": board.remaining, "cuts": board.cuts}
                       for board in boards],
        }

    singles = [summarize(f"{feet} ft only", *pack_boards(parts, [feet], kerf, lambda length: length)) for feet in lengths]
    if len(lengths) == 1:
        return singles[0], singles
    mixed = [
        summarize("Mixed stock", *pack_boards(parts, lengths, kerf, choose))
        for choose in (
            lambda feet: feet, lambda feet: -feet, lambda feet: (prices[feet], -feet),
            lambda feet: (prices[feet] / feet, -feet),
        )
    ]
    plans = singles + mixed
    lead, tie = ("cost", "waste") if stock.objective == "cost" else ("waste", "cost")
    order = lambda result: (len(result["unfit"]), result[lead], result[tie], result["count"])
    best = min(plans, key=order)
    return best, singles + [min(mixed, key=order)]


def nest_panels(manifest: Manifest):
    stock = manifest.config.stock
    kerf = mm(stock.kerf)
    sheets = []
    unfit = []
    parts = sorted((part for part in manifest.parts if part.material == "plywood"),
                   key=lambda part: (-(part.cut_size[0] * part.cut_size[1]), -max(part.cut_size[:2])))

    def orientations(part):
        length, width = part.cut_size[:2]
        return [(length, width)] if stock.grain_locked or length == width else [(length, width), (width, length)]

    for part in parts:
        options = orientations(part)
        matches = [
            (w * h - dx * dy, min(w - dx, h - dy), s, slot, dx, dy)
            for s, sheet in enumerate(sheets) for slot, (_, _, w, h) in enumerate(sheet["free"])
            for dx, dy in options if dx <= w + EPS and dy <= h + EPS
        ]
        if not matches:
            fits = [(dx, dy) for dx, dy in options if dx <= SHEET[0] + EPS and dy <= SHEET[1] + EPS]
            if not fits:
                unfit.append(part.id)
                continue
            sheets.append({"panels": [], "free": [(0, 0, *SHEET)]})
            dx, dy = min(fits, key=lambda size: min(SHEET[0] - size[0], SHEET[1] - size[1]))
            s, slot = len(sheets) - 1, 0
        else:
            _, _, s, slot, dx, dy = min(matches)
        sheet = sheets[s]
        x, y, w, h = sheet["free"].pop(slot)
        sheet["panels"].append({"id": part.id, "description": part.description, "x": x, "y": y,
                                "width": dx, "height": dy, "rotated": dx != part.cut_size[0]})
        across, below = w - dx - kerf, h - dy - kerf
        if across * h >= below * w:
            added = [(x + dx + kerf, y, across, h), (x, y + dy + kerf, dx, below)]
        else:
            added = [(x, y + dy + kerf, w, below), (x + dx + kerf, y, across, dy)]
        sheet["free"].extend(region for region in added if min(region[2:]) > EPS)

    total = len(sheets) * SHEET[0] * SHEET[1]
    area = sum(panel["width"] * panel["height"] for sheet in sheets for panel in sheet["panels"])
    return {"width": SHEET[0], "height": SHEET[1], "sheets": [sheet["panels"] for sheet in sheets], "unfit": unfit,
            "waste": (total - area) / total if total else 0}


def shopping_list(manifest: Manifest, lumber, plywood):
    stock = manifest.config.stock
    prices = stock.prices
    stock_counts = Counter(board["feet"] for board in lumber["boards"])
    rows = []

    def add(item, quantity, unit_price, basis=""):
        if quantity:
            rows.append({"item": item, "quantity": quantity, "unit_price": unit_price,
                         "subtotal": round(quantity * unit_price, 2), "basis": basis})

    for feet, quantity in sorted(stock_counts.items()):
        add(f"2×4 × {feet} ft", quantity, getattr(prices, f"board_{feet}"))
    add("¾ in sanded plywood · 4 × 8 ft", len(plywood["sheets"]), prices.plywood)
    framing = sum(part.material == "lumber" for part in manifest.parts)
    panels = sum(part.material == "plywood" for part in manifest.parts)
    anchors = max(2, sum(part.description == "Vertical post" for part in manifest.parts) // 2)
    add("Screws", 4 * framing + 8 * panels, prices.screw, "Planning allowance")
    add("Wall anchoring hardware", anchors, prices.anchor, "Planning allowance")
    label = PRESETS[manifest.config.preset]["label"] if manifest.config.preset != "custom" else "Custom container"
    add(label, max(0, manifest.tote_count - stock.owned_totes), prices.tote)
    return rows


def build_materials(manifest: Manifest):
    lumber, comparisons = lumber_plans(manifest)
    plywood = nest_panels(manifest)
    shopping = shopping_list(manifest, lumber, plywood)
    return {"cut_list": cut_list(manifest), "lumber": lumber, "comparisons": comparisons, "plywood": plywood,
            "shopping": shopping, "total": round(sum(item["subtotal"] for item in shopping), 2)}
