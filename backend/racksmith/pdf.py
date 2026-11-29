from io import BytesIO
from math import degrees

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import landscape, letter
from reportlab.pdfgen.canvas import Canvas

from .exports import fraction
from .transforms import corners


INK = HexColor("#2C302D")
MUTED = HexColor("#5C625C")
RULE = HexColor("#D8DCD6")
TINT = HexColor("#F6F6F2")
FILL = {"lumber": "#DFC19C", "plywood": "#F1DDB7", "tote": "#646C72", "lid": "#E2B842"}
FACES = ((0, 1, 3, 2), (4, 5, 7, 6), (0, 4, 5, 1),
         (2, 6, 7, 3), (0, 2, 6, 4), (1, 3, 7, 5))


def caption(page, x, y, text, size=10, color=INK, bold=False):
    page.setFillColor(color)
    page.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    page.drawString(x, y, text)


def outline(page, vertices, fill):
    path = page.beginPath()
    path.moveTo(*vertices[0])
    for point in vertices[1:]:
        path.lineTo(*point)
    path.close()
    page.setFillColor(HexColor(fill))
    page.setStrokeColor(HexColor("#53534C"))
    page.setLineWidth(0.34)
    page.drawPath(path, stroke=1, fill=1)


def dimension(page, start, end, label, vertical=False):
    page.setStrokeColor(MUTED)
    page.setLineWidth(0.55)
    page.line(*start, *end)
    for x, y in (start, end):
        page.line(x - 2.4, y - 2.4, x + 2.4, y + 2.4)
    x, y = ((a + b) / 2 for a, b in zip(start, end))
    page.saveState()
    page.translate(x, y)
    if vertical:
        page.rotate(90)
    page.setFillColor(MUTED)
    page.setFont("Helvetica", 8)
    page.drawCentredString(0, 3, f'{fraction(label)} in')
    page.restoreState()


def drawing(page, manifest, rect, title, key, project, measurements=None):
    x, y, width, height = rect
    page.setFillColor(TINT)
    page.setStrokeColor(RULE)
    page.roundRect(x, y, width, height, 7, stroke=1, fill=1)
    caption(page, x + 12, y + height - 20, title, bold=True)
    faces = []
    for part in manifest.parts:
        if key != "iso" and part.material in ("tote", "lid"):
            continue
        vertices = [project(*point) for point in corners(part)]
        for indexes in FACES:
            face = [vertices[index] for index in indexes]
            area = sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(face, face[1:] + face[:1]))
            if abs(area) > 0.001:
                faces.append((sum(p[2] for p in face) / 4, face, FILL[part.material]))
    range_x, range_y, _ = zip(*(point for _, face, _ in faces for point in face))
    left, right = min(range_x), max(range_x)
    bottom, top = min(range_y), max(range_y)
    span_x, span_y = right - left, top - bottom
    scale = min((width - 60) / span_x, (height - 62) / span_y)
    x0 = x + (width - span_x * scale) / 2
    y0 = y + (height - 23 - span_y * scale) / 2
    for _, face, fill in sorted(faces, key=lambda record: record[0]):
        outline(page, [(x0 + (px - left) * scale, y0 + (py - bottom) * scale) for px, py, _ in face], fill)
    if measurements:
        horizontal, vertical = measurements
        dimension(page, (x0, y0 - 14), (x0 + span_x * scale, y0 - 14), horizontal)
        dimension(page, (x0 - 14, y0), (x0 - 14, y0 + span_y * scale), vertical, vertical=True)


def header(page, title, subtitle):
    caption(page, 30, 577, "RACKSMITH", 10, HexColor("#A94D30"), True)
    caption(page, 30, 546, title, 24, bold=True)
    caption(page, 30, 526, subtitle, 10, MUTED)


def page_break(page):
    page.setFont("Helvetica", 8)
    page.setFillColor(MUTED)
    page.drawRightString(762, 19, f"RACKSMITH  /  {page.getPageNumber()}")
    page.showPage()


def table(page, title, subtitle, headers, positions, rows):
    for first in range(0, max(1, len(rows)), 24):
        header(page, title, subtitle)
        page.setFillColor(TINT)
        page.roundRect(30, 484, 732, 24, 4, fill=1, stroke=0)
        for x, label in zip(positions, headers):
            caption(page, x, 492, label, 9, bold=True)
        for index, row in enumerate(rows[first:first + 24]):
            y = 468 - 18 * index
            for x, label in zip(positions, row):
                caption(page, x, y, str(label), 8.6)
            page.setStrokeColor(RULE)
            page.setLineWidth(0.4)
            page.line(30, y - 6, 762, y - 6)
        page_break(page)


def plan_pdf(manifest, materials):
    stream = BytesIO()
    page = Canvas(stream, pagesize=landscape(letter), pageCompression=1)
    page.setTitle("Racksmith construction plans")
    width, height, depth = manifest.dimensions
    header(page, "Rack construction plans", f'Overall  {fraction(width)} in W  x  {fraction(height)} in H  x  {fraction(depth)} in D   |   Actual 2 x 4 size: 1 1/2 x 3 1/2 in')
    drawing(page, manifest, (30, 273, 357, 235), "Isometric reference", "iso",
            lambda x, y, z: (0.87 * x + 0.5 * z, y - 0.24 * x + 0.42 * z, 0.5 * x + 0.5 * y - 0.87 * z))
    drawing(page, manifest, (405, 273, 357, 235), "Front elevation", "front",
            lambda x, y, z: (x, y, -z), (width, height))
    drawing(page, manifest, (30, 37, 357, 220), "Right elevation", "side",
            lambda x, y, z: (-z, y, x), (depth, height))
    drawing(page, manifest, (405, 37, 357, 220), "Top view", "top",
            lambda x, y, z: (x, z, y), (width, depth))
    page_break(page)

    header(page, "Assembly notes and materials", "Read before cutting. Use the dimensions and part IDs on the following pages.")
    notes = [
        "1. Cut upright posts, depth rails and cross rails. Dry-fit on level ground and square the frame.",
        "2. Attach rear braces against the outside faces. Secure the rack to suitable wall structure.",
        "3. Install paired tote runners level at the bearing elevations in the placement table. Test each bay with a tote.",
        "4. Fasten shelving and worktop panels to their support frames. Align worktop seams over framing.",
        "5. Verify the tote lip measurements and joinery for your actual materials and expected loads.",
        "Fastener and anchor quantities are planning allowances. Choose hardware for your substrate and loads.",
    ]
    for index, note in enumerate(notes):
        caption(page, 34, 492 - index * 19, note)
    caption(page, 34, 358, "Shopping list", 14, bold=True)
    for index, row in enumerate(materials["shopping"]):
        y = 334 - index * 17
        caption(page, 34, y, row["item"])
        caption(page, 382, y, str(row["quantity"]))
        caption(page, 440, y, row["basis"], color=MUTED)
        caption(page, 671, y, f'${row["subtotal"]:.2f}')
    caption(page, 34, 166, f'Estimated material cost  ${materials["total"]:.2f}', 12, bold=True)
    for index, warning in enumerate(manifest.warnings):
        caption(page, 34, 138 - index * 15, warning.replace("⅜", "3/8").replace("½", "1/2"), 9, MUTED)
    if materials["lumber"]["unfit"] or materials["plywood"]["unfit"]:
        caption(page, 34, 91, "Some parts do not fit the selected stock. Review the cutting plans before buying materials.", 9, MUTED)
    page_break(page)

    placements = []
    for part in manifest.parts:
        x, y, _ = part.position
        top = fraction(y + part.dimensions[1] / 2)
        if part.function.startswith("Carries tote lip") and part.id.endswith("-L"):
            placements.append([part.id[:-2], "Paired tote runners", part.assembly, f"Top at {top} in above floor"])
        elif part.material == "plywood":
            placements.append([part.id, part.description, part.assembly, f"Top at {top} in above floor"])
        elif part.description == "Rear diagonal brace":
            placements.append([part.id, part.description, part.assembly,
                               f"Center {fraction(x)} in from left, {fraction(y)} in above floor, {degrees(part.rotation[2]):.1f} deg"])
    table(page, "Member placement", "Measure from the outside left edge and from the floor. Refer to the elevations on page 1.",
          ["Part", "Member", "Assembly", "Position"], [39, 115, 300, 410], placements)

    table(page, "Cut list", "Dimensions in inches, rounded to the nearest 1/16. Keep parts grouped by assembly.",
          ["Part", "Description", "Material", "Qty", "L x W x T", "Assembly"], [39, 115, 300, 370, 410, 575],
          [[row["number"], row["description"], row["material"], row["quantity"],
            " x ".join(fraction(span) for span in row["size"]), row["assembly"]] for row in materials["cut_list"]])

    page.save()
    return stream.getvalue()
