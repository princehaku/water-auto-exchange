"""Create slicer-neutral 3MF plates and verify them against the STL originals."""

from itertools import combinations
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

import lib3mf
import numpy as np
import trimesh

OUT = Path(__file__).resolve().parents[1] / "build/water-case-v3.5"
CONTENT = """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>
</Types>"""
RELS = """<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Target="/3D/3dmodel.model" Id="r1"
 Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/>
</Relationships>"""
CORE = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


def placed_mesh(directory, part, x, y, rotate_z):
    mesh = trimesh.load_mesh(directory / (part + ".stl"))
    if part in rotate_z:
        # Exact quarter-turn about the bed normal. Keep the print face down.
        mesh.vertices = np.column_stack(
            (-mesh.vertices[:, 1], mesh.vertices[:, 0], mesh.vertices[:, 2])
        )
        mesh.apply_translation(-mesh.bounds[0])
    mesh.apply_translation((x, y, 0))
    return mesh


def plate(name, positions, *, directory=OUT, bed=220, margin=6, gap=5, rotate_z=()):
    # All transforms are baked into coordinates, including both distinct inserts.
    root = ET.Element("model", unit="millimeter", xmlns=CORE)
    ET.SubElement(root, "metadata", name="Title").text = "WaterAE " + name
    resources = ET.SubElement(root, "resources")
    build = ET.SubElement(root, "build")
    meshes = []
    for i, (part, x, y) in enumerate(positions, 1):
        mesh = placed_mesh(directory, part, x, y, rotate_z)
        meshes.append(mesh)
        obj = ET.SubElement(
            resources, "object", id=str(i), type="model", name=Path(part).stem + "_" + str(i)
        )
        data = ET.SubElement(obj, "mesh")
        verts = ET.SubElement(data, "vertices")
        for a, b, c in mesh.vertices:
            ET.SubElement(verts, "vertex", x=str(a), y=str(b), z=str(c))
        tris = ET.SubElement(data, "triangles")
        for a, b, c in mesh.faces:
            ET.SubElement(tris, "triangle", v1=str(a), v2=str(b), v3=str(c))
        ET.SubElement(build, "item", objectid=str(i))
    path = directory / "plates" / (name + ".3mf")
    path.parent.mkdir(exist_ok=True)
    with ZipFile(path, "w", ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CONTENT)
        z.writestr("_rels/.rels", RELS)
        z.writestr("3D/3dmodel.model", ET.tostring(root, encoding="utf-8", xml_declaration=True))
    # Independently parse the packaged model and verify all triangle indices
    # and coordinates, allowing for the reader's float32 conversion.
    model = lib3mf.get_wrapper().CreateModel()
    reader = model.QueryReader("3mf")
    reader.SetStrictModeActive(True)
    reader.ReadFromFile(str(path))
    assert reader.GetWarningCount() == 0 and model.GetUnit() == lib3mf.ModelUnit.MilliMeter
    items = model.GetBuildItems()
    for mesh in meshes:
        if not items.MoveNext():
            raise ValueError(f"Missing build item in {name}")
        item = items.GetCurrent()
        obj = item.GetObjectResource()
        assert not item.HasObjectTransform()
        assert obj.IsValid() and obj.IsManifoldAndOriented()
        assert np.allclose(
            [v.Coordinates[:] for v in obj.GetVertices()], mesh.vertices, rtol=0, atol=0.00002
        )
        assert np.array_equal([f.Indices[:] for f in obj.GetTriangleIndices()], mesh.faces)
        assert mesh.bounds[0, 2] == 0
        assert np.all(mesh.bounds[0, :2] > margin) and np.all(mesh.bounds[1, :2] < bed - margin)
    if items.MoveNext():
        raise ValueError(f"Extra build item in {name}")
    for a, b in combinations(meshes, 2):
        assert np.any(a.bounds[1] + gap <= b.bounds[0]) or np.any(b.bounds[1] + gap <= a.bounds[0])
    print(name, len(meshes), "verified")


if __name__ == "__main__":
    plate("01_base", [("print/01_base", 10, 10)])
    plate("02_cover", [("print/02_cover", 7.6, 23.6)])
    plate("03_panel", [("print/03_panel", 56, 90)])
    plate("00_ABC_fit", [("test/T3_ABC", 95, 105)])
