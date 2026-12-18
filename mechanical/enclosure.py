"""Low-voltage GK21 + three-probe controller enclosure, mm. Run from repo root.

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
from OCP.BRepBuilderAPI import (BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon,
                               BRepBuilderAPI_Transform)
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.BRepGProp import BRepGProp
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRepPrimAPI import (BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCone,
                             BRepPrimAPI_MakeCylinder, BRepPrimAPI_MakePrism)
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

OUT = Path("build/water-case-v1")
# Update these to match the jacket + sleeve OD, including running clearance.
# A zero in a custom set leaves that cable position solid.
PORTS = ("ANT", "USB", "DC", "FILL", "DRAIN", "ABC")
XS = (30, 58, 86, 114, 142, 170)
BORES = (5, 7, 8.4, 7.4, 7.4, 9.4)
PILOT = 2.6
LID_XY = tuple(product((9, 191), (9, 159)))
# x bounds, post x coordinates, and horizontal strap-slot extents
TRAYS = {
    "03_GK21": ((7, 111), (20, 98), ((31, 53), (65, 87))),
    "04_level": ((123, 193), (134, 182), ((143, 155), (161, 173))),
}
# Optional measured PCB drilling. Each (x, y, diameter) is local to the
# lower-left corner of its tray. Empty by default. Do not infer PCB holes.
PCB_HOLES = {"03_GK21": [], "04_level": []}
BACK, FRONT, MID = 3.2, 52, 27.4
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
    return BRepPrimAPI_MakeCylinder(frame, d/2, h).Shape()


def flare(x, y, z, d, amount, axis=Z):
    frame = gp_Ax2(gp_Pnt(x, y, z), gp_Dir(*axis))
    return BRepPrimAPI_MakeCone(frame, d/2, d/2+amount, amount).Shape()


def slot(x0, x1, y, width, z, depth):
    a, b = x0 + width/2, x1 - width/2
    return union(block(a, y-width/2, z, b-a, width, depth),
                 cyl(a, y, z, width, depth), cyl(b, y, z, width, depth))


def profile(points, z, height):
    poly = BRepBuilderAPI_MakePolygon()
    for x, y in points:
        poly.Add(gp_Pnt(x, y, z))
    poly.Close()
    face = BRepBuilderAPI_MakeFace(poly.Wire()).Face()
    return BRepPrimAPI_MakePrism(face, gp_Vec(0, 0, height)).Shape()


def keyed_guide(stock, top):
    # A full-height ridge in the left guide prevents a left/right swap.
    ridge = profile([(17.4, 3.1), (18.65, 4.35), (18.65, 4.85), (17.4, 6.1)],
                    2, top-2)
    return union(stock, ridge)


def pilot(x, y, top, depth):
    return union(cyl(x, y, top-depth, PILOT, depth+1),
                 flare(x, y, top-0.5, PILOT, 0.6))


def tray(name):
    (x0, x1), studs, slots = TRAYS[name]
    stock = block(x0, 29, 9.2, x1-x0, 122, 3, 4)
    holes = []
    for y in (34, 146):
        holes.extend(cyl(x, y, 9, 3.5, 4) for x in studs)
        holes.extend(slot(a, b, y, 3.6, 9, 4) for a, b in slots)
    for x, y, d in PCB_HOLES[name]:
        if not (2 <= d <= 3.6 and d/2+2 <= x <= x1-x0-d/2-2 and 10+d/2 <= y <= 112-d/2):
            raise ValueError(f"PCB hole near edge or strap slot: {name}, {x}, {y}")
        # Reserve an 8 mm diameter under the tray for head or nut.
        if any(math.dist((x0+x, 29+y), p) < 9.5 for p in product(studs, (34, 146))):
            raise ValueError(f"PCB hardware near support: {name}, {x}, {y}")
        holes.append(cyl(x0+x, 29+y, 9, d, 4))
    return cut(stock, *holes)


def base():
    shell = cut(block(0, 0, 0, 200, 168, FRONT, 10),
                block(3.2, 3.2, BACK, 193.6, 161.6, FRONT, 6.8))
    ribs, holes = [], []
    for x, y in product((26, 174), (-8, 176)):
        ribs.append(block(x-11, -16 if y < 0 else 162, 0, 22, 22, 4.8, 6))
        holes.append(slot(x-4.3, x+4.3, y, 4.6, -1, 7))
    for x, y in LID_XY:
        # Back each tall post into both walls, leaving no narrow isolated gap.
        ribs.extend([cyl(x, y, 2, 11, 50),
                     block(2 if x < 100 else 191, y-4, 2, 7, 8, 50),
                     block(x-4, 2 if y < 84 else 159, 2, 8, 7, 50)])
        holes.append(pilot(x, y, FRONT, 14))
    # C channels, open towards the lid. Slots give 0.30 mm clearance per face.
    for x in (10, 177):
        ribs.append(block(x, 0, 2, 13, 10, 50))
    holes.extend([block(23, -1, BACK, 154, 12, 50),
                  block(17.7, 2.3, BACK, 164.6, 4.6, 50)])
    for _, studs, _ in TRAYS.values():
        for x, y in product(studs, (34, 146)):
            ribs.append(cyl(x, y, 2, 10, 7.2))
            holes.append(pilot(x, y, 9.2, 7.2))
    # Short 4 mm bridges for 2.5 mm ties. Clamping force is applied to the
    # cable jacket inside the housing, never to PCB terminals.
    for x in XS:
        ribs.append(block(x-6, 13, 2, 12, 11, 20.4, 2))
        holes.append(block(x-7, 16.5, 15.4, 14, 4, 3.6))
    for y in (60, 111):
        ribs.append(block(112.5, y-5, 2, 9, 10, 11.2, 1.5))
        holes.append(block(115, y-6, 6.8, 4, 12, 3.4))
    return keyed_guide(cut(union(shell, *ribs), *holes), FRONT)


def engraving(text, x, y, size):
    font = StdPrs_BRepFont()
    paths = [os.getenv("CASE_FONT"), "C:/Windows/Fonts/arialbd.ttf",
             "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
             "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]
    path = next((p for p in paths if p and Path(p).is_file()), None)
    if not path or not font.Init(NCollection_String(path), size, 0):
        raise ValueError("Set CASE_FONT to the path of a bold sans-serif TTF")
    plane = gp_Ax3(gp_Pnt(x, y, 54.6), gp_Dir(*Z))
    faces = StdPrs_BRepTextBuilder().Perform(
        font, NCollection_String(text), plane, Graphic3d_HTA_CENTER, Graphic3d_VTA_CENTER)
    return BRepPrimAPI_MakePrism(faces, gp_Vec(0, 0, 1)).Shape()


def cover():
    # Overlap the entire rim by 6 mm. 0.4 mm radial running clearance.
    lid = cut(block(-2.4, -2.4, 46, 204.8, 172.8, 9.2, 12.4),
              block(-0.4, -0.4, 45, 200.8, 168.8, 7, 10.4))
    holes = [cyl(x, y, 51, 3.6, 6) for x, y in LID_XY]
    for x, name in zip(XS, PORTS):
        holes += [engraving(name, x, 12, 6.2), slot(x-2, x+2, 5.6, 1.4, 54.6, 1)]
    # Three water lines and a recessed wordmark, all on the flat build face.
    holes.extend(slot(a, b, y, 2.0, 54.6, 1)
                 for a, b, y in [(64, 78, 94), (60, 82, 89), (64, 78, 84)])
    holes += [engraving("LuatOS", 111, 89, 15), engraving("WATER   /   GK21", 100, 72, 6)]
    return cut(lid, *holes)


def half(diameters):
    stock = block(18, 2.6, BACK, 164, 4, MID-BACK)
    # Symmetric about Y=4.6, hence a single part can be printed twice.
    tools = [profile([(17.5, 2.5), (19.6, 4.6), (17.5, 6.7)], 2, 26)]
    for x, d in zip(XS, diameters, strict=True):
        if not d:
            continue
        if not 2 <= d <= 9.4:
            raise ValueError("Use 2..9.4 mm or 0 for closed. Larger cables require new tie mounts")
        tools.extend([cyl(x, 2, MID, d, 6, Y),
                      flare(x, 3.2, MID, d, 0.7, (0, -1, 0)),
                      flare(x, 6.0, MID, d, 0.7, Y)])
    return cut(stock, *tools)


def rotate_x(shape, y, z, angle):
    tr = gp_Trsf()
    tr.SetRotation(gp_Ax1(gp_Pnt(0, y, z), gp_Dir(1, 0, 0)), angle)
    return BRepBuilderAPI_Transform(shape, tr, True).Shape()


def fit_coupon():
    # One short section of the exact panel guide and a trial blind screw hole.
    stock = block(10, 0, 0, 13, 10, 17)
    return keyed_guide(cut(stock, block(17.7, 2.3, BACK, 6, 4.6, 16),
                           pilot(14, 5, 17, 14)), 17)


def check(condition, description):
    if not condition:
        raise ValueError(description)


def ensure_clear(parts):
    for (a, one), (b, two) in combinations(parts.items(), 2):
        intersection = BRepAlgoAPI_Common(one, two)
        check(intersection.IsDone(), f"Intersection failed: {a}, {b}")
        overlap = abs(volume(intersection.Shape()))
        check(overlap < 1e-5, f"{a} intersects {b} by {overlap} mm3")


def mesh_part(name, shape, path, angle=0):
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
    check(mesh.area_faces[flat].sum() > 0.6*np.prod(mesh.extents[:2]),
          name + " build face too small")
    return dict(size_mm=mesh.extents.round(2).tolist(), triangles=len(mesh.faces),
                volume_mm3=round(mesh.volume, 2), closed=True, bodies=1)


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
    check(abs(volume(assembly)-sum(volume(p) for p in parts.values())) < 0.1, "STEP volume")


def build():
    common = {"01_base": base(), "02_cover": cover(),
              **{name: tray(name) for name in TRAYS}}
    meshes = {}
    for name, shape in common.items():
        angle = math.pi if name == "02_cover" else 0
        meshes[name] = mesh_part(name, shape, OUT/"print"/(name+".stl"), angle)
    coupon = "00_fit_coupon"
    meshes[coupon] = mesh_part(coupon, fit_coupon(), OUT/"test"/(coupon+".stl"))
    spacer = "06_M3_spacer"
    meshes[spacer] = mesh_part(spacer, cut(cyl(0, 0, 0, 8, 6), cyl(0, 0, -1, 3.5, 8)),
                               OUT/"optional"/(spacer+".stl"))
    sets = {"4port": (0, 0, *BORES[2:]), "6port": BORES}
    # Check board envelopes including connectors up to Z=49 (3 mm below lid).
    clearance = dict(common, comm=block(11, 40, 18.2, 96, 100, 30.8),
                     level=block(127, 40, 18.2, 62, 100, 30.8))
    ensure_clear(clearance)
    # Check tool access to tray screws with cover off, and wall lugs at the rear.
    for _, studs, _ in TRAYS.values():
        for x, y in product(studs, (34, 146)):
            clearance[f"driver_{x}_{y}"] = cyl(x, y, 12.2, 8, 50)
    for x, y in product((26, 174), (-8, 176)):
        clearance[f"lug_{x}_{y}"] = cyl(x, y, 4.8, 10, 58)
    del clearance["02_cover"]
    ensure_clear(clearance)
    for version, bores in sets.items():
        name = "05_"+version+"_half_x2"
        panel = half(bores)
        folder = "print" if version == "4port" else "optional"
        meshes[name] = mesh_part(name, panel, OUT/folder/(name+".stl"), -math.pi/2)
        parts = dict(common, rear=panel, front=rotate_x(panel, 4.6, MID, math.pi))
        # Probe beyond the inner tie mounts, allowing just 0.005 mm radial slack.
        probes = {"probe_"+label: cyl(x, -3, MID, d-0.01, 29, Y)
                  for label, x, d in zip(PORTS, XS, bores) if d}
        ensure_clear({**parts, **probes})
        backwards = gp_Trsf()
        backwards.SetRotation(gp_Ax1(gp_Pnt(100, 4.6, 0), gp_Dir(*Z)), math.pi)
        wrong = BRepBuilderAPI_Transform(panel, backwards, True).Shape()
        check(volume(BRepAlgoAPI_Common(parts["01_base"], wrong).Shape()) > 1,
              "left key should block reversed assembly")
        step(parts, OUT/("GK21_"+version+".step"))
    report = {"units": "mm", "meshes": meshes, "diameters": sets,
              "bores_left_to_right": PORTS, "STEP_solids_each": 6,
              "interference_test": "passed", "probe_test": "passed",
              "key_test": "passed", "driver_clearance": "passed"}
    log = json.dumps(report, indent=2)
    (OUT/"checks.json").write_text(log+"\n", encoding="utf-8")
    print(log)


if __name__ == "__main__":
    build()
