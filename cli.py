"""Lineward from the terminal.

  python cli.py samples/thessaloniki-ring.geojson --buffer 300 --before 2023-05-01 2023-08-31 --after 2026-05-01 2026-08-31
"""
import argparse
import json

from lineward import pipeline


def main():
    p = argparse.ArgumentParser(description="Lineward: detect disturbance inside a corridor from Sentinel-2")
    p.add_argument("corridor", help="GeoJSON LineString / Feature / FeatureCollection")
    p.add_argument("--buffer", type=int, default=150, help="right-of-way half width in metres")
    p.add_argument("--before", nargs=2, metavar=("FROM", "TO")); p.add_argument("--after", nargs=2, metavar=("FROM", "TO"))
    p.add_argument("--max-cloud", type=int, default=25); p.add_argument("--scenes", type=int, default=3)
    p.add_argument("--min-area", type=int, default=1500); p.add_argument("--sensitivity", type=float, default=1.0)
    p.add_argument("--json", metavar="FILE", help="save the full result (incidents + paperwork)")
    a = p.parse_args()
    r = pipeline.run(json.load(open(a.corridor)), a.buffer, a.before, a.after, a.max_cloud, a.scenes, a.min_area, a.sensitivity)
    print(f"\n{r['length_km']} km corridor · ±{r['buffer_m']} m · {r['summary']['count']} incidents ({r['summary']['critical']} critical)")
    for i in r["incidents"][:20]:
        print(f"  {i['id']}  {i['level']:<9} {i['score']:>3}  km {i['chainage_km']:>6.2f}  {i['area_m2']:>7,} m²  {i['kind']}  {i['lat']},{i['lon']}")
    if a.json:
        json.dump({k: v for k, v in r.items() if k not in ("base", "base_before", "overlay")}, open(a.json, "w"), indent=1); print("saved", a.json)


if __name__ == "__main__":
    main()
