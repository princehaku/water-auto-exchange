"""Render both 1:1 A4 fit-check sheets after enclosure.py. Dimensions in mm."""

import json
import os
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from pypdf import PdfReader

root = Path(__file__).resolve().parents[1]
out = root / "build" / "water-case-v3.5" / "fit-check.pdf"
info = json.loads(out.with_name("checks.json").read_text(encoding="utf-8"))
# Fail if the 1:1 insert and guide drawings below ever drift from the build.
assert info["version"] == "WaterAE V3.5" and info["abc_mount"] == "01_base"
assert info["print_parts"] == ["01_base", "02_cover", "03_panel"]
assert info["keeper"] == "integral with 02_cover" and info["keeper_gap_mm"] == 0.2
assert info["panel_x"] == [18, 126] and info["visible_panel_x"] == [23, 121]
assert info["abc_wall_mm"] == 4
bores = info["bores"]
female = info["device_female"]
mag = info["magnetic"]
mx, mz = mag["x"], mag["z"]
mw, mh = mag["window"]
lo, hi = mag["spacing"]
nominal = mag["nominal_pitch"]
sd, corner = mag["slot_d"], mag["corner"]
assert info["ports"] == ["DC IN", "FILL", "DRAIN", "V1", "V2", "ABC"]
assert info["connectors"][:3] == ["DC5521"] * 3 and info["dc_barrel_mm"] == [5.5, 2.1]
assert info["legends"] == ["12V", "12V", "12V", "6V", "3V", "3P"]
assert info["connectors"][3:5] == ["XH 2P", "XH 2P"]
assert female == [True, True, True]
ports = list(
    zip(
        info["ports"][:5],
        ("设备电源", "补水泵", "排水泵", "排水阀", "补水阀"),
        info["wire_centres_x"],
        strict=True,
    )
)
volts = tuple(int(v.removesuffix("V")) for v in info["legends"][:5])
ends = ["DC5521  " + ("母座" if is_female else "公头") for is_female in female]
ends.extend(["XH2.54  2P  母端"] * 2)
assert info["wire_centres_z"] == [31, 31, 31, 38, 38]
assert info["xh"]["window_mm"] == [6.2, 6.2] and bores[-2:] == [None, None]
assert len(bores) == len(ports) and len(female) == 3
assert 0 < lo <= nominal <= hi and mw < lo - sd
assert 0 < mz - mh / 2 < mz + mh / 2 < 52
assert 126 < mx - (hi + sd) / 2 < mx + (hi + sd) / 2 < 200
font_dir = Path(os.environ.get("FIT_FONT_DIR", root / "build" / "font"))
for key, font in [
    ("regular", "msyh.ttc"),
    ("bold", "msyhbd.ttc"),
    ("mono", "consolab.ttf"),
    ("black", "arialbd.ttf"),
]:
    source = font_dir / font
    if not source.is_file():
        raise FileNotFoundError(f"{source}: set FIT_FONT_DIR to a folder with the four fonts.")
    pdfmetrics.registerFont(TTFont(key, str(source), subfontIndex=0))
c = Canvas(str(out), pagesize=landscape(A4), pageCompression=1, invariant=1)
c.setTitle(f"{info['version']} 自动换水控制箱  |  下板、上板与线板试装纸样 1:1")
c.setSubject("GK21.5PTM 与 12 V 三探针水控板  /  A4 横向  /  毫米")
c.setAuthor("water-auto-exchange")
c.scale(mm, mm)
c.setLineCap(1)
c.setLineJoin(1)
NAVY = "#162F41"
GREY = "#486375"
MID = "#78929C"
LIGHT = "#BDCDD2"
MINT = "#007568"
ORANGE = "#A74519"
WHITE = "#FFFFFF"


def stroke(col, width=0.2, dash=()):
    c.setStrokeColor(HexColor(col))
    c.setLineWidth(width)
    c.setDash(list(dash))


def line(x, y, x2, y2, col=NAVY, width=0.2, dash=()):
    stroke(col, width, dash)
    c.line(x, y, x2, y2)


def box(x, y, w, h, r=0, edge=NAVY, width=0.2, fill=None, dash=()):
    stroke(edge or NAVY, width, dash)
    if fill:
        c.setFillColor(HexColor(fill))
    c.roundRect(x, y, w, h, r, fill=bool(fill), stroke=bool(edge))


def circle(x, y, r, col=NAVY, width=0.2, fill=WHITE):
    stroke(col, width)
    if fill:
        c.setFillColor(HexColor(fill))
    c.circle(x, y, r, fill=bool(fill), stroke=1)


def txt(x, y, text, size=9, col=NAVY, font="regular", anchor="l", angle=0, maxw=None):
    c.saveState()
    c.translate(x, y)
    c.rotate(angle)
    c.setFillColor(HexColor(col))
    c.setFont(font, size / mm)
    wid = pdfmetrics.stringWidth(text, font, size / mm)
    if maxw is not None:
        assert wid < maxw, (wid, maxw, text)
    c.drawString({"l": 0, "c": -wid / 2, "r": -wid}[anchor], 0, text)
    c.restoreState()


def mid(x, y, s, *args, **kwargs):
    txt(x, y, s, *args, anchor="c", **kwargs)


def cross(x, y, r=2.5, col=MID):
    line(x - r, y, x + r, y, col, 0.13)
    line(x, y - r, x, y + r, col, 0.13)


def arrow(x, y, col, sz=1.5):
    line(x - sz, y + sz, x, y, col, 0.35)
    line(x + sz, y + sz, x, y, col, 0.35)


def horiz(x0, x1, y, txtval, col=GREY, fontsize=8):
    line(x0, y, x1, y, col, 0.16)
    for x in (x0, x1):
        line(x - 0.9, y - 0.9, x + 0.9, y + 0.9, col, 0.22)
    wid = pdfmetrics.stringWidth(txtval, "mono", fontsize / mm)
    box((x0 + x1 - wid) / 2 - 1, y - 1.8, wid + 2, 3.6, edge=None, fill=WHITE)
    mid((x0 + x1) / 2, y - 0.95, txtval, fontsize, col, "mono")


# Body axes are front-view coordinates with the exit rail at bottom.
c.saveState()
c.translate(14, 21)
box(0, 0, 200, 168, 10, NAVY, 0.45, "#F0F4F5")
box(3.2, 3.2, 193.6, 161.6, 6.8, GREY, 0.21, WHITE)
for x in (9, 191):
    for y in (9, 159):
        circle(x, y, 5.5, NAVY, 0.29, "#F0F4F5")
        cross(x, y, 2.4)
for x in (26, 174):
    for y in (-8, 176):
        box(x - 4.3, y - 2.3, 8.6, 4.6, 2.3, NAVY, 0.28, WHITE)
        cross(x, y, 3.1)
        line(x - 5.7, y, x + 5.7, y, MID, 0.13)

line(-5, 0, -5, 168, GREY, 0.17)
for y in (0, 168):
    line(-6.3, y, 8.5, y, GREY, 0.14)
    line(-5.9, y - 0.9, -4.1, y + 0.9, GREY, 0.22)
box(-6.8, 79, 3.6, 10, edge=None, fill=WHITE)
mid(-4, 84, "168", 8.5, GREY, "mono", angle=90)
horiz(0, 200, -2.65, "200", GREY, 8.5)
for x in (0, 200):
    line(x, -4, x, 8, GREY, 0.13)
mid(100, -10.1, "下板正视图    /    安装时出线口朝下", 9.3, NAVY, "bold")


def scale_bar():
    mid(100, 179.25, "打印后核对两端刻线间距为 100 mm", 8.6, NAVY, "bold")
    line(50, 173.9, 150, 173.9, NAVY, 0.27)
    for d in range(101):
        h = 3.1 if d % 10 == 0 else (2.05 if d % 5 == 0 else 1.05)
        line(50 + d, 173.9, 50 + d, 173.9 + h, NAVY, 0.28 if d % 10 == 0 else 0.12)
    mid(46.9, 173.55, "0", 8.5, NAVY, "mono")
    mid(155.2, 173.55, "100", 8.5, NAVY, "mono")


scale_bar()

# Two solid pads on the lower shell. No holes inferred from PCB outlines.
for name, lt, rt, col, tint, title, subt in (
    ("03_GK21", 7, 111, MINT, "#F1F9F6", "工科通信板", "GK21.5PTM"),
    ("04_level", 123, 193, ORANGE, "#FFF6EF", "三探针水控板", "12 V   /   A B C"),
):
    board = info["boards"][name]
    cx, cy = board["centre_xy_mm"]
    w, d, h = board["size_mm"]
    assert (cx, cy) == ((lt + rt) / 2, 90)
    assert board["seat_size_mm"] == [rt - lt, 122] and board["spacer_height_mm"] == 6
    box(lt, 29, rt - lt, 122, 4, NAVY, 0.30, "#F7F9FA")
    x0, x1 = cx - w / 2, cx + w / 2
    y0, y1 = cy - d / 2, cy + d / 2
    for x in range(lt + 14, rt - 5, 10):
        for y in range(50, 140, 10):
            if x0 - 2 < x < x1 + 2 and y0 - 2 < y < y1 + 2:
                continue
            cross(x, y, 0.55, LIGHT)
    box(x0, y0, w, d, 0, col, 0.28, tint, (2.2, 1.35))
    for x, s in [(x0, 1), (x1, -1)]:
        for y, t in [(y0, 1), (y1, -1)]:
            line(x, y, x + s * 4.4, y, col, 0.53)
            line(x, y, x, y + t * 4.4, col, 0.53)
    mid(cx, 99, title, 15, col, "bold")
    mid(cx, 92.2, subt, 9.6, NAVY, "mono")
    line(cx - 4, 87.6, cx + 4, 87.6, col, 0.45)
    mid(cx, 80.6, f"{w} × {d} × {h} mm", 12.6, col, "black", maxw=w - 3)
    if name == "03_GK21":
        mid(cx, 74.2, "实测，不含线　/　安装螺钉暂估 M3", 9.1, GREY)
    else:
        mid(cx, 74.2, f"卖家手测　/　净重 {board['net_weight_g']} g", 9.1, GREY)
    mid(cx, 157.75, f"下板一体凸台  {rt - lt} × 122", 8.7, GREY, "bold")
mid(118.3, 88.8, "板间走线", 9.6, GREY, "bold", angle=90)
horiz(111, 123, 56, "12", GREY, 8)

# Section through the lower shell wall and removable connector panel.
box(23, -0.4, 98, 4.2, edge=None, fill=WHITE)
box(18, 2.6, 108, 4, edge=GREY, width=0.16, fill="#DFE9ED")
for x in (23, 121):
    line(x, 0, x, 2.6, NAVY, 0.24)
box(126.3, 0, 54.7, 4, edge=None, fill="#F0F4F5")
line(126.3, 0, 181, 0, NAVY, 0.45)
line(126.3, 4, 181, 4, GREY, 0.21)
line(181, 4, 181, 3.2, GREY, 0.21)
for i, ((abbr, desc, x), d) in enumerate(zip(ports, bores)):
    mid(x, 24, abbr, 10.4, NAVY, "mono")
    mid(x, 19.9, desc, 8.4, NAVY, maxw=27)
    mid(x, 15.9, ends[i] if i < 3 else "XH 2P", 8.0, MINT, "bold", maxw=22)
    mid(x, 12.0, f"{volts[i]} V" + (f"   /   Ø{d:g}" if i < 3 else ""), 8.3, NAVY, "black", maxw=22)
    d = 6.2 if d is None else d
    box(x - d / 2, 2.48, d, 4.24, edge=None, fill=WHITE)
    for side in (-1, 1):
        sx = x + side * d / 2
        line(sx, 2.6, sx, 6.6, NAVY, 0.15)
    line(x, 10.6, x, 1, NAVY, 0.34)
    arrow(x, 0.95, NAVY, 1.35)
mid(mx, 22, "ABC", 10.7, MINT, "mono")
mid(mx, 17, "三针磁吸座", 8.8, MINT, "bold")
mid(mx, 12.5, "固定在下板", 8.8, MINT)
box(mx - mw / 2, 0, mw, 4, edge=MINT, width=0.23, fill="#F1F9F6")
line(mx, 10.6, mx, 2, MINT, 0.30)
circle(mx, 2, 0.55, MINT, 0.17, MINT)
c.restoreState()

xl = 226
xr = 287


def header(title, number):
    line(220, 10, 220, 200, LIGHT, 0.22)
    txt(xl, 195.2, f"{info['version']} 自动换水控制箱", 11, MINT, "bold", maxw=61)
    txt(xl, 184.6, title, 21, NAVY, "bold", maxw=61)
    txt(xl, 176.9, "A4 横向    /    1:1    /    单位 mm", 9.4, GREY, "bold")
    txt(xr, 176.9, f"{number} / 2", 9.4, GREY, "mono", "r")
    line(xl, 171.8, xr, 171.8, NAVY, 0.52)


header("下板试装纸样", 1)


def group(y, num, head, body):
    txt(xl, y, num, 11.8, MINT, "mono")
    txt(xl + 7.4, y, head, 11.1, NAVY, "bold")
    for i, t in enumerate(body):
        txt(xl, y - 6.65 - 5.45 * i, t, 9.3, NAVY, "regular", maxw=61.2)


group(
    162,
    "01",
    "先校验比例",
    ["选「实际大小」或 100% 打印，", "关闭「适合页面」。用尺量顶部", "校验线，长度应为 100 mm。"],
)
group(
    132.8,
    "02",
    "放上两块实板",
    ["将两块电路板对齐虚线框，检查", "插头与线束是否碰到螺柱。两块", "凸台之间留有 12 mm 走线空间。"],
)
group(
    103.6,
    "03",
    "按实板转印孔位",
    ["下板凸台未预钻孔。按实板标出", "各孔中心，再根据外购的 6 mm", "绝缘隔柱确定安装孔径。"],
)
group(
    74.4,
    "04",
    "三件装配顺序",
    ["先装下板上的电路板和磁吸座。", "沿导轨插入线板，放好阀接头。", "合上上板，压条随上板就位。"],
)
line(xl, 49.9, xr, 49.9, LIGHT, 0.31)
txt(xl, 42.7, "核对标记", 10.2, NAVY, "bold")
for y, label, kind in [
    (35.8, "电路板外形", "outline"),
    (29.05, "上板固定螺柱   Ø11", "post"),
    (22.3, "挂耳槽   8.6 × 4.6", "slot"),
    (15.55, "板区内十字间距   10", "grid"),
]:
    x = xl + 4.5
    if kind == "outline":
        line(x - 4.3, y, x + 4.3, y, MINT, 0.35, (2.2, 1.35))
    elif kind == "post":
        circle(x, y, 2.25, NAVY, 0.23, "#F0F4F5")
        cross(x, y, 1.45)
    elif kind == "slot":
        box(x - 4.3, y - 2.3, 8.6, 4.6, 2.3, NAVY, 0.24, WHITE)
        cross(x, y, 2.4)
    else:
        cross(x - 2, y, 0.65, GREY)
        cross(x + 2, y, 0.65, GREY)
    txt(xl + 12, y - 1.18, label, 9.1, GREY, "regular")

# Outside view of the bottom edge, looking along +Y. X runs right, Z up.
c.showPage()
c.scale(mm, mm)
c.setLineCap(1)
c.setLineJoin(1)
header("底边试装纸样", 2)
c.saveState()
c.translate(14, 21)
scale_bar()
c.restoreState()
txt(12, 182.8, "底边外视图", 15.7, NAVY, "bold")
txt(
    46,
    182.8,
    "从出线口向箱内看。左侧线板可拆，上板自带压条。右侧 ABC 磁吸座固定在下板上。",
    9.6,
    GREY,
    maxw=166,
)
line(12, 178.6, 212, 178.6, LIGHT, 0.24)
c.saveState()
c.translate(12, 111)
# Show the upper retainer in section, omitting the cover lip for clarity.
box(0, 0, 200, 52, edge=NAVY, width=0.33, fill="#E8EFF1")
box(23, 3.2, 98, 48.8, edge=None, fill=WHITE)
box(18, 3.2, 108, 48.8, edge=ORANGE, width=0.20, dash=(1.8, 1.1))
# Keep the 0.2 mm assembly gap visible at true scale.
for edge, tint, points in (
    (NAVY, "#F4F7FA", [(23, 42), (91, 42), (95, 38), (121, 38), (121, 3.2), (23, 3.2)]),
    (ORANGE, "#FFF4E7", [(23, 42.2), (91, 42.2), (95, 38.2), (121, 38.2), (121, 52), (23, 52)]),
):
    boundary = c.beginPath()
    boundary.moveTo(*points[0])
    for x, z in points[1:]:
        boundary.lineTo(x, z)
    boundary.close()
    stroke(edge, 0.12)
    c.setFillColor(HexColor(tint))
    c.drawPath(boundary, stroke=1, fill=1)
for z, ht in [(3.2, 38.8), (42.2, 9.8)]:
    line(10, z, 17.5, z, GREY, 0.15)
    line(11.5, z, 11.5, z + ht, GREY, 0.15)
    for yz in (z, z + ht):
        line(10.65, yz - 0.85, 12.35, yz + 0.85, GREY, 0.2)
    box(9.2, z + ht / 2 - 3.2, 4.4, 6.4, edge=None, fill="#E8EFF1")
    mid(12.5, z + ht / 2, str(ht), 8.2, GREY, "mono", angle=90)
line(10, 52, 17.5, 52, GREY, 0.15)
for x in (0, 200):
    line(x, 52.4, x, 65, GREY, 0.16)
horiz(0, 200, 63, "200", GREY, 9.6)
for x in (18, 126):
    line(x, 52.4, x, 59.8, ORANGE, 0.16)
horiz(18, 126, 57.5, "108", ORANGE, 9.2)
for x in (0, mx):
    line(x, -0.5, x, -6, GREY, 0.16)
horiz(0, mx, -4.5, f"{mx:g}", MINT, 9.4)
line(mx, 0, mx, mz - mh / 2, MINT, 0.14, (1, 1.1))
line(mx + (hi + sd) / 2 + 1, mz, 191, mz, MINT, 0.14, (1, 1.1))
line(190, 0, 190, mz, MINT, 0.17)
for z in (0, mz):
    line(189.15, z - 0.85, 190.85, z + 0.85, MINT, 0.2)
box(187.7, mz / 2 - 5.0, 4.6, 10, edge=None, fill="#E8EFF1")
mid(191, mz / 2, f"{mz:g}", 9, MINT, "mono", angle=90)
for i, ((abbr, desc, x), d, z) in enumerate(zip(ports, bores, info["wire_centres_z"])):
    if i < 3:
        circle(x, z, d / 2, NAVY, 0.21)
        cross(x, z, d / 2 + 1.2)
        mid(x, 18, abbr, 10.3, NAVY, "mono")
        mid(x, 12.7, f"Ø{d:g}", 9.2, GREY, "black")
    else:
        box(x - 3.1, z - 2.3, 6.2, 6.2, edge=MINT, width=0.25, fill=WHITE)
        cross(x, z, 1.9)
        mid(x, 30, abbr, 10.3, NAVY, "mono")
        mid(x, 24, f"{volts[i]} V", 8.4, GREY, "black")
horiz(34, 58, 39.1, "24")
horiz(58, 82, 39.1, "24")
for sign in (-1, 1):
    left = mx + (lo if sign == 1 else -hi) / 2
    right = mx + (hi if sign == 1 else -lo) / 2
    if left == right:
        circle(left, mz, sd / 2, MINT, 0.20)
        cross(left, mz, 0.7)
    else:
        box(left - sd / 2, mz - sd / 2, right - left + sd, sd, sd / 2, MINT, 0.20, WHITE)
        cross(mx + sign * nominal / 2, mz, 0.55, MINT)
    sx = mx + sign * nominal / 2
    line(sx, mz - sd / 2 - 0.6, sx, 18.6, MINT, 0.14)
horiz(mx - nominal / 2, mx + nominal / 2, 19.6, f"{nominal:g}", MINT, 9.2)
box(mx - mw / 2, mz - mh / 2, mw, mh, corner, MINT, 0.21, WHITE)
cross(mx, mz, 2.3)
mid(mx, 45.3, "01   /   下板 ABC 固定座", 10, MINT, "bold")
mid(mx, 37, f"开窗 {mw:g} × {mh:g}   R{corner:g}", 9.1, MINT, "bold")
mid(164, 13.1, f"孔距 {lo:g} 至 {hi:g}", 9.3, MINT, "bold")
mid(164, 7, "法兰朝外，壁厚 4", 9.3, MINT)
mid(61, 45.6, "02   /   上板一体压条", 9.3, ORANGE, "bold")
mid(62, 6.3, "03   /   线板", 9.3, GREY, "bold")
c.restoreState()
txt(
    12,
    99.5,
    "线板两端各 5 mm 滑入导轨。板厚 4 mm，阀口背挡处厚 5.8 mm。压条与线板留 0.2 mm 间隙。图中省略上板外沿。",
    9.2,
    GREY,
    maxw=200,
)

# Record measured diameters on paper. All port circles match CAD throat sizes.
txt(12, 90, "线板母座", 15.7, NAVY, "bold")
txt(
    59,
    90,
    "V1、V2 均用 XH2.54 2P，凸筋朝上板。十字表示插接轴线，方窗中心比轴线高 0.8 mm。",
    9.5,
    GREY,
    maxw=152,
)
line(12, 85.7, 212, 85.7, NAVY, 0.34)
for x, heading in [
    (15, "位置"),
    (38, "用途"),
    (83, "设备侧接头"),
    (126, "X / Z"),
    (153, "开孔尺寸"),
    (179, "实测值  /  mm"),
]:
    txt(x, 78.7, heading, 9.6, GREY, "bold")
line(12, 75.5, 212, 75.5, LIGHT, 0.27)
use = ("设备电源", "补水泵", "排水 / 循环泵", "排水 / 内循环", "补水 / 浇花")
for i, ((abbr, desc, x), d, z) in enumerate(zip(ports, bores, info["wire_centres_z"])):
    cy = 69.8 - i * 10
    txt(15, cy - 1.15, abbr, 10.2, NAVY, "mono")
    txt(38, cy - 1.15, f"{use[i]}   {volts[i]} V", 9.6, NAVY, maxw=44)
    txt(83, cy - 1.15, ends[i], 9.6, NAVY, maxw=41)
    txt(126, cy - 1.15, f"{x:g} / {z:g}", 9.6, GREY, "mono")
    txt(153, cy - 1.15, f"Ø{d:g}" if i < 3 else "6.2 × 6.2", 9.6, MINT, "black")
    line(179, cy - 2, 207, cy - 2, MID, 0.19)
    line(12, cy - 5, 212, cy - 5, LIGHT, 0.21)
txt(
    12,
    17.8,
    "X 从下板左端量，Z 从背面量。三只圆孔母座均配 DC5521 公头。V1 排水阀 6 V，V2 补水阀 3 V。",
    9.1,
    GREY,
    maxw=200,
)
txt(
    12,
    11.7,
    "电源公头只插 DC IN。FILL 和 DRAIN 只接泵。两只三通阀预留独立驱动，实物未验证。",
    9.1,
    GREY,
    maxw=200,
)
group(
    162,
    "01",
    "先核对比例",
    ["按 100% 实际大小打印，量顶部", "刻线间距。母座以实物为准，", "开窗与卡槽尺寸需试装。"],
)
group(
    132.8,
    "02",
    "选打 T3 磁吸座试片",
    [
        f"两耳对准孔距 {nominal:g} 的十字标记。",
        "试穿后凸台，检查法兰是否贴合。",
        f"耳孔约 {mag['ear_hole_estimate']:g}，按实物选螺丝。",
    ],
)
pitch = f"{lo:g} 至 {hi:g}" if lo != hi else f"{lo:g}"
group(
    103.6,
    "03",
    "核对螺丝和孔距",
    [
        f"每个长槽宽 {sd:g}，总长 {(hi - lo) / 2 + sd:g}。"
        if lo != hi
        else f"两个安装孔直径均为 {sd:g}。",
        f"两孔中心距可调范围 {pitch}。",
        "确认螺头或垫片能压住长槽。",
    ],
)
line(xl, 78.3, xr, 78.3, LIGHT, 0.31)
txt(xl, 70.3, "磁吸座实测值  /  mm", 11.1, NAVY, "bold")
for i, s in enumerate(("两孔中心距", "螺杆外径", "凸台宽 × 高", "背面伸入深度", "法兰宽 × 高")):
    y = 60.5 - i * 11.4
    txt(xl, y, s, 9.6, GREY)
    if "×" in s:
        line(xl + 25, y - 0.8, xl + 40, y - 0.8, MID, 0.19)
        mid(xl + 43, y, "×", 10.4, GREY, "black")
        line(xl + 46, y - 0.8, xr, y - 0.8, MID, 0.19)
    else:
        line(xl + 25, y - 0.8, xr, y - 0.8, MID, 0.19)
c.showPage()
c.save()
r = PdfReader(out)
assert len(r.pages) == 2
for p, terms in zip(
    r.pages,
    (
        ("三探针水控板", "97 × 67 × 10 mm", "50 × 44 × 18 mm", "暂估 M3", "24 g",
         "下板试装纸样", "100 mm", "绝缘隔柱", "下板一体凸台"),
        ("底边试装纸样", "100 mm", "XH2.54", "线板", "上板一体压条", "T3",
         "V1 排水阀 6 V", "V2 补水阀 3 V", f"开窗 {mw:g} × {mh:g}", pitch),
    ),
):
    assert (
        abs(float(p.mediabox.width) / mm - 297) < 0.001
        and abs(float(p.mediabox.height) / mm - 210) < 0.001
    )
    text = p.extract_text()
    assert text.count("DC5521") >= 3
    for term in (*terms, info["version"], "ABC", "12 V", "6 V", "3 V", *(key for key, _, _ in ports)):
        assert term in text, term
print(out, out.stat().st_size)
