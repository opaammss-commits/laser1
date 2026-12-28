from pathlib import Path
import ezdxf

root = Path("tests/e2e/fixtures")
root.mkdir(parents=True, exist_ok=True)

for filename, width, height in (
    ("profile-smoke.dxf", 100, 50),
    ("profile-smoke-second.dxf", 140, 70),
):
    doc = ezdxf.new("R2013")
    doc.header["$INSUNITS"] = 4
    doc.layers.new("CUT_RED", dxfattribs={"color": 1})
    msp = doc.modelspace()
    msp.add_line((0, 0), (width, 0), dxfattribs={"layer": "CUT_RED"})
    msp.add_line((width, 0), (width, height), dxfattribs={"layer": "CUT_RED"})
    msp.add_line((width, height), (0, height), dxfattribs={"layer": "CUT_RED"})
    msp.add_line((0, height), (0, 0), dxfattribs={"layer": "CUT_RED"})
    output = root / filename
    doc.saveas(output)
    print(f"Created WebView2 DXF fixture: {output.resolve()}")
