"""Print a 1:1 overlay from the Lite frame mesh, without assuming PCB holes."""

import argparse
import json
import os
from pathlib import Path

import trimesh
from pypdf import PdfReader
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/water-case-v3.7-lite"
FONT = Path(os.environ.get("FIT_FONT_DIR", ROOT / "build/font"))
NAVY, TEAL, ORANGE = "#193443", "#007661", "#A04519"


def make(one_plate=False, *, reinforced=False, two_mm=False):
    directory = ROOT / "build/water-case-v3.8-lite" if one_plate else OUT
    if reinforced:
        one_plate = True
        directory = ROOT / "build/water-case-v3.9-lite"
    if two_mm:
        one_plate = True
        directory = ROOT / "build/water-case-v4.0-lite"
    data = json.loads((directory / "checks.json").read_text(encoding="utf8"))
    mesh = trimesh.load_mesh(directory / "print/01_base.stl")
    # First draw the continuous back, then the reinforcement above it.
    back = mesh.section([0, 0, 1], [0, 0, data["rear_skin_mm"] / 2])
    section = mesh.section([0, 0, 1], [0, 0, data.get("fit_section_z_mm", 1.0)])
    width, depth = (228, 119) if one_plate else (200, 162)
    assert abs(mesh.extents[0] - width) < 0.01 and abs(mesh.extents[1] - depth) < 0.01
    ear_x, ear_y = data["view"].get("ear_x", 0), data["view"]["ear"]
    assert (ear_x, ear_y) == ((14, 0) if one_plate else (0, 13))
    for key, font in [("book", "msyh.ttc"), ("bold", "msyhbd.ttc")]:
        pdfmetrics.registerFont(TTFont(key, str(FONT / font), subfontIndex=0))
    dest = directory / "fit-lite.pdf"
    c = Canvas(str(dest), pagesize=landscape(A4), invariant=1)
    version = data["version"]
    c.setTitle(f"{version} | 1:1 安装带试装纸样")
    c.scale(mm, mm)

    def text(x, y, s, pt=9, col=NAVY, bold=False, center=False):
        c.setFillColor(HexColor(col))
        c.setFont("bold" if bold else "book", pt / mm)
        (c.drawCentredString if center else c.drawString)(x, y, s)

    text(12, 196, f"{version}    /    实板对孔", 16, bold=True)
    text(12, 189, "开盖正视图    ·    A4 横向    ·    实际大小 100%    ·    单位 mm", 9)
    c.setStrokeColor(HexColor(NAVY))
    c.setLineWidth(0.3)
    c.line(182, 194, 282, 194)
    for x in range(182, 283, 10):
        c.line(x, 194, x, 194 + (3 if x in (182, 282) else 1.5))
    text(232, 189, "校验线 100 mm", 9, center=True)
    c.saveState()
    if one_plate:
        c.translate((297 - width) / 2, 60)
    else:
        c.translate(12, 16)
    for layer, fill in ((back, "#F1F6F6"), (section, "#DBE6E7")):
        outline = c.beginPath()
        for curve in layer.discrete:
            outline.moveTo(*curve[0, :2])
            for point in curve[1:]:
                outline.lineTo(*point[:2])
            outline.close()
        c.setLineWidth(0.22)
        c.setStrokeColor(HexColor("#587181"))
        c.setFillColor(HexColor(fill))
        c.drawPath(outline, stroke=1, fill=1, fillMode=0)
    c.translate(ear_x, ear_y)
    if one_plate:
        # Lug centres are expressed in housing coordinates, just like the PCBs.
        xs, ys = zip(*data["lug_xy_mm"])
        assert len(xs) == 4 and max(xs) - min(xs) == 214 and max(ys) - min(ys) == 80
        c.setLineWidth(0.18)
        c.setStrokeColor(HexColor(TEAL))
        for x, y in zip(xs, ys):
            c.line(x - 1.5, y, x + 1.5, y)
            c.line(x, y - 1.5, x, y + 1.5)
    for name, board in data["boards"].items():
        x, y = board["centre_xy_mm"]
        w, d, _ = board["size_mm"]
        for start in board["rail_start_y_mm"]:
            c.setFillColor(HexColor("#ACE4D2"))
            c.rect(x - w / 2 - 2, start, w + 4, board["rail_width_mm"], fill=1, stroke=0)
        c.setStrokeColor(HexColor(ORANGE))
        c.setDash(2, 1)
        c.setLineWidth(0.32)
        c.rect(x - w / 2, y - d / 2, w, d, stroke=1, fill=0)
        c.setDash()
        text(x, y + 1, "GK21" if name == "03_GK21" else "水位板", 12, bold=True, center=True)
        text(x, y - 5, f"{w} × {d} mm", 9, center=True)
    for x, label in zip([*data["wire_centres_x"], data["magnetic"]["x"]], data["ports"]):
        text(x, 27, label, 9, bold=True, center=True)
    c.restoreState()
    if one_plate:
        spacing = "接口朝下    ·    左右挂耳孔中心距    横向 214 mm    /    纵向 80 mm"
        text(148.5, 52, spacing, 10, TEAL, True, True)
    else:
        text(112, 9, "接口朝下", 10, TEAL, True, True)
    sections = [
        ("01    量线长", ["打印时关闭“适合页面”。", "确认校验线实长 100 mm。"]),
        (
            "02    放上两块实板",
            ["先断电，长边水平摆放。", "沿橙色虚线对齐板边。", "检查插头与弯线余量。"],
        ),
        (
            "03    核对固定孔",
            [
                "绿色为板下的安装带，宽 12。",
                "检查每个孔及隔柱接触面",
                "都落在带内，并留够边距。",
                "孔位以实物转印为准。",
            ],
        ),
        (
            "04    安装前",
            ["浅色区域为连续背板。", "孔位偏出时先调整安装带。", "扎带从盒内侧穿过理线座。"],
        ),
    ]
    v = 168
    for i, (title, lines) in enumerate(sections):
        x = 222
        if one_plate:
            x, v = 12 + 70 * i, 39
        text(x, v, title, 11, TEAL, True)
        v -= 8
        for line in lines:
            text(x, v, line, 9.5)
            v -= 6
        v -= 12
    c.showPage()
    c.save()
    pdf = PdfReader(dest)
    assert len(pdf.pages) == 1 and abs(float(pdf.pages[0].mediabox.width) / mm - 297) < 0.01
    assert "安装带" in pdf.pages[0].extract_text()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--one-plate", action="store_true", help="Use the V3.8 single-plate model")
    mode.add_argument("--reinforced", action="store_true", help="Use the V3.9 reinforced model")
    mode.add_argument("--two-mm", action="store_true", help="Use the V4.0 2 mm model")
    args = parser.parse_args()
    make(args.one_plate, reinforced=args.reinforced, two_mm=args.two_mm)
