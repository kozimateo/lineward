"""One full Lineward run: corridor in, incidents with imagery and paperwork out."""

import base64
import io
from datetime import date, timedelta

import numpy as np
from PIL import Image

from . import detect, imagery, reports


def _png(a, q=None):
    b = io.BytesIO()
    Image.fromarray(a).save(
        b, "PNG" if q is None else "JPEG", **({} if q is None else {"quality": q})
    )
    return (
        "data:image/png;base64," if q is None else "data:image/jpeg;base64,"
    ) + base64.b64encode(b.getvalue()).decode()


def _chip(img, bb, pad=14, size=220):
    h, w = img.shape[:2]
    x0, y0, x1, y1 = bb
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    r = max(x1 - x0, y1 - y0) / 2 + pad
    a = img[int(max(0, cy - r)) : int(min(h, cy + r)), int(max(0, cx - r)) : int(min(w, cx + r))]
    return _png(np.array(Image.fromarray(a).resize((size, size), Image.NEAREST)), 85)


def run(
    geo,
    buffer_m=150,
    before=None,
    after=None,
    max_cloud=25,
    scenes=3,
    min_area=1500,
    sens=1.0,
    ctx=None,
    log=print,
):
    """Monitor a corridor between two date ranges and return incidents and reports."""
    today = date.today()
    after = after or ((today - timedelta(days=60)).isoformat(), today.isoformat())
    before = before or (
        (today - timedelta(days=425)).isoformat(),
        (today - timedelta(days=305)).isoformat(),
    )
    line, _, _ = detect.corridor(geo, "EPSG:4326", 0)
    bbox = detect.bbox_for(line, buffer_m)
    if (bbox[2] - bbox[0]) * (bbox[3] - bbox[1]) > 0.09:
        raise ValueError("Corridor too large for one run (max ~30 x 30 km). Split it.")
    log(f"searching Sentinel-2 · before {before[0]}→{before[1]} · after {after[0]}→{after[1]}")
    bi = imagery.search(bbox, *before, max_cloud)
    ai = imagery.search(bbox, *after, max_cloud)
    if not bi or not ai:
        raise ValueError(
            "No clear scenes in one of the windows. Widen the dates or raise max cloud."
        )
    crs = ai[0]["properties"].get("proj:epsg") or ai[0]["properties"].get("proj:code", "EPSG:32634")
    crs = f"EPSG:{crs}" if isinstance(crs, int) else crs
    tf, w, h = imagery.grid(bbox, crs)
    line, lu, zone = detect.corridor(geo, crs, buffer_m)
    log(f"grid {w}×{h} px at 10 m · {crs}")
    log("before composite")
    bc, bused = imagery.composite(bi, crs, tf, w, h, scenes, log)
    log("after composite")
    ac, aused = imagery.composite(ai, crs, tf, w, h, scenes, log)
    inc, hit, inside = detect.detect(bc, ac, lu, zone, tf, crs, w, h, min_area, sens)
    log(f"{len(inc)} incidents")
    brgb, argb = imagery.rgb(bc), imagery.rgb(ac)
    over = np.zeros((h, w, 4), np.uint8)
    over[hit] = (255, 59, 48, 200)
    edge = inside ^ np.pad(inside, 1)[2:, 1:-1] | inside ^ np.pad(inside, 1)[1:-1, 2:]
    over[edge & ~hit] = (255, 255, 255, 70)
    pix = [list(~tf * lu.interpolate(t).coords[0]) for t in np.linspace(0, lu.length, 120)]
    c = dict(
        before_date=bused[-1]["date"] if bused else before[1],
        after_date=aused[0]["date"] if aused else after[1],
        **(ctx or {}),
    )
    for i in inc:
        i["before_chip"] = _chip(brgb, i["bbox_px"])
        i["after_chip"] = _chip(argb, i["bbox_px"])
        i["report"] = reports.authority_report(i, c)
        i["notice"] = reports.notice(i, c)
        i["restoration"] = reports.restoration(i, c)
    return {
        "name": (geo.get("features") or [{}])[0].get("properties", {}).get("name")
        if geo.get("features")
        else None,
        "size": [w, h],
        "crs": crs,
        "buffer_m": buffer_m,
        "length_km": round(lu.length / 1000, 2),
        "bbox": bbox,
        "corridor_px": pix,
        "before": {"window": before, "scenes": bused},
        "after": {"window": after, "scenes": aused},
        "base": _png(argb, 88),
        "base_before": _png(brgb, 88),
        "overlay": _png(over),
        "incidents": inc,
        "summary": {
            "count": len(inc),
            "critical": sum(i["level"] == "critical" for i in inc),
            "high": sum(i["level"] == "high" for i in inc),
            "disturbed_m2": sum(i["area_m2"] for i in inc),
        },
    }
