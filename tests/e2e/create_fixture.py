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
    doc.layers.new("ENGRAVE", dxfattribs={"color": 5})
    doc.layers.new("SCORE", dxfattribs={"color": 6})
    doc.layers.new("GUIDE", dxfattribs={"color": 8})
    doc.modelspace().add_lwpolyline(
        [(0, 0), (width, 0), (width, height), (0, height)],
        close=True,
        dxfattribs={"layer": layer},
    )
    # Open vector engraving and a closed score contour must remain attached
    # to the part and survive placement transforms and DXF export.
    doc.modelspace().add_line(
        (5, 5), (width - 5, 5), dxfattribs={"layer": "ENGRAVE"},
    )
    doc.modelspace().add_lwpolyline(
        [(10, 10), (20, 10), (20, 20), (10, 20)],
        close=True, dxfattribs={"layer": "SCORE"},
    )
    # This layer is intentionally ignored only because the UI mapping says so.
    doc.modelspace().add_line(
        (2, 2), (3, 3), dxfattribs={"layer": "GUIDE"},
    )
    output = root / filename
    doc.saveas(output)
    print(f"Created closed Nesting V3 fixture: {output.resolve()}")

nesting_output = root / "nesting-output"
nesting_output.mkdir(parents=True, exist_ok=True)
print(f"Created Nesting V3 output directory: {nesting_output.resolve()}")
