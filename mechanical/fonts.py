"""Build local fonts for the optional PDF from Noto CJK SC & Liberation (Linux)."""

from pathlib import Path
import shutil
from fontTools.ttLib import TTFont
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.cu2quPen import Cu2QuPen
from fontTools.pens.ttGlyphPen import TTGlyphPen

here = Path(__file__).resolve().parent
D = here.parent / "build/font"
D.mkdir(parents=True, exist_ok=True)
for w, fn in [("Regular", "msyh.ttc"), ("Bold", "msyhbd.ttc")]:
    f = TTFont("/usr/share/fonts/opentype/noto/NotoSansCJK-" + w + ".ttc", fontNumber=2)
    chars = sorted(
        set(map(ord, "".join(p.read_text(encoding="utf8") for p in here.glob("*.py")) + "Ø×–·，。"))
        | set(range(32, 127))
    )
    cmap = {c: f.getBestCmap()[c] for c in chars if c in f.getBestCmap()}
    order = list(dict.fromkeys([".notdef", *cmap.values()]))
    g = f.getGlyphSet()
    dic = {}
    for name in order:
        pen = TTGlyphPen(None)
        g[name].draw(Cu2QuPen(pen, max_err=0.7, reverse_direction=True))
        dic[name] = pen.glyph()
    out = FontBuilder(f["head"].unitsPerEm, isTTF=True)
    out.setupGlyphOrder(order)
    out.setupCharacterMap(cmap)
    out.setupGlyf(dic)
    out.setupHorizontalMetrics({n: f["hmtx"][n] for n in order})
    out.setupHorizontalHeader(ascent=f["hhea"].ascent, descent=f["hhea"].descent)
    out.setupNameTable(
        {
            "familyName": "Water fit SC",
            "styleName": w,
            "fullName": "Water fit SC " + w,
            "psName": "WaterFitSC-" + w,
            "copyright": f["name"].getDebugName(0),
            "licenseDescription": f["name"].getDebugName(13),
        }
    )
    out.setupOS2(
        sTypoAscender=880,
        sTypoDescender=-120,
        usWinAscent=1160,
        usWinDescent=288,
        usWeightClass=400 if w == "Regular" else 700,
    )
    out.setupPost()
    out.save(D / fn)
for family, target in [("Mono", "consolab.ttf"), ("Sans", "arialbd.ttf")]:
    shutil.copyfile(
        "/usr/share/fonts/truetype/liberation/Liberation" + family + "-Bold.ttf", D / target
    )
