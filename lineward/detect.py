"""Find ground disturbance inside a corridor by comparing two Sentinel-2 composites."""

import math

import numpy as np
from pyproj import Transformer
from rasterio.features import rasterize
from scipy import ndimage
from shapely.geometry import LineString, Point, shape
from shapely.ops import transform as stransform


def indices(c):
    """Compute vegetation, bare-soil, built-up and water indices from a composite."""
    with np.errstate(all="ignore"):
        ndvi = (c["nir"] - c["red"]) / (c["nir"] + c["red"])
        bsi = ((c["swir"] + c["red"]) - (c["nir"] + c["blue"])) / (
            (c["swir"] + c["red"]) + (c["nir"] + c["blue"])
        )
        ndbi = (c["swir"] - c["nir"]) / (c["swir"] + c["nir"])
        mndwi = (c["green"] - c["swir"]) / (c["green"] + c["swir"])
        bright = (c["red"] + c["green"] + c["blue"]) / 3
    return {"ndvi": ndvi, "bsi": bsi, "ndbi": ndbi, "mndwi": mndwi, "bright": bright}


def corridor(geojson, crs, buffer_m):
    """Buffer a GeoJSON route into a corridor polygon in the target CRS."""
    g = (
        geojson.get("features", [geojson])[0]
        if geojson.get("type") == "FeatureCollection"
        else geojson
    )
    g = g.get("geometry", g)
    line = shape(g)
    if line.geom_type == "MultiLineString":
        line = LineString([p for part in line.geoms for p in part.coords])
    fwd = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform
    lu = stransform(fwd, line)
    return line, lu, lu.buffer(buffer_m, cap_style=2)


def bbox_for(line, buffer_m, pad=1.4):
    """Return a padded WGS84 bounding box around a buffered route."""
    lat = line.centroid.y
    dlat = buffer_m * pad / 111320
    dlon = buffer_m * pad / (111320 * math.cos(math.radians(lat)))
    x0, y0, x1, y1 = line.bounds
    return (x0 - dlon, y0 - dlat, x1 + dlon, y1 + dlat)


TYPES = [
    ("water / flooding", "mndwi", 0.25),
    ("new structure or paving", "ndbi", 0.12),
    ("excavation / bare soil", "bsi", 0.10),
    ("vegetation clearing", "ndvi", -0.20),
]


def detect(before, after, lu, zone, tf, crs, w, h, min_area=1500, sens=1.0):
    """Find and score ground-disturbance patches between two composites."""
    A, B = indices(before), indices(after)
    d = {k: B[k] - A[k] for k in A}
    inside = rasterize([(zone, 1)], out_shape=(h, w), transform=tf, fill=0, dtype="uint8").astype(
        bool
    )
    valid = inside & np.isfinite(d["ndvi"]) & np.isfinite(d["bsi"])
    s = 1 / sens
    hit = (
        ((-d["ndvi"] > 0.18 * s) & (d["bsi"] > 0.06 * s))
        | (d["bsi"] > 0.14 * s)
        | (d["ndbi"] > 0.14 * s)
        | (-d["ndvi"] > 0.30 * s)
        | (d["mndwi"] > 0.35 * s)
        | (np.abs(d["bright"]) > 0.09 * s)
    ) & valid
    hit = ndimage.binary_opening(hit, iterations=1)
    hit = ndimage.binary_closing(hit, iterations=1)
    lab, n = ndimage.label(hit)
    px = abs(tf.a * tf.e)
    inv = Transformer.from_crs(crs, "EPSG:4326", always_xy=True).transform
    out = []
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        m = lab[sl] == i
        area = float(m.sum() * px)
        if area < min_area:
            continue
        ys, xs = np.nonzero(m)
        cy, cx = ys.mean() + sl[0].start, xs.mean() + sl[1].start
        x, y = tf * (cx + 0.5, cy + 0.5)
        lon, lat = inv(x, y)
        pt = Point(x, y)
        dist = float(lu.distance(pt))
        ch = float(lu.project(pt))
        mag = {k: float(np.nanmean(d[k][sl][m])) for k in d}
        kind = next(
            (t for t, k, thr in TYPES if (mag[k] >= thr if thr > 0 else mag[k] <= thr)),
            "surface change",
        )
        strength = min(
            1.0,
            (abs(mag["ndvi"]) + abs(mag["bsi"]) * 1.5 + abs(mag["ndbi"]) + abs(mag["bright"]) * 4)
            / 1.2,
        )
        prox = max(0.0, 1 - dist / 250)
        score = round(100 * (0.45 * prox + 0.3 * min(1, area / 20000) + 0.25 * strength))
        out.append(
            {
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "area_m2": round(area),
                "dist_m": round(dist),
                "chainage_km": round(ch / 1000, 3),
                "kind": kind,
                "score": score,
                "level": "critical"
                if score >= 70
                else "high"
                if score >= 50
                else "moderate"
                if score >= 30
                else "low",
                "bbox_px": [int(sl[1].start), int(sl[0].start), int(sl[1].stop), int(sl[0].stop)],
                "change": {k: round(v, 3) for k, v in mag.items()},
            }
        )
    out.sort(key=lambda r: -r["score"])
    for k, r in enumerate(out, 1):
        r["id"] = f"LW-{k:03d}"
    return out, hit, inside
