"""WaterAE low-voltage GK21 + three-probe controller enclosure, mm. Run from repo root.

X runs right, Y up the wall, Z towards the viewer. All solids are built in
assembly coordinates. Only the individual STL exports are rotated for FDM.
"""

from itertools import combinations, product
from pathlib import Path
import json
import math
import os

import numpy as np
import trimesh
from OCP.BRep import BRep_Tool
from OCP.BRepAlgoAPI import BRepAlgoAPI_Common, BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse
from OCP.BRepBuilderAPI import (
    BRepBuilderAPI_MakeFace,
    BRepBuilderAPI_MakePolygon,
    BRepBuilderAPI_Transform,
)
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.BRepGProp import BRepGProp
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepPrimAPI import (
    BRepPrimAPI_MakeBox,
    BRepPrimAPI_MakeCone,
    BRepPrimAPI_MakeCylinder,
    BRepPrimAPI_MakePrism,
)
from OCP.collections import List_TopoDS_Shape
from OCP.GProp import GProp_GProps
from OCP.Graphic3d import Graphic3d_HTA_CENTER, Graphic3d_VTA_CENTER
from OCP.gp import gp_Ax1, gp_Ax2, gp_Ax3, gp_Dir, gp_Pnt, gp_Trsf, gp_Vec
from OCP.IFSelect import IFSelect_RetDone
from OCP.NCollection import NCollection_String
from OCP.StdPrs import StdPrs_BRepFont, StdPrs_BRepTextBuilder
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Reader, STEPControl_Writer
from OCP.StlAPI import StlAPI_Writer
from OCP.TopAbs import TopAbs_EDGE, TopAbs_SOLID
from OCP.TopExp import TopExp, TopExp_Explorer
from OCP.TopoDS import TopoDS

OUT = Path(__file__).resolve().parents[1] / "build/water-case-v3.5"
# Use the same legends on the cover, the removable panel and the paper template.
PORTS = ("DC IN", "FILL", "DRAIN", "V1", "V2", "ABC")
LEGENDS = ("12V", "12V", "12V", "6V", "3V", "3P")
CONNECTORS = ("DC5521", "DC5521", "DC5521", "XH 2P", "XH 2P", "MAG")
ANCHORS = (30, 58, 86, 114)  # unchanged V3.1 strain-relief mounts
DC_XS = (34.0, 58.0, 82.0)
VALVE_XS = (102.0, 114.0)
WIRE_XS = (*DC_XS, *VALVE_XS)
JACK_Z, JOIN_Z = 31.0, 42.0
KEEPER_GAP = 0.2  # assembled gap at the panel/lid split, one print layer
BORE = 11.4
# Trial XH 2P housing with two short side ears. Axes are independent of
# contact pitch. The front shoulder blocks pull-out, the back stops push-in.
XH_Z = 38.0
XH_WINDOW = 6.2  # width and total height, biased upward for the lock
XH_POCKET = 8.0  # clear width across the two ears
XH_DEPTH = 2.1  # axial depth, between front lip and rear stop
XH_LIP = 0.8  # four layers at 0.2 mm
XH_WIRES = (5.3, 2.9)
XH_FRONT = 2.6
XH_REAR = 8.4
XH_EARS_Y = XH_FRONT + XH_LIP
XH_STOP_Y = XH_EARS_Y + XH_DEPTH
XH_FACE = -2.7
XH_WING_START = 3.5
XH_WING_END = 5.3
PANEL_LEFT, PANEL_RIGHT = 18, 126
OPEN_RIGHT = PANEL_RIGHT - 5
ABC_WALL = 4.0
BORES = (BORE,) * 3 + (None, None)
DEVICE_FEMALE = (True, True, True)
# Approximate ear pitch and hole diameter are user estimates. The wall slot
# has its own print clearance. The rear boss and flange are trial envelopes.
MAG = dict(
    x=150.0, z=27.4, nominal_pitch=19.0, ear_hole_estimate=1.0,
    spacing=(18.0, 20.0), slot_d=1.6, window=(13.2, 4.6), corner=0.6,
    trial_back=(12.0, 4.0), trial_flange=(22.0, 5.8), nut_envelope=3.6,
)
PILOT = 2.6
LID_XY = tuple(product((9, 191), (9, 159)))
# Flat seats are part of the lower shell. No guesses about the PCB hole patterns.
SEATS = {"03_GK21": (7, 111), "04_level": (123, 193)}
SEAT_Y, SEAT_LENGTH, SEAT_TOP = 29, 122, 6.2
SPACER_HEIGHT = 6  # purchased insulating standoffs
# Board bodies only. The right-hand module dimensions come from the listing.
# A tentative M3 screw size does not specify a drilled diameter or hole pattern.
BOARDS = {
    "03_GK21": dict(size_mm=(97, 67, 10), source="measured without cables",
                    mounting_screw_estimate="M3"),
    "04_level": dict(size_mm=(50, 44, 18), source="seller, hand measured",
                     voltage_v=12, net_weight_g=24),
}
BACK, FRONT = 3.2, 52
Z, Y = (0, 0, 1), (0, 1, 0)


def members(shape, kind):
    it = TopExp_Explorer(shape, kind)
    while it.More():
        yield it.Current()
        it.Next()


def shapes(*args):
    result = List_TopoDS_Shape()
    for arg in args:
        result.Append(arg)
    return result


def boolean(op, stock, *tools):
    alg = op()
    alg.SetArguments(shapes(stock))
    alg.SetTools(shapes(*tools))
    alg.Build()
    if not alg.IsDone():
        raise ValueError(f"Failed solid operation {op}")
    alg.SimplifyResult(True, True)
    return alg.Shape()


def cut(stock, *tools):
    return boolean(BRepAlgoAPI_Cut, stock, *tools)


def union(stock, *tools):
    return boolean(BRepAlgoAPI_Fuse, stock, *tools)


def volume(shape):
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    return props.Mass()


def block(x, y, z, dx, dy, dz, r=0):
    shape = BRepPrimAPI_MakeBox(gp_Pnt(x, y, z), dx, dy, dz).Shape()
    if not r:
        return shape
    fillet = BRepFilletAPI_MakeFillet(shape)
    for e in members(shape, TopAbs_EDGE):
        edge = TopoDS.Edge(e)
        a = BRep_Tool.Pnt_s(TopExp.FirstVertex_s(edge))
        b = BRep_Tool.Pnt_s(TopExp.LastVertex_s(edge))
        if abs(a.Z() - b.Z()) > 0.001:
            fillet.Add(r, edge)
    return fillet.Shape()


def cyl(x, y, z, d, h, axis=Z):
    frame = gp_Ax2(gp_Pnt(x, y, z), gp_Dir(*axis))
    return BRepPrimAPI_MakeCylinder(frame, d / 2, h).Shape()


def flare(x, y, z, d, amount, axis=Z):
    frame = gp_Ax2(gp_Pnt(x, y, z), gp_Dir(*axis))
    return BRepPrimAPI_MakeCone(frame, d / 2, d / 2 + amount, amount).Shape()


def slot(x0, x1, y, width, z, depth):
    a, b = x0 + width / 2, x1 - width / 2
    return union(
        block(a, y - width / 2, z, b - a, width, depth),
        cyl(a, y, z, width, depth),
        cyl(b, y, z, width, depth),
    )


def profile(points, z, height):
    poly = BRepBuilderAPI_MakePolygon()
    for x, y in points:
        poly.Add(gp_Pnt(x, y, z))
    poly.Close()
    face = BRepBuilderAPI_MakeFace(poly.Wire()).Face()
    return BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, height)).Shape()


def keyed_guide(stock, top):
    # A full-height ridge in the left guide prevents a left/right swap.
    ridge = profile([(17.4, 3.1), (18.65, 4.35), (18.65, 4.85), (17.4, 6.1)], 2, top - 2)
    return union(stock, ridge)


def pilot(x, y, top, depth):
    return union(cyl(x, y, top - depth, PILOT, depth + 1), flare(x, y, top - 0.5, PILOT, 0.6))


def base():
    shell = cut(
        block(0, 0, 0, 200, 168, FRONT, 10), block(3.2, 3.2, BACK, 193.6, 161.6, FRONT, 6.8)
    )
    ribs, holes = [], []
    for x, y in product((26, 174), (-8, 176)):
        ribs.append(block(x - 11, -16 if y < 0 else 162, 0, 22, 22, 4.8, 6))
        holes.append(slot(x - 4.3, x + 4.3, y, 4.6, -1, 7))
    for x, y in LID_XY:
        # Back each tall post into both walls, leaving no narrow isolated gap.
        ribs.extend(
            [
                cyl(x, y, 2, 11, 50),
                block(2 if x < 100 else 191, y - 4, 2, 7, 8, 50),
                block(x - 4, 2 if y < 84 else 159, 2, 8, 7, 50),
            ]
        )
        holes.append(pilot(x, y, FRONT, 14))
    # C channels, open towards the lid. Slots give 0.30 mm clearance per face.
    # End the slide at the valve lead. An integral 4 mm lower wall carries
    # the magnetic connector, clear of the wiring panel and cover lip.
    ribs.extend(
        [
            block(10, 0, 2, 13, 10, 50),
            block(OPEN_RIGHT, 0, 2, 8, 10, 50),
            block(OPEN_RIGHT, 0, 2, 181 - OPEN_RIGHT, ABC_WALL, 50),
        ]
    )
    holes.extend(
        [
            block(23, -1, BACK, OPEN_RIGHT - 23, 12, 50),
            block(PANEL_LEFT - 0.3, 2.3, BACK, PANEL_RIGHT - PANEL_LEFT + 0.6, 4.6, 50),
        ]
    )
    for left, right in SEATS.values():
        ribs.append(block(left, SEAT_Y, BACK - 0.2, right - left, SEAT_LENGTH,
                          SEAT_TOP - BACK + 0.2, 4))
    # Short 4 mm bridges for 2.5 mm ties. Clamping force is applied to the
    # cable jacket inside the housing, never to PCB terminals.
    # A dedicated anchor behind ABC leads to the right-hand board.
    for x in (*ANCHORS, MAG["x"]):
        top = 23.0 if x == MAG["x"] else 22.4
        ribs.append(block(x - 6, 13, 2, 12, 11, top - 2, 2))
        holes.append(block(x - 7, 16.5, top - 7, 14, 4, 3.6))
    for y in (60, 111):
        ribs.append(block(112.5, y - 5, 2, 9, 10, 11.2, 1.5))
        holes.append(block(115, y - 6, 6.8, 4, 12, 3.4))
    return magnetic_window(keyed_guide(cut(union(shell, *ribs), *holes), FRONT))


def engraving(text, x, y, size, panel=False):
    font = StdPrs_BRepFont()
    paths = [
        os.getenv("CASE_FONT"),
        "C:/Windows/Fonts/arialbd.ttf",
        "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ]
    path = next((p for p in paths if p and Path(p).is_file()), None)
    if not path or not font.Init(NCollection_String(path), size, 0):
        raise ValueError("Set CASE_FONT to the path of a bold sans-serif TTF")
    plane = (
        gp_Ax3(gp_Pnt(x, 3.2, y), gp_Dir(0, -1, 0), gp_Dir(1, 0, 0))
        if panel
        else gp_Ax3(gp_Pnt(x, y, 54.6), gp_Dir(*Z))
    )
    faces = StdPrs_BRepTextBuilder().Perform(
        font, NCollection_String(text), plane, Graphic3d_HTA_CENTER, Graphic3d_VTA_CENTER
    )
    return BRepPrimAPI_MakePrism(faces, gp_Vec(0, -1, 0) if panel else gp_Vec(0, 0, 1)).Shape()


def cover():
    # Overlap the entire rim by 6 mm. 0.4 mm radial running clearance.
    lid = cut(
        block(-2.4, -2.4, 46, 204.8, 172.8, 9.2, 12.4), block(-0.4, -0.4, 45, 200.8, 168.8, 7, 10.4)
    )
    holes = [cyl(x, y, 51, 3.6, 6) for x, y in LID_XY]
    # Align each connector type, voltage/contact count and function to its own exit.
    for x, name, sub, kind in zip((*WIRE_XS, MAG["x"]), PORTS, LEGENDS, CONNECTORS, strict=True):
        valve = name in ("V1", "V2")
        holes += [
            engraving(name, x, 23, 5.6 if valve else 6.1),
            engraving(sub, x, 16, 5.1),
            engraving(kind, x, 10, 3.4 if valve else 4.5),
            slot(x - 2, x + 2, 4.6, 1.4, 54.6, 1),
        ]
    # A long inlet mark and separator identify the input at a glance.
    holes += [slot(26, 42, 29.2, 1.5, 54.6, 1), block(45.4, 7.4, 54.6, 1.2, 20, 1)]
    # Center the water lines and WaterAE as a group on the flat build face.
    holes.extend(
        slot(a, b, y, 2.0, 54.6, 1) for a, b, y in [(60, 74, 94), (56, 78, 89), (60, 74, 84)]
    )
    holes += [engraving("WaterAE", 113.5, 89, 15), engraving("WATER   /   GK21", 100, 72, 6)]
    # The keeper grows from the inner face of the lid in print orientation.
    # Overlap it into the lid so the interface contains no separate solid.
    return union(cut(lid, *holes), panel_stock(upper=True))


def add_xh_capture(stock, upper):
    """A through slot split in Z. Each half admits the wired housing from
    its open edge even with the contacts and wire insulation already fitted.
    The ridge side faces the lid. The rear aperture supports the plastic,
    leaving a continuous path for two insulated wires.
    """
    check(XH_EARS_Y < XH_STOP_Y < XH_REAR - 1.5, "Insufficient rear support")
    check((XH_POCKET - XH_WINDOW) / 2 >= 0.65, "Shoulder too narrow")
    zo, zt = (XH_Z + KEEPER_GAP, FRONT + 0.4) if upper else (32.8, XH_Z)
    stock = union(stock, block(95.8, 6.2, zo, 24.4, XH_REAR - 6.2, zt - zo))
    tools = []
    for x in VALVE_XS:

        def notch(width, ystart, yend, low, high):
            return block(x - width / 2, ystart, XH_Z + low, width, yend - ystart, high - low)

        tools.extend(
            [
                notch(XH_WINDOW, 2.0, XH_EARS_Y + 0.15, -2.3, XH_WINDOW - 2.3),
                notch(XH_POCKET, XH_EARS_Y, XH_STOP_Y, -2.3, XH_WINDOW - 2.3),
                notch(XH_WIRES[0], XH_STOP_Y - 0.1, XH_REAR + 1, -XH_WIRES[1] / 2, XH_WIRES[1] / 2),
            ]
        )
    return cut(stock, *tools)


def panel_stock(upper=False):
    # Ramp down 4 mm only at the valve end. It clears the lid lip while
    # preserving the previous DC/guide coordinates and the left anti-swap key.
    lo, hi = (XH_Z + KEEPER_GAP, FRONT + 0.4) if upper else (BACK, JOIN_Z)
    stock = block(PANEL_LEFT, 2.6, lo, PANEL_RIGHT - PANEL_LEFT, 4, hi - lo)
    poly = (
        [(16, 37), (96, 37), (91, 42), (16, 42)]
        if upper
        else [(95, 38), (128, 38), (128, 43), (90, 43)]
    )
    ramp = rotate_x(profile(poly, -7.0, 5.0), 0, 0, math.pi / 2)
    if upper:
        ramp = shifted(ramp, z=KEEPER_GAP)
    key = profile([(17.5, 2.5), (19.6, 4.6), (17.5, 6.7)], lo - 1, hi - lo + 2)
    return add_xh_capture(cut(stock, key, ramp), upper)


def make_panel():
    """Cable-end nuts slide over the two free wire ends before termination.
    All three DC bores stay intact with the cover removed.
    """
    check(9.8 <= BORE <= 11.8, "Check nut and flange dimensions")
    tools = []
    for x, name, volts in zip(DC_XS, PORTS[:3], LEGENDS[:3], strict=True):
        tools.extend(
            [
                cyl(x, 2, JACK_Z, BORE, 6, Y),
                engraving(name, x, 17.7, 5.0, True),
                engraving(volts, x, 10.6, 4.2, True),
            ]
        )
    for x, tag, volts in zip(VALVE_XS, PORTS[3:5], LEGENDS[3:5], strict=True):
        tools.extend([engraving(tag, x, 30.2, 5.0, True), engraving(volts, x, 23.5, 4.5, True)])
    # Contrasting etched circle around IN, recessed separators and an underline.
    tools.extend(
        [
            cut(cyl(34, 2.2, JACK_Z, 19.8, 1, Y), cyl(34, 2, JACK_Z, 17.2, 2, Y)),
            block(45.4, 2.2, 7.8, 1.2, 1, 31.4),
            block(93.4, 2.2, 8, 1.2, 1, 28),
            block(27, 2.2, 6.2, 14, 1, 1.3),
        ]
    )
    return cut(panel_stock(), *tools)


def rotate_x(shape, y, z, angle):
    tr = gp_Trsf()
    tr.SetRotation(gp_Ax1(gp_Pnt(0, y, z), gp_Dir(1, 0, 0)), angle)
    return BRepBuilderAPI_Transform(shape, tr, True).Shape()


def xz_face(shape):
    """Map planar XY to the panel's XZ plane, through the fixed lower wall at Y=0..4."""
    tr = gp_Trsf()
    tr.SetTranslation(gp_Vec(0, ABC_WALL + 1, 0))
    turned = rotate_x(shape, 0, 0, math.pi / 2)
    return BRepBuilderAPI_Transform(turned, tr, True).Shape()


def magnetic_window(stock):
    """Bore the fixed wall of the base and the upright trial piece identically."""
    x, z = MAG["x"], MAG["z"]
    w, h = MAG["window"]
    lo, hi = MAG["spacing"]
    d, r = MAG["slot_d"], MAG["corner"]
    check(0 < r < min(w, h) / 2 and 0 < lo <= MAG["nominal_pitch"] <= hi,
          "Invalid magnetic dimensions")
    check(MAG["ear_hole_estimate"] < d < MAG["nut_envelope"], "Check screw clearance and bearing")
    check((lo - w - d) / 2 >= 1.5, "Thin slot/window web")
    check((lo - w - MAG["nut_envelope"]) / 2 >= 0.4, "Nut overhangs magnetic window")
    check(
        z - max(h, d) / 2 >= BACK + 3 and z + max(h, d) / 2 <= 43.6,
        "Check distance to the back and cover lip",
    )
    check(
        x + hi / 2 + 3 <= 178 and x - hi / 2 - 3 >= OPEN_RIGHT + 9,
        "Check nut clearance at the right guide and corner post",
    )
    holes = [xz_face(block(x - w / 2, z - h / 2, 0, w, h, ABC_WALL + 2, r))]
    for side in (-1, 1):
        a, b = sorted((x + side * lo / 2, x + side * hi / 2))
        holes.append(
            xz_face(slot(a - d / 2, b + d / 2, z, d, 0, ABC_WALL + 2))
            if a != b
            else cyl(a, -1, z, d, ABC_WALL + 2, Y)
        )
    return cut(stock, *holes)


def magnetic_probes():
    # Keep the assumed rear body independent of the window so a smaller
    # opening fails the fit check instead of silently shrinking the gauge.
    x, z = MAG["x"], MAG["z"]
    w, h = MAG["trial_back"]
    fw, fh = MAG["trial_flange"]
    lo, hi = MAG["spacing"]
    nut = MAG["nut_envelope"]
    gauges = {
        "abc_back": block(x - w / 2, 0, z - h / 2, w, 12, h),
        "abc_flange": block(x - fw / 2, -6.6, z - fh / 2, fw, 6.6, fh),
    }
    # The head/washer envelope must not interfere with the rear boss.
    for side in (-1, 1):
        start = min(x + side * lo / 2, x + side * hi / 2)
        gauges[f"nut_{side}"] = block(
            start - nut / 2, ABC_WALL, z - nut / 2, (hi - lo) / 2 + nut, 4, nut
        )
    return gauges


def check_magnetic_fit(wall):
    x, z = MAG["x"], MAG["z"]
    lo, hi = MAG["spacing"]
    ensure_clear({"wall": wall, **magnetic_probes()})
    for pitch in (lo, MAG["nominal_pitch"], hi):
        for side in (-1, 1):
            probe = cyl(x + side * pitch / 2, -1, z, MAG["slot_d"] - 0.01, ABC_WALL + 2, Y)
            ensure_clear({"wall": wall, "screw": probe})


def xh_gauges(x):
    # Conservative block envelopes for the housing, top rail, rear ears,
    # insulation and forward travel of a detachable valve-side shroud.
    return dict(
        body=block(x - 2.85, XH_FACE, XH_Z - 2, 5.7, XH_WING_START - XH_FACE, 4.0),
        lock=block(x - 2.85, XH_FACE, XH_Z + 2, 5.7, XH_WING_END - XH_FACE, 1.6),
        ears=block(x - 3.75, XH_WING_START, XH_Z - 2, 7.5, XH_WING_END - XH_WING_START, 4.0),
        wires=block(x - 2.2, XH_WING_END, XH_Z - 0.95, 4.4, 26.0, 1.9),
        # Includes the protruding nose in this separate gauge.
        mate=block(x - 5.0, -23.0, XH_Z - 4, 10.0, XH_FACE + 23.0 + 5.0, 8.8),
    )


def shifted(s, y=0, z=0):
    tr = gp_Trsf()
    tr.SetTranslation(gp_Vec(0, y, z))
    return BRepBuilderAPI_Transform(s, tr, True).Shape()


def xh_checks(parts):
    lower, upper = parts["03_panel"], parts["02_cover"]
    for x in VALVE_XS:
        g = xh_gauges(x)
        for shape in (g["body"], g["ears"], g["lock"], g["wires"]):
            # Both sides of the axial clearance envelope.
            for dy in (-0.10, 0.20):
                ensure_clear({"panel": lower, "cover": upper, "fitted": shifted(shape, dy)})
        # The ears must physically hit plastic after available play is
        # exhausted. These tests fail if the holes are simply open tunnels.
        for dy in (-0.35, 0.45):
            for half in (lower, upper):
                touched = volume(BRepAlgoAPI_Common(half, shifted(g["ears"], dy)).Shape())
                check(touched > 0.2, "XH retaining stop absent")
        for lift in (0.5, 2.0, 5.0, 11.0):
            for key in ("body", "lock", "ears", "wires"):
                ensure_clear({"panel": lower, "insertion": shifted(g[key], z=lift)})
                ensure_clear({"cover": shifted(upper, z=lift), "installed": g[key]})
        # Conservative XZ sweep from the panel to beyond the cover-off rim.
        sweep = block(x - 5, -3.5, XH_Z - 4, 10, 25, 72)
        ensure_clear({"base": parts["01_base"], "housing_sweep": sweep})
    for raise_z in (0.4, 6, 26):
        ensure_clear({"lower": lower, "upper": shifted(upper, z=raise_z)})


def panel_checks(parts):
    gauges = magnetic_probes()
    xh_checks(parts)
    # A mating shroud includes the female front section, so test it apart.
    female = {}
    for u in VALVE_XS:
        spec = xh_gauges(u)
        gauges["mate_" + str(u)] = spec.pop("mate")
        female.update({key + str(u): piece for key, piece in spec.items()})
    ensure_clear({**parts, **female})
    for i, u in enumerate(DC_XS):
        # Alternate nuts around any rotation fit inside a circumscribed cylinder.
        gauges["neck" + str(i)] = cyl(u, 2.6, JACK_Z, 11.0, 4, Y)
        gauges["flange" + str(i)] = cyl(u, -0.4, JACK_Z, 16, 3, Y)
        gauges["nut" + str(i)] = cyl(u, 6.6, JACK_Z, 16.6, 4.4, Y)
        gauges["jack" + str(i)] = cyl(u, 11.0, JACK_Z, 11.0, 19, Y)
        gauges["tail" + str(i)] = cyl(u, 30, JACK_Z, 6.0, 8, Y)
        gauges["plug" + str(i)] = cyl(u, -44.4, JACK_Z, 18.0, 44, Y)
    ensure_clear({**parts, **gauges})
    check_magnetic_fit(parts["01_base"])
    sweep = block(PANEL_LEFT, 2.6, BACK, PANEL_RIGHT - PANEL_LEFT, 4, 106)
    ensure_clear({"panel_sweep": sweep, **magnetic_probes()})
    # In addition to the full extraction envelope for ABC, test keeping all
    # jacks installed while sliding the plate in/out. Loose tails are excluded.
    housing = {"base": parts["01_base"]}
    for lift in (0.2, 1, 6, 12, 24.2, 36, 49):
        # Remove lid first, then slide the single wiring panel out of its guides.
        ensure_clear({**housing, "panel": parts["03_panel"],
                      "lid_lift": shifted(parts["02_cover"], z=lift), **female})
        ensure_clear({**housing, "panel_lift": shifted(parts["03_panel"], z=lift)})
    for i, u in enumerate(DC_XS):
        # Bounding boxes covering the full vertical sweep, even between samples.
        ensure_clear(
            {
                "outer": block(u - 8, -0.4, JACK_Z - 8, 16, 3, 75),
                "inner": block(u - 8.3, 6.6, JACK_Z - 8.3, 16.6, 4.4, 75),
                "barrel": block(u - 5.5, 11, JACK_Z - 5.5, 11, 19, 75),
                **housing,
            }
        )
    for i, u in enumerate(DC_XS):
        # Outer plug pull clearance and tool clearance inside the loose panel.
        others = {
            name: s
            for name, s in gauges.items()
            if name.startswith("nut") and name != "nut" + str(i)
        }
        ensure_clear({**others, "tool": cyl(u, 6.6, JACK_Z, 21, 6, Y)})


def abc_coupon():
    """Compact upright coupon, using the same cutter and orientation as the base."""
    left = MAG["x"] - 15
    bottom = MAG["z"] - 8.4  # 19 mm lower on the bed, a whole number of 0.2 mm layers
    solid = union(
        block(left, 0, bottom, 30, 10, 2.4),
        block(left, 0, bottom, 30, ABC_WALL, 14),
    )
    coupon = magnetic_window(solid)
    check_magnetic_fit(coupon)
    return coupon


def check(condition, description):
    if not condition:
        raise ValueError(description)


def ensure_clear(parts):
    for (a, one), (b, two) in combinations(parts.items(), 2):
        intersection = BRepAlgoAPI_Common(one, two)
        check(intersection.IsDone(), f"Intersection failed: {a}, {b}")
        overlap = abs(volume(intersection.Shape()))
        check(overlap < 1e-5, f"{a} intersects {b} by {overlap} mm3")


def mesh_part(name, shape, path, angle=0, *, min_contact=0.6):
    check(BRepCheck_Analyzer(shape).IsValid(), name + " invalid BRep")
    check(len(list(members(shape, TopAbs_SOLID))) == 1, name + " not one solid")
    if angle:
        shape = rotate_x(shape, 0, 0, angle)
    mesher = BRepMesh_IncrementalMesh(shape, 0.025, False, 0.11, True)
    check(mesher.IsDone(), name + " tessellation")
    writer = StlAPI_Writer()
    writer.ASCIIMode = False
    path.parent.mkdir(parents=True, exist_ok=True)
    check(writer.Write(shape, str(path)), name + " STL write")
    mesh = trimesh.load_mesh(path)
    mesh.apply_translation(-mesh.bounds[0])
    mesh.export(path)
    mesh = trimesh.load_mesh(path)
    check(mesh.is_volume and mesh.body_count == 1, name + " STL topology")
    check(np.min(mesh.area_faces) > 1e-10, name + " degenerate triangles")
    check(abs(mesh.volume / volume(shape) - 1) < 0.001, name + " mesh volume")
    check(np.allclose(mesh.bounds[0], 0, atol=0.001), name + " print origin")
    flat = np.all(mesh.triangles[:, :, 2] < 0.001, axis=1)
    check(
        mesh.area_faces[flat].sum() > min_contact * np.prod(mesh.extents[:2]),
        name + " build face too small",
    )
    return dict(
        size_mm=mesh.extents.round(2).tolist(),
        triangles=len(mesh.faces),
        volume_mm3=round(mesh.volume, 2),
        closed=True,
        bodies=1,
    )


def step(parts, path):
    writer = STEPControl_Writer()
    for name, shape in parts.items():
        check(writer.Transfer(shape, STEPControl_AsIs) == IFSelect_RetDone, name)
    check(writer.Write(str(path)) == IFSelect_RetDone, str(path))
    reader = STEPControl_Reader()
    check(reader.ReadFile(str(path)) == IFSelect_RetDone, "STEP import")
    reader.TransferRoots()
    assembly = reader.OneShape()
    check(BRepCheck_Analyzer(assembly).IsValid(), "re-imported STEP")
    check(len(list(members(assembly, TopAbs_SOLID))) == len(parts), "STEP part count")
    check(abs(volume(assembly) - sum(volume(p) for p in parts.values())) < 0.1, "STEP volume")


def build():
    parts = {"01_base": base(), "02_cover": cover(), "03_panel": make_panel()}
    angles = {"01_base": 0, "02_cover": math.pi, "03_panel": math.pi / 2}
    meshes = {
        name: mesh_part(name, shape, OUT / "print" / (name + ".stl"), angles[name])
        for name, shape in parts.items()
    }
    # Centre both boards on 6 mm spacers. Keep the previous wiring space,
    # widening it for the 97 mm GK21. Side exits still require a trial fit.
    boards = {}
    clearance = dict(parts)
    for name, board in BOARDS.items():
        left, right = SEATS[name]
        width, depth, height = board["size_mm"]
        cx, cy = (left + right) / 2, SEAT_Y + SEAT_LENGTH / 2
        bottom = SEAT_TOP + SPACER_HEIGHT
        envelope = (max(right - left - 8, width), 100, 30.8)
        check(width <= right - left and depth <= SEAT_LENGTH, name + " exceeds seat")
        check(depth <= envelope[1] and height <= envelope[2], name + " exceeds clearance")
        boards[name] = dict(
            board,
            centre_xy_mm=(cx, cy),
            bottom_z_mm=bottom,
            seat_size_mm=(right - left, SEAT_LENGTH),
            seat_top_z_mm=SEAT_TOP,
            spacer_height_mm=SPACER_HEIGHT,
            seat_margin_xy_mm=((right - left - width) / 2, (SEAT_LENGTH - depth) / 2),
            clearance_mm=envelope,
        )
        clearance[name + "_space"] = block(cx - envelope[0] / 2, cy - envelope[1] / 2,
                                          bottom, *envelope)
    ensure_clear(clearance)
    # Check driver clearance at the wall lugs with the lid off.
    for x, y in product((26, 174), (-8, 176)):
        clearance[f"lug_{x}_{y}"] = cyl(x, y, 4.8, 10, 58)
    del clearance["02_cover"]
    ensure_clear(clearance)
    backwards = gp_Trsf()
    backwards.SetRotation(
        gp_Ax1(gp_Pnt((PANEL_LEFT + PANEL_RIGHT) / 2, 4.6, 0), gp_Dir(*Z)), math.pi
    )
    wrong = BRepBuilderAPI_Transform(parts["03_panel"], backwards, True).Shape()
    check(
        volume(BRepAlgoAPI_Common(parts["01_base"], wrong).Shape()) > 1,
        "left key should block reversed assembly",
    )
    meshes["T3_ABC"] = mesh_part("T3_ABC", abc_coupon(), OUT / "test" / "T3_ABC.stl")
    step(parts, OUT / "WaterAE_V3.5.step")
    report = {
        "units": "mm",
        "meshes": meshes,
        "version": "WaterAE V3.5",
        "boards": boards,
        "abc_mount": "01_base",
        "abc_wall_mm": ABC_WALL,
        "panel_x": [PANEL_LEFT, PANEL_RIGHT],
        "visible_panel_x": [23, OPEN_RIGHT],
        "bores": BORES,
        "wire_centres_x": WIRE_XS,
        "wire_centre_z": JACK_Z,
        "wire_centres_z": [JACK_Z] * 3 + [XH_Z] * 2,
        "xh": {
            "centres_mm": VALVE_XS,
            "z_mm": XH_Z,
            "window_mm": [XH_WINDOW, XH_WINDOW],
            "wing_slot_width_depth_mm": [XH_POCKET, XH_DEPTH],
            "wire_exit_mm": XH_WIRES,
            "wire_exit_inside_only": True,
            "retention": "short side ears plus rear stop",
            "body_width_height_length_mm": [5.7, 4.0, 8.0],
            "lock_height_included_mm": 5.6,
            "ear_width_depth_mm": [7.5, 1.8],
            "lip_mm": XH_LIP,
            "nose_from_panel_mm": 5.3,
            "trial_mate_width_height_depth_mm": [10, 8.8, 5],
            "fit": "trial only, verify housing shoulders and mating depth",
        },
        "ports": PORTS,
        "legends": LEGENDS,
        "connectors": CONNECTORS,
        "dc_barrel_mm": [5.5, 2.1],
        "magnetic": MAG,
        "jack": "DC-099; panel threaded metal",
        "jack_gauges_mm": {
            "thread_od": 11,
            "flange_od": 16,
            "flange_height": 3,
            "nut_corner_od": 16.6,
            "nut_and_washer_stack": 4.4,
            "rear_body_od": 11,
            "rear_to_y": 30,
            "plug_od": 18,
            "nut_tool_od_loose_plate": 21,
            "pitch": 24,
            "through_panel": 4,
        },
        "device_female": DEVICE_FEMALE,
        "STEP_solids_each": len(parts),
        "print_parts": list(parts),
        "keeper": "integral with 02_cover",
        "keeper_gap_mm": KEEPER_GAP,
        "key_test": "passed",
        "driver_clearance": "passed",
        "magnetic_footprint": "trial, estimated 19 mm ear pitch and 1 mm holes, 4 mm taken as rear height",
        "valve_drive": "enclosure labels only, electrical drive not tested",
        "electrical_test": "not performed",
        "physical_fit": "not verified",
    }

    panel_checks(parts)
    report.update(
        xh_housing_stops="passed",
        xh_mating_envelope="passed",
        panel_extraction="passed",
        interference_test="passed",
        probe_test="passed",
    )
    log = json.dumps(report, indent=2)
    (OUT / "checks.json").write_text(log + "\n", encoding="utf-8")
    print(log)


if __name__ == "__main__":
    build()
