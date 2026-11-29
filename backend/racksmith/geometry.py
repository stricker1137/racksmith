import json
from dataclasses import dataclass
from itertools import pairwise
from math import atan2, ceil, hypot
from pathlib import Path

from .schema import BENCH_DEPTH_RANGE, BENCH_HEIGHT_RANGE, LUMBER_THICKNESS_IN, MM_PER_INCH, Bench, Config, Manifest, Part, Tote, mm


PRESETS = json.loads(Path(__file__).with_name("totes.json").read_text(encoding="utf-8"))
T, W, P = mm(LUMBER_THICKNESS_IN), mm(3.5), mm(0.75)
HEADROOM = mm(1)
TOLERANCE = 0.00001


class DesignError(ValueError):
    pass


@dataclass(frozen=True)
class Fit:
    tote: Tote
    across: float
    along: float
    body_across: float
    body_along: float
    lip_across: float
    lip_along: float
    gap: float
    bearing: float

    @property
    def bay_width(self):
        return self.gap + 2 * T

    @property
    def pitch(self):
        return max(mm(self.tote.height) + HEADROOM, W + mm(self.tote.lid_height + 0.25))

    @property
    def first_base(self):
        return W + max(0, W - mm(self.tote.height - self.tote.lid_height))


def tote_for(config: Config) -> Tote:
    if config.tote is not None:
        return config.tote
    return Tote.model_validate({key: PRESETS[config.preset][key] for key in Tote.model_fields})


def measure_fit(config: Config) -> Fit:
    tote = tote_for(config)
    keys = ("width", "depth") if config.orientation == "short" else ("depth", "width")
    across, along = (mm(getattr(tote, key)) for key in keys)
    body_across, body_along = (mm(getattr(tote, f"body_{key}")) for key in keys)
    lip_across, lip_along = (mm(getattr(tote, f"lip_{key}")) for key in keys)
    gap = mm(config.gap_override) if config.gap_override is not None else body_across + mm(tote.clearance)
    if gap < body_across - TOLERANCE:
        raise DesignError("The runner gap is narrower than the tote body. Increase the gap or remeasure the tote.")
    if gap >= lip_across:
        raise DesignError("The tote lip cannot span the runner opening. Reduce the gap or verify the support span.")
    if across + mm(0.125) > gap + 2 * T:
        raise DesignError("The lid is too wide for the bay at this gap. Check the overall width and lip measurements.")
    return Fit(tote, across, along, body_across, body_along, lip_across, lip_along, gap, (lip_across - gap) / 2)


def layout(config: Config, fit: Fit | None, shelf_bays: int, frame_limit: float, width_limit: float):
    shelf_pitch = mm(config.shelves.width) + T
    shelf_total = shelf_bays * shelf_pitch
    shelf_min = W + P + (config.shelves.levels - 1) * mm(config.shelves.spacing) + HEADROOM + W if shelf_bays else 0
    if shelf_total + T > width_limit + TOLERANCE:
        raise DesignError("The shelf bays exceed the available width.")
    if shelf_min > frame_limit + TOLERANCE:
        raise DesignError("The shelf levels and spacing exceed the available height or workbench height.")
    if fit is None:
        return 0, 0, shelf_min
    if config.layout == "manual":
        sizes = [(config.rows, config.columns)]
        if config.rows * config.columns < config.quantity:
            raise DesignError("The manual rows and columns have fewer slots than the requested tote quantity.")
    else:
        sizes = [(r, c) for r in range(1, 13) for c in range(1, 17)
                 if config.quantity <= r * c <= 120 or config.layout == "capacity" and r * c <= 120]
    candidates = []
    for rows, columns in sizes:
        width = shelf_total + T + columns * (fit.bay_width + T)
        height = max(shelf_min, fit.first_base + W + rows * fit.pitch)
        if width <= width_limit + TOLERANCE and height <= frame_limit + TOLERANCE:
            candidates.append((rows, columns, height, width))
    if not candidates:
        raise DesignError("No layout fits this space. Increase the width or height, reduce the tote quantity, or change orientation.")
    def score(candidate):
        rows, cols, height, width = candidate
        empty = rows * cols - config.quantity
        priorities = {
            "capacity": (-rows * cols, height * width),
            "compact": (height * width, empty),
            "low": (height, width),
            "auto": (empty, max(width, height) / min(width, height), height * width),
        }
        return priorities.get(config.layout, (0, 0))
    rows, columns, height, _ = min(candidates, key=score)
    return rows, columns, height


def storage_requirements(config: Config):
    if config.preset != "custom" and config.preset not in PRESETS:
        raise DesignError("This tote preset is unavailable. Choose another preset or enter custom measurements.")
    fit = measure_fit(config) if config.storage != "shelves" else None
    shelf_bays = config.shelves.bays if config.storage != "totes" else 0
    shelf_depth = 0
    if shelf_bays:
        if fit is None:
            shelf_depth = mm(config.shelves.depth)
        else:
            override = config.shelves.mixed_depth
            shelf_depth = fit.along if override is None else min(fit.along, mm(override))
    depth = max(fit.along + HEADROOM if fit else 0, shelf_depth, 2 * W + T)
    return fit, shelf_bays, shelf_depth, depth


def rear_overhang(overhang: float) -> float:
    return max(T, overhang)


def fit_workbench(config: Config, lower: bool = False) -> Manifest:
    """Fit a top using the same stock dimensions and layout solver as the rack."""
    fit, shelf_bays, _, storage_depth = storage_requirements(config)
    requested = config.bench
    if lower and fit is not None:
        config = config.model_copy(update={"layout": "capacity"})
    probe = config
    if config.layout != "manual":
        quantity = 1 if config.layout == "capacity" else config.quantity
        probe = config.model_copy(update={"layout": "low", "quantity": quantity})
    minimum_height, maximum_height = map(mm, BENCH_HEIGHT_RANGE)
    minimum_depth, maximum_depth = map(mm, BENCH_DEPTH_RANGE)
    height_limit = min(mm(config.height), mm(42) if lower else maximum_height)
    height_target = mm(36 if lower else requested.height)
    if height_limit < minimum_height:
        raise DesignError("Increase the available height to fit a workbench at least 18 in high.")

    def fitted_inches(target, lower_bound, upper_bound):
        if target < lower_bound:
            sixteenths = ceil((lower_bound - TOLERANCE) * 16 / MM_PER_INCH)
            target = sixteenths * MM_PER_INCH / 16
        return round(min(target, upper_bound) / MM_PER_INCH, 7)

    choices = []
    layout_error = None
    for offset in dict.fromkeys((requested.overhang, 0.0)):
        overhang = mm(offset)
        depth_limit = min(maximum_depth, mm(config.depth))
        depth_needed = max(minimum_depth, storage_depth + overhang + rear_overhang(overhang))
        if depth_needed > depth_limit + TOLERANCE:
            continue
        try:
            _, _, frame_height = layout(probe, fit, shelf_bays, height_limit - P, mm(config.width) - 2 * overhang)
        except DesignError as error:
            layout_error = error
            continue
        height = fitted_inches(height_target, max(frame_height + P, minimum_height), height_limit)
        depth = fitted_inches(mm(requested.depth), depth_needed, depth_limit)
        bench = Bench(enabled=True, height=height, depth=depth, overhang=offset)
        fitted = config.model_copy(update={"bench": bench})
        score = (abs(mm(height) - height_target), abs(offset - requested.overhang), abs(depth - requested.depth))
        choices.append((score, fitted))
    if choices:
        return build_manifest(min(choices, key=lambda choice: choice[0])[1])
    if layout_error is not None:
        if lower:
            raise DesignError("A lower workbench cannot fit this storage. Check your shelf spacing, available width, or tote orientation.") from layout_error
        raise layout_error
    raise DesignError("The worktop and rear bracing exceed the available depth. Increase the depth or choose shallower storage.")


def build_manifest(config: Config) -> Manifest:
    fit, shelf_bays, shelf_depth, frame_depth = storage_requirements(config)
    bench = config.bench
    overhang = mm(bench.overhang) if bench.enabled else 0
    if bench.enabled:
        usable_bench_depth = mm(bench.depth) - overhang - rear_overhang(overhang)
        if usable_bench_depth + TOLERANCE < frame_depth:
            raise DesignError("The finished workbench depth is too small for the storage and rear brace coverage.")
        frame_depth = usable_bench_depth
    rack_depth = frame_depth + overhang + rear_overhang(overhang)
    if rack_depth > mm(config.depth) + TOLERANCE:
        raise DesignError("The storage depth and rear bracing exceed the available depth.")
    frame_limit = mm(config.height) - (P if bench.enabled else 0)
    if bench.enabled:
        if mm(bench.height) > mm(config.height):
            raise DesignError("The workbench height exceeds the available height.")
        frame_limit = mm(bench.height) - P
    rows, columns, need_height = layout(config, fit, shelf_bays, frame_limit, mm(config.width) - 2 * overhang)
    height = frame_limit if bench.enabled else need_height
    shelf_order = ["shelf"] * shelf_bays
    tote_order = ["tote"] * columns
    bay_order = shelf_order + tote_order if config.shelves.side == "left" else tote_order + shelf_order
    bay_widths = [fit.bay_width if bay == "tote" else mm(config.shelves.width) for bay in bay_order]
    stations = [overhang]
    for width in bay_widths:
        stations.append(stations[-1] + T + width)
    frame_right = stations[-1] + T
    rack_width = frame_right + overhang
    rack_height = height + (P if bench.enabled else 0)
    front, back = overhang, overhang + frame_depth
    parts: list[Part] = []

    def box(part_id, description, assembly, material, start, size, axis, function, rotation=(0, 0, 0), center=None):
        dimensions = tuple(round(value, 6) for value in size)
        if min(dimensions) <= TOLERANCE:
            raise DesignError(f"The available space is too small for {description.lower()}.")
        position = center if center is not None else tuple(a + b / 2 for a, b in zip(start, dimensions))
        cut = (dimensions[axis], *(dimensions[i] for i in range(3) if i != axis))
        if material == "lumber":
            cut = (cut[0], max(cut[1:]), min(cut[1:]))
        elif material == "plywood":
            cut = (dimensions[0], dimensions[2], dimensions[1])
        parts.append(Part(id=part_id, description=description, material=material, dimensions=dimensions,
                          position=tuple(round(value, 6) for value in position), rotation=rotation, assembly=assembly,
                          group=description, cut_length=cut[0], cut_size=cut, function=function))

    def wood(part_id, description, assembly, x, y, z, dx, dy, dz, axis, function):
        box(part_id, description, assembly, "lumber", (x, y, z), (dx, dy, dz), axis, function)

    def panel(part_id, description, assembly, x, y, z, width, depth):
        box(part_id, description, assembly, "plywood", (x, y, z), (width, P, depth), 0, "Load surface")

    for i, x in enumerate(stations, 1):
        for side, z in (("F", front), ("R", back - W)):
            wood(f"P{i:02}-{side}", "Vertical post", "Frame", x, 0, z, T, height, W, 1, "Upright")
        for code, y in (("B", 0), ("C", height - W)):
            wood(f"{code}{i:02}-D", "Base depth rail" if code == "B" else "Top depth rail", "Frame", x, y,
                 front + W, T, W, frame_depth - 2 * W, 2, "Ties front and back posts")

    tote_index = 0
    tote_count = rows * columns if config.layout == "capacity" else config.quantity if fit else 0
    for i, (station, next_station) in enumerate(pairwise(stations), 1):
        x = station + T
        width = next_station - x
        assembly = f"Bay {i} · {bay_order[i-1].title()}"
        for code, y in (("B", 0), ("C", height - W)):
            for side, z in (("F", front), ("R", back - T)):
                wood(f"{code}{i:02}-{side}", "Base cross rail" if code == "B" else "Top cross rail", assembly,
                     x, y, z, width, W, T, 0, "Ties adjacent posts")
        # The brace is laid flat against the outside rear post faces. Its cut length is square-end stock.
        # If a bay cannot take the setback for a diagonal, use a short horizontal rear tie.
        x1, x2 = station + mm(1.75), next_station + T - mm(1.75)
        low, high = mm(4), min(height - mm(4), mm(4) + (x2 - x1) * 1.35)
        if high > low + W and x2 > x1:
            angle = atan2(high - low, x2 - x1)
            length = hypot(x2 - x1, high - low)
            box(f"D{i:02}", "Rear diagonal brace", assembly, "lumber", (0, 0, 0), (length, W, T), 0,
                "Braces adjacent rear uprights", (0, 0, angle), ((x1 + x2) / 2, (low + high) / 2, back + T / 2))
        else:
            wood(f"D{i:02}", "Rear tie rail", assembly, station + T / 2, (height - W) / 2, back,
                 next_station - station, W, T, 0, "Ties adjacent rear uprights")

        if bay_order[i-1] == "tote":
            for level in range(rows):
                base = fit.first_base + level * fit.pitch
                bearing_y = base + mm(fit.tote.height - fit.tote.lid_height)
                code = f"T{i:02}-{level+1:02}"
                for side, runner_x in (("L", x), ("R", x + width - T)):
                    wood(f"{code}-{side}", "Tote support runner", assembly, runner_x, bearing_y - W, front,
                         T, W, frame_depth, 2, "Carries tote lip and fastens to post sides")
                if tote_index >= tote_count:
                    continue
                tote_index += 1
                cx, cz = x + width / 2, front + HEADROOM / 2 + fit.along / 2
                body_height = bearing_y - base
                lip_height = min(mm(0.25), mm(fit.tote.lid_height) / 3)
                box(f"{code}-BODY", "Tote body", assembly, "tote",
                    (cx - fit.body_across / 2, base, cz - fit.body_along / 2),
                    (fit.body_across, body_height, fit.body_along), 0, "Container clearance envelope")
                box(f"{code}-LIP", "Tote supporting lip", assembly, "tote",
                    (cx - fit.lip_across / 2, bearing_y, cz - fit.lip_along / 2),
                    (fit.lip_across, lip_height, fit.lip_along), 0, "Tote bearing surface")
                lid_height = mm(fit.tote.lid_height) - lip_height
                if lid_height > TOLERANCE:
                    box(f"{code}-LID", "Tote lid", assembly, "lid",
                        (cx - fit.across / 2, bearing_y + lip_height, cz - fit.along / 2),
                        (fit.across, lid_height, fit.along), 0, "Container lid clearance envelope")
        else:
            for level in range(config.shelves.levels):
                y = W + level * mm(config.shelves.spacing)
                code = f"S{i:02}-{level+1:02}"
                # The lowest shelf shares the front and rear base rails.
                side_front, side_back = (front, back) if level else (front + T, back - T)
                for side, sx in (("L", x), ("R", next_station - T)):
                    wood(f"{code}-{side}", "Shelf side support", assembly, sx, y - W, side_front,
                         T, W, side_back - side_front, 2, "Transfers shelf load to front and rear posts")
                if level:
                    wood(f"{code}-FR", "Shelf front crossmember", assembly, x + T, y - W, front,
                         width - 2 * T, W, T, 0, "Supports plywood edge")
                rear_z = max(front + T, front + shelf_depth - T)
                if not level and shelf_depth >= frame_depth - TOLERANCE:
                    rear_z = back - T
                elif shelf_depth > T + TOLERANCE:
                    if not level:
                        rear_z = min(rear_z, back - 2 * T)
                    wood(f"{code}-RR", "Shelf rear crossmember", assembly, x + T, y - W, rear_z,
                         width - 2 * T, W, T, 0, "Supports plywood edge")
                center = x + width / 2
                has_center_support = width > mm(24) and rear_z - front - T > TOLERANCE
                if has_center_support:
                    wood(f"{code}-M", "Shelf center support", assembly, center - T / 2, y - W, front + T,
                         T, W, rear_z - front - T, 2, "Supports panel midspan")
                if shelf_depth > mm(48):
                    seam = front + shelf_depth / 2
                    spans = [(x + T, next_station - T)]
                    if has_center_support:
                        spans = [(x + T, center - T / 2), (center + T / 2, next_station - T)]
                    for j, (left, right) in enumerate(spans, 1):
                        wood(f"{code}-SM{j}", "Shelf seam blocking", assembly, left, y - W, seam - T / 2,
                             right - left, W, T, 0, "Supports both plywood edges along the shelf seam")
                    panel(f"{code}-P1", "Shelf panel", assembly, x, y, front, width, shelf_depth / 2)
                    panel(f"{code}-P2", "Shelf panel", assembly, x, y, seam, width, shelf_depth / 2)
                else:
                    panel(f"{code}-P", "Shelf panel", assembly, x, y, front, width, shelf_depth)

    if bench.enabled:
        work_depth = mm(bench.depth)
        split_depth = work_depth > mm(48)
        seam = work_depth / 2
        for i, (start, stop) in enumerate(pairwise(stations), 1):
            bay_start = start + T
            middle = (bay_start + stop) / 2
            rails = [(bay_start, stop)]
            if stop - bay_start > mm(24):
                wood(f"W{i:02}-M", "Workbench depth support", "Workbench", middle - T / 2, height - W, front + T,
                     T, W, frame_depth - 2 * T, 2, "Supports worktop midspan")
                rails = [(bay_start, middle - T / 2), (middle + T / 2, stop)]
            if split_depth:
                for j, (a, b) in enumerate(rails, 1):
                    wood(f"W{i:02}-S{j}", "Workbench seam blocking", "Workbench", a, height - W, seam - T / 2,
                         b - a, W, T, 0, "Supports both plywood edges along the depth seam")
        x_seams = [0, rack_width] if rack_width <= mm(96) else [0, *(s + T / 2 for s in stations[1:-1]), rack_width]
        z_seams = [0, seam, work_depth] if split_depth else [0, work_depth]
        for i, (left, right) in enumerate(pairwise(x_seams), 1):
            for j, (near, far) in enumerate(pairwise(z_seams), 1):
                panel(f"W{i:02}-P{j}", "Workbench panel", "Workbench", left, height, near, right - left, far - near)

    warnings = []
    if fit:
        if not config.fit_verified and (config.preset == "custom" or config.tote is not None
                                        or PRESETS[config.preset]["measurement_status"] == "estimate"):
            warnings.append("Runner measurements are unverified. Measure your tote before cutting.")
        if config.layout == "capacity" and tote_count < config.quantity:
            warnings.append(f"This space fits {tote_count} of the {config.quantity} requested totes.")
        if fit.bearing < mm(0.375) - TOLERANCE:
            warnings.append("Lip bearing is below ⅜ in per side. Aim for at least ½ in per side where possible.")
        elif fit.bearing < mm(0.5) - TOLERANCE:
            warnings.append("Lip bearing is below the preferred ½ in per side.")
    return Manifest(config=config, dimensions=(rack_width, rack_height, rack_depth), parts=parts, rows=rows,
                    columns=columns, capacity=rows * columns, tote_count=tote_count, runner_gap=fit.gap if fit else None,
                    bearing=fit.bearing if fit else None, warnings=warnings)
