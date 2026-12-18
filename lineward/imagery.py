"""Sentinel-2 L2A search and cloud-masked composites from the public Earth Search catalogue (AWS open data, no key)."""

import json
import urllib.request
import warnings
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.warp import reproject, transform_bounds

warnings.filterwarnings("ignore", module="rasterio")

STAC = "https://earth-search.aws.element84.com/v1/search"
BANDS = {
    "blue": "blue",
    "green": "green",
    "red": "red",
    "nir": "nir",
    "swir": "swir16",
    "scl": "scl",
}
CLEAR = {4, 5, 6, 7, 11}  # vegetation, bare, water, unclassified, snow


def search(bbox, start, end, max_cloud=30, limit=40):
    """Search the Sentinel-2 L2A catalogue for scenes over a bounding box."""
    body = {
        "collections": ["sentinel-2-l2a"],
        "bbox": list(bbox),
        "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
        "limit": limit,
        "query": {"eo:cloud_cover": {"lt": max_cloud}},
        "sortby": [{"field": "properties.eo:cloud_cover", "direction": "asc"}],
    }
    req = urllib.request.Request(
        STAC,
        json.dumps(body).encode(),
        {"content-type": "application/json", "User-Agent": "lineward/1.0"},
    )
    feats = json.loads(urllib.request.urlopen(req, timeout=60).read())["features"]

    # keep scenes whose footprint covers the whole area
    def covers(f):
        b = f["bbox"]
        return b[0] <= bbox[0] and b[1] <= bbox[1] and b[2] >= bbox[2] and b[3] >= bbox[3]

    return [f for f in feats if covers(f)] or feats


def grid(bbox, crs, res=10):
    """A fixed UTM grid over the area, shared by every scene so before/after line up pixel for pixel."""
    x0, y0, x1, y1 = transform_bounds("EPSG:4326", crs, *bbox)
    w, h = int(np.ceil((x1 - x0) / res)), int(np.ceil((y1 - y0) / res))
    return from_origin(x0, y1, res, res), w, h


def _read(href, crs, tf, w, h, nearest=False):
    out = np.zeros((h, w), np.float32)
    with rasterio.open(href) as s:
        reproject(
            rasterio.band(s, 1),
            out,
            src_transform=s.transform,
            src_crs=s.crs,
            dst_transform=tf,
            dst_crs=crs,
            resampling=Resampling.nearest if nearest else Resampling.bilinear,
        )
    return out


def scene(item, crs, tf, w, h):
    """Read and reproject the bands of one scene onto the target grid."""
    a = item["assets"]
    with ThreadPoolExecutor(6) as ex:
        res = dict(
            zip(
                BANDS,
                ex.map(lambda k: _read(a[BANDS[k]]["href"], crs, tf, w, h, k == "scl"), BANDS),
                strict=False,
            )
        )
    clear = np.isin(res.pop("scl").astype(int), list(CLEAR))
    for k in res:
        res[k] = np.where(clear, res[k] / 10000.0, np.nan)  # L2A reflectance scale
    return res


def composite(items, crs, tf, w, h, n=3, log=print):
    """Median of the n clearest scenes, per pixel, ignoring clouds and shadows."""
    stacks = {k: [] for k in BANDS if k != "scl"}
    used = []
    for it in items[:n]:
        log(f"  reading {it['id']} ({it['properties']['eo:cloud_cover']:.0f}% cloud)")
        sc = scene(it, crs, tf, w, h)
        for k in stacks:
            stacks[k].append(sc[k])
        used.append(
            {
                "id": it["id"],
                "date": it["properties"]["datetime"][:10],
                "cloud": round(it["properties"]["eo:cloud_cover"], 1),
            }
        )
    with np.errstate(all="ignore"):
        comp = {k: np.nanmedian(np.stack(v), 0) for k, v in stacks.items()}
    return comp, used


def rgb(c, gain=3.2):
    """Render a true-colour image from a composite."""
    im = np.dstack([c["red"], c["green"], c["blue"]]) * gain
    im = np.clip(np.nan_to_num(im, nan=0.0), 0, 1) ** (1 / 1.25)
    return (im * 255).astype(np.uint8)
