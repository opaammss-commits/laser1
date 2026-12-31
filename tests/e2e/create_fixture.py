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


# Nesting V3 fixtures use closed contours and explicit millimeter units.
for filename, width, height, layer in (
    ("nesting-smoke-a.dxf", 80, 45, "CUT_A"),
    ("nesting-smoke-b.dxf", 65, 55, "CUT_B"),
):
    doc = ezdxf.new("R2013")
    doc.header["$INSUNITS"] = 4
    doc.layers.new(layer, dxfattribs={"color": 3})
    doc.modelspace().add_lwpolyline(
        [(0, 0), (width, 0), (width, height), (0, height)],
        close=True,
        dxfattribs={"layer": layer},
    )
    output = root / filename
    doc.saveas(output)
    print(f"Created closed Nesting V3 fixture: {output.resolve()}")

nesting_output = root / "nesting-output"
nesting_output.mkdir(parents=True, exist_ok=True)
print(f"Created Nesting V3 output directory: {nesting_output.resolve()}")
