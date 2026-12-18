<h1 align="center">Lineward</h1>
<p align="center"><b>Right-of-way watch from orbit.</b><br>Draw a pipeline, power line or road. Lineward compares Sentinel-2 imagery across two dates, finds every disturbance inside the corridor, ranks it, and writes the paperwork to stop it.</p>

![Lineward: incidents along the Thessaloniki ring road corridor](docs/hero.webp)

## What it does

| Step | Lineward |
|---|---|
| **Detect** | Builds cloud-free median composites from Sentinel-2 L2A (10 m, revisit ~5 days) for a baseline window and a latest window, then compares vegetation (NDVI), bare-soil (BSI), built-up (NDBI), water (MNDWI) and brightness inside the right-of-way buffer only. |
| **Rank** | Groups changed pixels into incidents with area, distance from the centreline, kilometre along the line, a type (excavation / bare soil, new structure or paving, vegetation clearing, water or flooding) and a 0–100 risk score. |
| **Alert** | Generates an authority report for police or the control room, with coordinates, map link, size and risk. |
| **Notice** | Drafts a notice of unauthorised activity in the right-of-way, addressed to the landowner or contractor, with your operator, asset and easement details. |
| **Restore** | Produces a restoration plan scaled to the disturbed area: topsoil volume, silt fence length, seed quantity and inspection steps. |

![Lineward console, flat view with the legal notice open](docs/console.webp)

The console is a tilted terrain view of the latest composite with the corridor, the change layer and every incident; a telemetry card; an incident card with before/after chips; a kilometre timeline; and a dock to switch 3D, before/after and the change layer.

## Run

Python 3.11+.

```sh
python -m pip install -r requirements.txt
python run.py            # http://127.0.0.1:8110
```

Click **Run the Thessaloniki demo**, or open **New run** and paste a GeoJSON `LineString` (or load a `.geojson`). Imagery streams from the public [Earth Search](https://earth-search.aws.element84.com/v1) catalogue of Sentinel-2 Cloud-Optimised GeoTIFFs on AWS. No account and no API key are needed.

```sh
python cli.py samples/thessaloniki-ring.geojson --buffer 250 \
  --before 2023-05-01 2023-08-31 --after 2026-05-01 2026-08-31 --json run.json
python -m pytest -q
```

## Demo data

`samples/thessaloniki-ring.geojson` is a hand-traced centreline of the Thessaloniki ring road, where the Flyover upgrade has been under construction since 2023. Comparing summer 2023 with summer 2026 surfaces the construction zones along it.

## Limits

- Sentinel-2 is 10 m per pixel: it catches earthworks, clearings, new pads and structures from roughly 0.1 ha, not a single person or a small hand dig. For minute-level detection, plug commercial imagery, drones or fibre-optic sensing into `lineward/imagery.py`.
- Clouds, snow and seasonal crops cause changes too. Compare the same season in both windows and confirm on site.
- The notice and report are templates, not legal advice. Have counsel review them for your jurisdiction.
- Up to about 30 × 30 km per run; split long lines into segments.

## Data credit

Contains modified Copernicus Sentinel data, processed by ESA. Served via the Registry of Open Data on AWS.

[AGPL-3.0](LICENSE)
