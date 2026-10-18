import argparse
import json
from collections import defaultdict
from pathlib import Path

from shapely import make_valid
from shapely.geometry import mapping, shape
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[2]
ZONES = ROOT / "web" / "public" / "taxi_zones.geojson"
BOROUGHS = ROOT / "web" / "public" / "borough.geojson"
SIMPLIFY_DEGREES = 0.0002
COORDINATE_DECIMALS = 5
GAP_DEGREES = 0.0003
MAX_AREA_DRIFT = 0.01
LOOKUP_ZONE_IDS = range(1, 266)


def round_coordinates(node):
    if isinstance(node, (int, float)):
        return round(node, COORDINATE_DECIMALS)
    return [round_coordinates(child) for child in node]


def dissolve(features: list[dict]):
    shapes = defaultdict(list)
    for feature in features:
        shapes[feature["properties"]["borough"]].append(
            make_valid(shape(feature["geometry"]))
        )
    return {
        borough: unary_union(parts).buffer(GAP_DEGREES).buffer(-GAP_DEGREES)
        for borough, parts in sorted(shapes.items())
    }


def drift(original, simplified) -> float:
    return original.symmetric_difference(simplified).area / original.area


def build(source: Path, target: Path) -> None:
    features = json.loads(source.read_text())["features"]
    dissolved = dissolve(features)
    shapeless = sorted(
        set(LOOKUP_ZONE_IDS) - {int(f["properties"]["LocationID"]) for f in features}
    )
    out = []
    for borough, merged in dissolved.items():
        simplified = merged.simplify(SIMPLIFY_DEGREES, preserve_topology=True)
        change = drift(merged, simplified)
        assert change < MAX_AREA_DRIFT, f"{borough} drifted {change:.2%}"
        geometry = mapping(simplified)
        geometry["coordinates"] = round_coordinates(geometry["coordinates"])
        out.append(
            {
                "type": "Feature",
                "properties": {"borough": borough},
                "geometry": geometry,
            }
        )
        print(f"{borough}: area drift {change:.3%}")
    target.write_text(
        json.dumps({"type": "FeatureCollection", "features": out}, separators=(",", ":"))
    )
    print(f"wrote {target} ({target.stat().st_size:,} bytes, {len(out)} boroughs)")
    print(f"zone ids with no shape, left out: {shapeless}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dissolve taxi zones into boroughs.")
    parser.add_argument("--source", type=Path, default=ZONES)
    parser.add_argument("--target", type=Path, default=BOROUGHS)
    arguments = parser.parse_args(argv)
    build(arguments.source, arguments.target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
