from pathlib import Path
import ezdxf

output = Path("tests/e2e/fixtures/profile-smoke.dxf")
output.parent.mkdir(parents=True, exist_ok=True)
doc = ezdxf.new("R2013")
doc.header["$INSUNITS"] = 4
doc.layers.new("CUT_RED", dxfattribs={"color": 1})
msp = doc.modelspace()
msp.add_line((0, 0), (100, 0), dxfattribs={"layer": "CUT_RED"})
msp.add_line((100, 0), (100, 50), dxfattribs={"layer": "CUT_RED"})
msp.add_line((100, 50), (0, 50), dxfattribs={"layer": "CUT_RED"})
msp.add_line((0, 50), (0, 0), dxfattribs={"layer": "CUT_RED"})
doc.saveas(output)
print(f"Created WebView2 DXF fixture: {output.resolve()}")
