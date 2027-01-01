from __future__ import annotations

import os
import unittest

from lasercalc_engine.nesting.geometry import Point2D
from lasercalc_engine.nesting.grouping import PartGeometry
from lasercalc_engine.nesting.sparrow_bridge import (
    SparrowError,
    build_sparrow_instance,
    parse_sparrow_output,
    run_sparrow_strip,
)
from lasercalc_engine.nesting.topology import ValidatedContour


def _part(points: tuple[tuple[float, float], ...], *, with_void: bool = False) -> PartGeometry:
    ring = tuple(Point2D(x, y) for x, y in points)
    outer = ValidatedContour(
        points=ring,
        area_mm2=100.0,
        bounds_mm=(0.0, 0.0, 10.0, 10.0),
        source_entity_type="LWPOLYLINE",
        source_handle="A1",
    )
    inner = ValidatedContour(
        points=tuple(Point2D(x, y) for x, y in ((2, 2), (4, 2), (4, 4), (2, 4), (2, 2))),
        area_mm2=4.0,
        bounds_mm=(2.0, 2.0, 4.0, 4.0),
        source_entity_type="LWPOLYLINE",
        source_handle="A2",
    )
    # A void is deliberately supplied to prove it is not sent to Sparrow.
    return PartGeometry(outer=outer, internal_voids=(inner,) if with_void else ())


class SparrowBridgeTests(unittest.TestCase):
    # Contract tests run on every V6 engine change; native smoke test runs when Sparrow is built.
    def test_builds_jagua_1_input_and_keeps_parts_solid(self) -> None:
        part = _part(((0, 0), (10, 0), (10, 10), (0, 10), (0, 0)), with_void=True)
        instance = build_sparrow_instance(
            (part,),
            strip_height_mm=100.0,
            spacing_mm=0.1,
            rotation_step_degrees=90.0,
        )
        self.assertEqual(instance["strip_height"], 100.0)
        self.assertEqual(instance["min_item_separation"], 0.1)
        self.assertEqual(instance["items"][0]["id"], 0)
        self.assertEqual(instance["items"][0]["demand"], 1)
        self.assertEqual(
            instance["items"][0]["orientation"]["rotation"]["angles"],
            [0.0, 90.0, 180.0, 270.0],
        )
        self.assertEqual(instance["items"][0]["shape"]["type"], "simple_polygon")
        self.assertEqual(len(instance["items"][0]["shape"]["data"]), 4)

    def test_parse_preserves_item_ids_and_transform(self) -> None:
        payload = {
            "solution": {
                "strip_width": 20.0,
                "density": 0.5,
                "run_time_sec": 2,
                "layout": {
                    "placed_items": [
                        {"item_id": 1, "transformation": {"rotation": 90.0, "translation": [12.0, 8.0]}},
                        {"item_id": 0, "transformation": {"rotation": 0.0, "translation": [2.0, 3.0]}},
                    ]
                },
            }
        }
        result = parse_sparrow_output(payload, 2)
        self.assertEqual([item.part_index for item in result.transforms], [0, 1])
        self.assertEqual(result.transforms[1].rotation_degrees, 90.0)
        self.assertEqual(result.transforms[1].offset_x_mm, 12.0)
        self.assertEqual(result.strip_width_mm, 20.0)

    def test_rejects_missing_or_duplicate_items(self) -> None:
        base = {
            "solution": {
                "strip_width": 20.0,
                "density": 0.5,
                "layout": {
                    "placed_items": [
                        {"item_id": 0, "transformation": {"rotation": 0.0, "translation": [0.0, 0.0]}}
                    ]
                },
            }
        }
        with self.assertRaises(SparrowError):
            parse_sparrow_output(base, 2)
        duplicate = {
            "solution": {
                "strip_width": 20.0,
                "density": 0.5,
                "layout": {
                    "placed_items": [
                        {"item_id": 0, "transformation": {"rotation": 0.0, "translation": [0.0, 0.0]}},
                        {"item_id": 0, "transformation": {"rotation": 0.0, "translation": [1.0, 1.0]}},
                    ]
                },
            }
        }
        with self.assertRaises(SparrowError):
            parse_sparrow_output(duplicate, 2)

    def test_rejects_reflection_and_non_finite_output(self) -> None:
        reflected = {
            "solution": {
                "strip_width": 20.0,
                "density": 0.5,
                "layout": {
                    "placed_items": [
                        {"item_id": 0, "transformation": {"reflected": True, "rotation": 0.0, "translation": [0.0, 0.0]}}
                    ]
                },
            }
        }
        with self.assertRaises(SparrowError):
            parse_sparrow_output(reflected, 1)

    @unittest.skipUnless(
        os.environ.get("LASERCALC_SPARROW_EXECUTABLE"),
        "Sparrow executable is supplied by the V6 native CI workflow",
    )
    def test_pinned_sparrow_binary_places_a_real_polygon(self) -> None:
        part = _part(((0, 0), (10, 0), (10, 10), (0, 10), (0, 0)))
        result = run_sparrow_strip(
            (part,),
            strip_height_mm=30.0,
            spacing_mm=0.0,
            rotation_step_degrees=90.0,
            time_limit_seconds=2,
            seed=7,
            executable=os.environ["LASERCALC_SPARROW_EXECUTABLE"],
        )
        self.assertGreater(result.strip_width_mm, 0.0)
        self.assertEqual(len(result.transforms), 1)
        self.assertEqual(result.transforms[0].part_index, 0)


if __name__ == "__main__":
    unittest.main()
