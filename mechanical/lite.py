"""WaterAE V3.7 Lite. Keep the V3.5 jack panel and PCB centres.

Dimensions are millimetres in the same assembly frame as enclosure.py.
A continuous rear skin closes the housing. Cable ties pass through raised
bridges on the inside, without slots in the back.
"""

import json
import math
from itertools import product
from pathlib import Path
import enclosure as e
from enclosure import block, cut, union, cyl, slot, check, shifted

OUT = Path(__file__).resolve().parents[1] / "build/water-case-v3.7-lite"
WIDTH, DEPTH, HEIGHT = 200.0, 136.0, 46.0
WALL = 0.86
R = 4.0
FLANGE = 1.3
SKIN = 0.76
# 0.20 mm first layer and two 0.28 mm layers, included in the seat heights.
REAR_SKIN = 0.76
TIE_X = (*e.ANCHORS, e.MAG["x"])
TIE_Y = 18.0
TIE_GAP = 2.8
PAD_DEPTH = 0.84
ENGRAVE = 0.26
OUTER_Z = HEIGHT + SKIN
EAR = 13.0
PADS = tuple(product((4.0, 196.0), (4.0, DEPTH - 4.0)))
LUGS = tuple(product((26.0, 174.0), (-6.0, DEPTH + 6.0)))
RAIL = 1.88
CY = 90.0
# X range, Y start of lower and upper drill strips.
BANDS = ((0.2, 118.0, 55.0, 113.0), (114.0, 199.8, 66.0, 102.0))
BAND_WIDTH = 12.0


def frame():
    shell = cut(
        block(0, 0, 0, WIDTH, DEPTH, HEIGHT, R),
        block(WALL, WALL, REAR_SKIN, WIDTH - 2 * WALL, DEPTH - 2 * WALL, HEIGHT, R - WALL),
    )
    # The seat height is measured from the outside, just as on V3.6.
    # Reinforcement overlaps the skin without lifting either PCB.
    ribs = [
        cut(block(0, 0, 0, WIDTH, DEPTH, 1.6, R), block(3, 3, -1, WIDTH - 6, DEPTH - 6, 4, 3)),
        # End the spine behind the V2 tie tunnel.
        block(114, 24, 0, 4, DEPTH - 24, RAIL),
    ]
    holes = []
    for x0, x1, lo, hi in BANDS:
        for y in (lo, hi):
            ribs.append(block(x0, y, 0, x1 - x0, BAND_WIDTH, RAIL))
    for x, y in PADS:
        # Tangential overlap into both return walls.
        ribs.append(cyl(x, y, 0, 6.85, HEIGHT))
        holes += [
            cyl(x, y, REAR_SKIN, e.PILOT, HEIGHT),
            cyl(x, y, HEIGHT - PAD_DEPTH, 8.6, PAD_DEPTH + 1),
        ]
    for x, y in LUGS:
        ribs.append(block(x - 8, -EAR if y < 0 else DEPTH - 3, 0, 16, 16, 2.6, 4))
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
        bridge = block(x - 4.5, TIE_Y - 4.8, 0, 9, 9.6, REAR_SKIN + TIE_GAP + 1.68, 1)
        channel = block(x - 6, TIE_Y - 1.8, -1, 12, 3.6, 1 + REAR_SKIN + TIE_GAP)
        ribs.append(cut(bridge, channel))
    holes += [block(23, -1, e.BACK, 98, 11, HEIGHT), block(17.7, 2.3, e.BACK, 108.6, 4.6, HEIGHT)]
    solid = cut(union(shell, *ribs), *holes)
    return e.magnetic_window(e.keyed_guide(solid, HEIGHT))


def lid():
    # Face down. A short skirt locates the cover on the light sidewalls.
    edge = HEIGHT - 2.5
    sheet = cut(
        block(
            -FLANGE,
            -FLANGE,
            edge,
            WIDTH + 2 * FLANGE,
            DEPTH + 2 * FLANGE,
            OUTER_Z - edge,
            R + FLANGE,
        ),
        block(-0.4, -0.4, edge - 1, WIDTH + 0.8, DEPTH + 0.8, HEIGHT - edge + 1, R + 0.4),
    )
    keeper = cut(e.panel_stock(upper=True), block(12, -1, HEIGHT + 0.25, 125, 16, 12))
    # Three extra 0.28 mm layers sit on each recessed post. The pad's
    # 0.6 radial clearance keeps the locating skirt independent of the posts.
    braces = [keeper]
    for x, y in PADS:
        braces.append(cyl(x, y, HEIGHT - PAD_DEPTH, 7.4, PAD_DEPTH + 0.2))
    for x in (52, 116, 165):
        braces.append(block(x, 12, HEIGHT - 1.96, WALL, 117, 2.16))
    for y in (37, 68, 99):
        braces.append(block(4, y, HEIGHT - 1.96, 192, WALL, 2.16))
    holes = [cyl(x, y, HEIGHT - 1, 3.6, 5) for x, y in PADS]

    def mark(text, x, y, sz):
        return shifted(e.engraving(text, x, y, sz), z=OUTER_Z - ENGRAVE - 54.6)

    for x, name, label in zip((*e.WIRE_XS, e.MAG["x"]), e.PORTS, e.LEGENDS, strict=True):
        holes.extend([mark(name, x, 15, 5.2), mark(label, x, 8.5, 4.5)])
    holes += [
        mark("WaterAE", 108, 75, 15),
        *[
            slot(a, b, y, 1.7, OUTER_Z - ENGRAVE, 1)
            for a, b, y in ((55, 69, 80), (51, 73, 75), (55, 69, 70))
        ],
    ]
    return cut(union(sheet, *braces), *holes)


def export():
    parts = {"01_base": frame(), "02_cover": lid(), "03_panel": e.make_panel()}
    meshes = {}
    for (name, shape), angle in zip(parts.items(), (0, math.pi, math.pi / 2), strict=True):
        meshes[name] = e.mesh_part(
            name,
            shape,
            OUT / "print" / (name + ".stl"),
            angle,
            min_contact=0.82 if name == "01_base" else 0.6,
        )
        print(name, meshes[name], flush=True)
    return parts, meshes


def verify(parts):
    """Check both body and cable envelopes, plus assembly and removal paths."""
    clearance = dict(parts)
    boards = {}
    for (key, board), (x0, x1, lo, hi) in zip(e.BOARDS.items(), BANDS, strict=True):
        cx = sum(e.SEATS[key]) / 2
        width, depth, height = board["size_mm"]
        bottom = RAIL + e.SPACER_HEIGHT
        for y in (CY - depth / 2 + 4, CY + depth / 2 - 4):
            check(any(a + 3 <= y <= a + BAND_WIDTH - 3 for a in (lo, hi)), key + " rail placement")
        check(x0 <= cx - width / 2 and cx + width / 2 <= x1, key + " rail width")
        envelope = (max(e.SEATS[key][1] - e.SEATS[key][0] - 8, width), 86, 30.8)
        check(depth <= envelope[1] and height <= envelope[2], key + " cable space")
        clearance[key] = block(cx - envelope[0] / 2, CY - envelope[1] / 2, bottom, *envelope)
        boards[key] = dict(
            board,
            centre_xy_mm=(cx, CY),
            bottom_z_mm=bottom,
            clearance_mm=envelope,
            rail_start_y_mm=(lo, hi),
            rail_width_mm=BAND_WIDTH,
            spacer_height_mm=e.SPACER_HEIGHT,
        )
    e.ensure_clear(clearance)
    del clearance["02_cover"]
    for x, y in LUGS:
        clearance[f"driver_{x}_{y}"] = cyl(x, y, 2.6, 9, 55)
    e.ensure_clear(clearance)
    for x, y in PADS:
        e.ensure_clear({"cover": parts["02_cover"], "screw": cyl(x, y, HEIGHT - 1, 3, 5)})
        e.ensure_clear(
            {"frame": parts["01_base"], "pilot": cyl(x, y, REAR_SKIN, e.PILOT - 0.02, HEIGHT)}
        )
    # Verify the complete rounded rectangle in CAD, including the four
    # blind pilot floors. Only the mounting ears extend beyond it.
    back = block(0, 0, 0, WIDTH, DEPTH, REAR_SKIN, R)
    missing = e.volume(cut(back, parts["01_base"]))
    check(abs(missing) < 1e-5, f"Interrupted rear skin: {missing} mm3")
    for x in TIE_X:
        tie = block(x - 9, TIE_Y - 1.25, REAR_SKIN + 0.2, 18, 2.5, 1.2)
        e.ensure_clear({"base": parts["01_base"], "tie": tie})
    e.panel_checks(parts)
    return boards


def build():
    from plates import plate
    from viewer import render

    parts, meshes = export()
    boards = verify(parts)
    e.step(parts, OUT / "WaterAE_V3.7-Lite.step")
    report = dict(
        version="WaterAE V3.7 Lite",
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
        size_mm=(WIDTH + 2 * FLANGE, DEPTH + 2 * EAR, OUTER_Z),
        lug_xy_mm=LUGS,
        lid_xy_mm=PADS,
        wall_mm=WALL,
        face_mm=SKIN,
        keeper_gap_mm=e.KEEPER_GAP,
        open_back=False,
        rear_skin_mm=REAR_SKIN,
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
            ear=EAR,
            flange=FLANGE,
            y_max=DEPTH + FLANGE,
            z_max=OUTER_Z,
            engraving_z=OUTER_Z - ENGRAVE,
            title="快打版 · 一体背板",
        ),
    )
    (OUT / "checks.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )
    plate("01_base", [("print/01_base", 10, 29)], directory=OUT)
    plate(
        "02_cover_panel", [("print/02_cover", 8.7, 17), ("print/03_panel", 56, 164)], directory=OUT
    )
    render(OUT)


if __name__ == "__main__":
    build()
