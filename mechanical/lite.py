"""WaterAE Lite. V3.7 by default, single-plate V3.8, V3.9 or V4.0 (--two-mm).

Dimensions are millimetres in the same assembly frame as enclosure.py.
A continuous rear skin closes the housing. Cable ties pass through raised
bridges on the inside, without slots in the back.
"""

import argparse
from dataclasses import dataclass
import json
import math
from itertools import product
from pathlib import Path
import enclosure as e
from enclosure import block, cut, union, cyl, slot, check, shifted

BUILD = Path(__file__).resolve().parents[1] / "build"
WIDTH, HEIGHT = 200.0, 46.0
R = 4.0
TIE_X = (*e.ANCHORS, e.MAG["x"])
TIE_Y = 18.0
TIE_GAP = 2.8
PAD_DEPTH = 0.84
ENGRAVE = 0.26
BAND_WIDTH = 12.0


@dataclass(frozen=True)
class Layout:
    version: str
    depth: float
    ear_x: float
    ear_y: float
    wall: float = 0.86
    # Both faces print against the bed. V4.0 uses eight 0.25 mm layers.
    skin: float = 0.76
    flange: float = 1.3
    rim: float = 1.60
    rail: float = 1.88
    backing: float = 0.0

    @property
    def lid_z(self):
        return HEIGHT + self.skin

    @property
    def positions(self):
        if self == TWO_MM:
            # Leave 4.1 mm or more to the edges of the 256 mm plate.
            return [
                ("print/01_base", 14.0, 5.0),
                ("print/02_cover", 4.1, 128.1),
                ("print/03_panel", 213.1, 136.0),
            ]
        # Split the extra width of the cover between the gaps on the bed.
        delta = self.flange - 1.3
        return [
            ("print/01_base", 14.0, 5.5),
            ("print/02_cover", round(4.7 - 1.5 * delta, 2), round(129.9 - delta, 2)),
            ("print/03_panel", round(212.5 + delta / 2, 2), 136.7),
        ]

    @property
    def out(self):
        return BUILD / f"water-case-v{self.version}-lite"

    @property
    def cy(self):
        # Maintain the same PCB-to-rear-wall distance on either footprint.
        return self.depth - 46

    @property
    def bands(self):
        y = self.cy
        return ((0.2, 118.0, y - 35, y + 23), (114.0, 199.8, y - 24, y + 12))

    @property
    def pads(self):
        return tuple(product((4.0, 196.0), (4.0, self.depth - 4.0)))

    @property
    def lugs(self):
        if self.ear_x:
            return tuple(product((-7.0, WIDTH + 7.0), (19.5, self.depth - 19.5)))
        return tuple(product((26.0, 174.0), (-6.0, self.depth + 6.0)))


STANDARD = Layout("3.7", 136.0, 0.0, 13.0)
SINGLE = Layout("3.8", 119.0, 14.0, 0.0)
REINFORCED = Layout("3.9", 119.0, 14.0, 0.0, wall=1.32, skin=1.32, flange=1.60, rim=1.88)


TWO_MM = Layout(
    "4.0", 119.0, 14.0, 0.0, wall=2.0, skin=2.0, flange=2.4, rim=2.5, rail=2.75, backing=0.30
)


def frame(layout=STANDARD):
    shell = cut(
        block(0, 0, 0, WIDTH, layout.depth, HEIGHT, R),
        block(
            layout.wall,
            layout.wall,
            layout.skin,
            WIDTH - 2 * layout.wall,
            layout.depth - 2 * layout.wall,
            HEIGHT,
            R - layout.wall,
        ),
    )
    # Keep the bottom of the panel slot and all external mating datums.
    # The raised strips stand above the thicker rear face in V4.0.
    ribs = [
        cut(
            block(0, 0, 0, WIDTH, layout.depth, layout.rim, R),
            block(3, 3, -1, WIDTH - 6, layout.depth - 6, 4, 3),
        ),
        # End the spine behind the V2 tie tunnel.
        block(114, 24, 0, 4, layout.depth - 24, layout.rail),
    ]
    holes = []
    for x0, x1, lo, hi in layout.bands:
        for y in (lo, hi):
            ribs.append(block(x0, y, 0, x1 - x0, BAND_WIDTH, layout.rail))
    for x, y in layout.pads:
        # Tangential overlap into both return walls.
        ribs.append(cyl(x, y, 0, 6.85, HEIGHT))
        holes += [
            cyl(x, y, layout.skin, e.PILOT, HEIGHT),
            cyl(x, y, HEIGHT - PAD_DEPTH, 8.6, PAD_DEPTH + 1),
        ]
    for x, y in layout.lugs:
        if layout.ear_x:
            left = -layout.ear_x if x < 0 else WIDTH - 3
            ribs.append(block(left, y - 8, 0, layout.ear_x + 3, 16, 2.6, 4))
        else:
            ribs.append(
                block(x - 8, -layout.ear_y if y < 0 else layout.depth - 3, 0, 16, 16, 2.6, 4)
            )
        holes.append(slot(x - 3.9, x + 3.9, y, 4.6, -1, 6))
    # Keep the original panel datum, the 0.3 clearance and the key.
    ribs += [
        block(16, 0, 0, 7, 8.4, HEIGHT),
        block(121, 0, 0, 7, 8.4, HEIGHT),
        block(16, 0, 0, 112, 7, e.BACK),
        block(136, 0, 0, 28, e.ABC_WALL, HEIGHT),
    ]
    # Side-entry cable ties fit through a 3.6 x 2.8 mm tunnel. Cut
    # each bridge separately so its tunnel cannot cut the rear skin.
    for x in TIE_X:
        bridge = block(x - 4.5, TIE_Y - 4.8, 0, 9, 9.6, layout.skin + TIE_GAP + 1.68, 1)
        channel = block(x - 6, TIE_Y - 1.8, -1, 12, 3.6, 1 + layout.skin + TIE_GAP)
        ribs.append(cut(bridge, channel))
    holes += [block(23, -1, e.BACK, 98, 11, HEIGHT), block(17.7, 2.3, e.BACK, 108.6, 4.6, HEIGHT)]
    solid = cut(union(shell, *ribs), *holes)
    return e.magnetic_window(e.keyed_guide(solid, HEIGHT))


def lid(layout=STANDARD):
    # Face down. A short skirt locates the cover on the light sidewalls.
    edge = HEIGHT - 2.5
    sheet = cut(
        block(
            -layout.flange,
            -layout.flange,
            edge,
            WIDTH + 2 * layout.flange,
            layout.depth + 2 * layout.flange,
            layout.lid_z - edge,
            R + layout.flange,
        ),
        block(-0.4, -0.4, edge - 1, WIDTH + 0.8, layout.depth + 0.8, HEIGHT - edge + 1, R + 0.4),
    )
    keeper = cut(e.panel_stock(upper=True), block(12, -1, HEIGHT + 0.25, 125, 16, 12))
    # The same 0.84 mm pads sit on each recessed post. The pad's
    # 0.6 radial clearance keeps the locating skirt independent of the posts.
    braces = [keeper]
    if layout.backing:
        # Local backing under the recessed legends, clear of the guides,
        # magnetic boss and valve keeper. Preserve 2 mm even at letter floors.
        for x, y, w, d in ((25, 5, 94, 14), (142, 5, 16, 14), (49, 58.5, 92, 16)):
            braces.append(block(x, y, HEIGHT - layout.backing, w, d, layout.backing + 0.2, 1))
    for x, y in layout.pads:
        braces.append(cyl(x, y, HEIGHT - PAD_DEPTH, 7.4, PAD_DEPTH + 0.2))
    for x in (52, 116, 165):
        braces.append(block(x, 12, HEIGHT - 1.96, layout.wall, layout.depth - 19, 2.16))
    for y in (37, layout.depth / 2, layout.depth - 37):
        braces.append(block(4, y, HEIGHT - 1.96, 192, layout.wall, 2.16))
    holes = [cyl(x, y, HEIGHT - 1, 3.6, 5) for x, y in layout.pads]

    def mark(text, x, y, sz):
        return shifted(e.engraving(text, x, y, sz), z=layout.lid_z - ENGRAVE - 54.6)

    for x, name, label in zip((*e.WIRE_XS, e.MAG["x"]), e.PORTS, e.LEGENDS, strict=True):
        holes.extend([mark(name, x, 15, 5.2), mark(label, x, 8.5, 4.5)])
    holes += [
        mark("WaterAE", 108, layout.depth / 2 + 7, 15),
        *[
            slot(a, b, layout.depth / 2 + y, 1.7, layout.lid_z - ENGRAVE, 1)
            for a, b, y in ((55, 69, 12), (51, 73, 7), (55, 69, 2))
        ],
    ]
    return cut(union(sheet, *braces), *holes)


def export(layout=STANDARD):
    parts = {"01_base": frame(layout), "02_cover": lid(layout), "03_panel": e.make_panel()}
    meshes = {}
    for (name, shape), angle in zip(parts.items(), (0, math.pi, math.pi / 2), strict=True):
        meshes[name] = e.mesh_part(
            name,
            shape,
            layout.out / "print" / (name + ".stl"),
            angle,
            min_contact=0.82 if name == "01_base" else 0.6,
        )
        print(name, meshes[name], flush=True)
    return parts, meshes


def verify(parts, layout=STANDARD):
    """Check both body and cable envelopes, plus assembly and removal paths."""
    clearance = dict(parts)
    # Include the panel jacks and their flexible tails when checking the
    # space reserved for the boards. Route these above the PCB leads.
    for x in e.DC_XS:
        clearance[f"jack_{x}"] = cyl(x, 11, e.JACK_Z, 11, 19, e.Y)
        clearance[f"tail_{x}"] = cyl(x, 30, e.JACK_Z, 6, 8, e.Y)
    for x in e.VALVE_XS:
        clearance[f"valve_{x}"] = e.xh_gauges(x)["wires"]
    boards = {}
    for (key, board), (x0, x1, lo, hi) in zip(e.BOARDS.items(), layout.bands, strict=True):
        cx = sum(e.SEATS[key]) / 2
        width, depth, height = board["size_mm"]
        bottom = layout.rail + e.SPACER_HEIGHT
        for y in (layout.cy - depth / 2 + 4, layout.cy + depth / 2 - 4):
            check(any(a + 3 <= y <= a + BAND_WIDTH - 3 for a in (lo, hi)), key + " rail placement")
        check(x0 <= cx - width / 2 and cx + width / 2 <= x1, key + " rail width")
        envelope = (max(e.SEATS[key][1] - e.SEATS[key][0] - 8, width), 86, 30.8)
        check(depth <= envelope[1] and height <= envelope[2], key + " cable space")
        left, front = cx - envelope[0] / 2, layout.cy - envelope[1] / 2
        clearance[key] = block(left, front, bottom, *envelope)
        if layout.ear_x and key == "03_GK21":
            # The front 9 mm of the wiring space lies below the DC jacks.
            check(front + 9 <= layout.cy - depth / 2, "GK21 inside tall zone")
            clearance[key] = cut(clearance[key], block(0, 0, 24, WIDTH, front + 9, HEIGHT))
        boards[key] = dict(
            board,
            centre_xy_mm=(cx, layout.cy),
            bottom_z_mm=bottom,
            clearance_mm=envelope,
            rail_start_y_mm=(lo, hi),
            rail_width_mm=BAND_WIDTH,
            spacer_height_mm=e.SPACER_HEIGHT,
        )
    e.ensure_clear(clearance)
    del clearance["02_cover"]
    for x, y in layout.lugs:
        clearance[f"driver_{x}_{y}"] = cyl(x, y, 2.6, 9, 55)
    e.ensure_clear(clearance)
    for x, y in layout.pads:
        e.ensure_clear({"cover": parts["02_cover"], "screw": cyl(x, y, HEIGHT - 1, 3, 5)})
        e.ensure_clear(
            {"frame": parts["01_base"], "pilot": cyl(x, y, layout.skin, e.PILOT - 0.02, HEIGHT)}
        )
    # Verify the complete rounded rectangle in CAD, including the four
    # blind pilot floors. Only the mounting ears extend beyond it.
    back = block(0, 0, 0, WIDTH, layout.depth, layout.skin, R)
    missing = e.volume(cut(back, parts["01_base"]))
    check(abs(missing) < 1e-5, f"Interrupted rear skin: {missing} mm3")
    if layout in (REINFORCED, TWO_MM):
        # Verify actual material up to the engraving floor. Preserve through
        # holes for the four fasteners and the original 0.4 mm skirt gap.
        skin = block(0, 0, HEIGHT, WIDTH, layout.depth, layout.skin - ENGRAVE, R)
        bolts = [cyl(x, y, HEIGHT - 1, 3.6, 5) for x, y in layout.pads]
        missing = e.volume(cut(skin, *bolts, parts["02_cover"]))
        check(abs(missing) < 1e-5, f"Interrupted cover: {missing} mm3")
        if layout.backing:
            # Translate the complete recess volume to the inner face. The
            # shifted volume must lie inside the backing for every glyph.
            blank = block(0, 0, HEIGHT, WIDTH, layout.depth, layout.skin, R)
            engraving = cut(blank, *bolts, parts["02_cover"])
            check(e.volume(engraving) > 1, "Missing cover legends")
            behind = shifted(engraving, z=-layout.skin)
            check(abs(e.volume(cut(behind, parts["02_cover"]))) < 1e-5, "Thin cover legends")
        # Probe the uninterrupted sidewalls with straight gauges.
        for x in (0, WIDTH - layout.wall):
            side = block(x, 10, 0, layout.wall, layout.depth - 20, HEIGHT)
            check(abs(e.volume(cut(side, parts["01_base"]))) < 1e-5, "Sidewall thickness")
    for x in TIE_X:
        tie = block(x - 9, TIE_Y - 1.25, layout.skin + 0.2, 18, 2.5, 1.2)
        e.ensure_clear({"base": parts["01_base"], "tie": tie})
    e.panel_checks(parts)
    return boards


def build(layout=STANDARD):
    from plates import plate
    from viewer import render

    parts, meshes = export(layout)
    boards = verify(parts, layout)
    e.step(parts, layout.out / f"WaterAE_V{layout.version}-Lite.step")
    report = dict(
        version=f"WaterAE V{layout.version} Lite",
        units="mm",
        meshes=meshes,
        boards=boards,
        abc_mount="01_base",
        abc_wall_mm=e.ABC_WALL,
        magnetic=e.MAG,
        wire_centres_x=e.WIRE_XS,
        wire_centres_z=[e.JACK_Z] * 3 + [e.XH_Z] * 2,
        ports=e.PORTS,
        legends=e.LEGENDS,
        bores=e.BORES,
        device_female=e.DEVICE_FEMALE,
        xh=dict(
            centres_mm=e.VALVE_XS,
            z_mm=e.XH_Z,
            window_mm=(e.XH_WINDOW,) * 2,
            wing_slot_width_depth_mm=(e.XH_POCKET, e.XH_DEPTH),
            wire_exit_mm=e.XH_WIRES,
        ),
        size_mm=(
            WIDTH + 2 * max(layout.flange, layout.ear_x),
            layout.depth + 2 * max(layout.flange, layout.ear_y),
            layout.lid_z,
        ),
        lug_xy_mm=layout.lugs,
        lid_xy_mm=layout.pads,
        wall_mm=layout.wall,
        face_mm=layout.skin,
        keeper_gap_mm=e.KEEPER_GAP,
        open_back=False,
        rear_skin_mm=layout.skin,
        tie_centres_x_mm=TIE_X,
        physical_fit="unverified",
        checked=[
            "continuous rear skin",
            "five internal tie tunnels",
            "STL",
            "STEP",
            "fastener clearance",
            "PCB envelopes",
            "lid removal",
            "panel extraction",
            "XH stops",
            "jack and magnetic fit",
        ],
        view=dict(
            ear=layout.ear_y,
            ear_x=layout.ear_x,
            flange=layout.flange,
            y_max=layout.depth + layout.flange,
            z_max=layout.lid_z,
            engraving_z=layout.lid_z - ENGRAVE,
            title="单盘版 · 一体背板" if layout.ear_x else "快打版 · 一体背板",
        ),
    )
    if layout in (REINFORCED, TWO_MM):
        report["view"]["title"] = "2 mm 单盘版" if layout == TWO_MM else "单盘加强版"
        report["fit_section_z_mm"] = 2.25 if layout == TWO_MM else 1.5
        report["screw_pad_mm"] = layout.skin + PAD_DEPTH
        report["skirt_mm"] = round(layout.flange - 0.4, 2)
    if layout == TWO_MM:
        report["engraving_backing_mm"] = layout.backing
        report["checked"].append("2 mm behind every cover legend")
    if layout.ear_x:
        report["boards"]["03_GK21"]["front_cable_limit_mm"] = dict(y_end=39, z_max=24)
        plate(
            "01_single",
            layout.positions,
            directory=layout.out,
            bed=256,
            margin=4,
            gap=4 if layout == TWO_MM else 5,
            rotate_z={"print/03_panel"},
        )
        report["plate"] = dict(bed_mm=256, positions=layout.positions, rotate_90=["print/03_panel"])
    else:
        plate("01_base", [("print/01_base", 10, 29)], directory=layout.out)
        plate(
            "02_cover_panel",
            [("print/02_cover", 8.7, 17), ("print/03_panel", 56, 164)],
            directory=layout.out,
        )
    (layout.out / "checks.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )
    render(layout.out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--one-plate", action="store_true", help="V3.8 for 256 mm beds")
    mode.add_argument("--reinforced", action="store_true", help="V3.9 reinforced single plate")
    mode.add_argument("--two-mm", action="store_true", help="V4.0 single plate with 2 mm walls")
    args = parser.parse_args()
    layout = REINFORCED if args.reinforced else SINGLE if args.one_plate else STANDARD
    build(TWO_MM if args.two_mm else layout)
