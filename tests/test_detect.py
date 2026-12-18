import numpy as np
from rasterio.transform import from_origin
from shapely.geometry import LineString

from lineward import detect, reports


def comp(h, w, veg=True):
    c = {
        k: np.full((h, w), v, np.float32)
        for k, v in {"blue": 0.04, "green": 0.07, "red": 0.05, "nir": 0.35, "swir": 0.18}.items()
    }
    return c


def test_finds_bare_soil_patch_on_the_line():
    h = w = 120
    tf = from_origin(500000, 4500000, 10, 10)
    before, after = comp(h, w), comp(h, w)
    for k, v in {"blue": 0.12, "green": 0.14, "red": 0.17, "nir": 0.22, "swir": 0.30}.items():
        after[k][55:68, 40:60] = v  # 13 x 20 px = 26,000 m² of fresh earth
    lu = LineString([(500000, 4499400), (501200, 4499400)])  # row 60
    inc, hit, inside = detect.detect(
        before, after, lu, lu.buffer(150, cap_style=2), tf, "EPSG:32634", w, h
    )
    assert len(inc) == 1
    i = inc[0]
    assert i["kind"] in ("excavation / bare soil", "new structure or paving")
    assert 20000 < i["area_m2"] < 30000 and i["dist_m"] < 60 and i["level"] in ("critical", "high")


def test_ignores_change_outside_corridor():
    h = w = 120
    tf = from_origin(500000, 4500000, 10, 10)
    before, after = comp(h, w), comp(h, w)
    after["nir"][5:20, 5:20] = 0.1
    lu = LineString([(500000, 4499400), (501200, 4499400)])
    inc, _, _ = detect.detect(
        before, after, lu, lu.buffer(150, cap_style=2), tf, "EPSG:32634", w, h
    )
    assert inc == []


def test_paperwork_mentions_location():
    i = {
        "id": "LW-001",
        "lat": 40.1,
        "lon": 22.9,
        "chainage_km": 1.2,
        "dist_m": 12,
        "kind": "excavation / bare soil",
        "area_m2": 5000,
        "level": "high",
        "score": 60,
    }
    ctx = {"after_date": "2026-07-01", "before_date": "2025-07-01"}
    assert "40.10000" in reports.notice(i, ctx) and "LW-001" in reports.authority_report(i, ctx)
    assert reports.restoration(i, ctx)["topsoil_m3"] == 1500
