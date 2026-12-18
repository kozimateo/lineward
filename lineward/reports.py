"""Paperwork for an incident: authority report, encroachment notice and restoration plan. Templates, not legal advice."""

from datetime import date


def _loc(i):
    return f"{i['lat']:.5f}, {i['lon']:.5f} (km {i['chainage_km']:.2f} along the line, {i['dist_m']} m from the centreline)"


def authority_report(i, ctx):
    """Write the incident report for the relevant authority."""
    return f"""INCIDENT REPORT · {i["id"]}
Operator: {ctx.get("operator") or "[operator]"}   Asset: {ctx.get("asset") or "[asset name]"}
Detected: {ctx.get("after_date")} (compared with {ctx.get("before_date")})
Location: {_loc(i)}
Map: https://www.openstreetmap.org/?mlat={i["lat"]}&mlon={i["lon"]}#map=18/{i["lat"]}/{i["lon"]}
Observed: {i["kind"]} over about {i["area_m2"]:,} m² inside the protected corridor.
Risk level: {i["level"].upper()} (score {i["score"]}/100)

Request: please attend and stop any work at this location until the operator has confirmed the depth and position of the line.
Contact: {ctx.get("contact") or "[24/7 control room phone]"}
Source: Sentinel-2 imagery (ESA Copernicus), automated change detection. Verify on site."""


def notice(i, ctx):
    """Write the notice to the landowner or contractor."""
    today = date.today().strftime("%d %B %Y")
    return f"""{ctx.get("operator") or "[Operator legal name]"}
{ctx.get("address") or "[Operator address]"}

{today}

To: The owner / occupier / contractor working at {i["lat"]:.5f}, {i["lon"]:.5f}

NOTICE OF UNAUTHORISED ACTIVITY WITHIN A PIPELINE RIGHT-OF-WAY
Reference: {i["id"]} · {ctx.get("asset") or "[asset]"} · easement {ctx.get("easement") or "[easement / registry reference]"}

Our monitoring shows {i["kind"]} of about {i["area_m2"]:,} m² within the right-of-way of the above asset, first observed on or before {ctx.get("after_date")}.

Under the easement and the applicable pipeline safety law, no excavation, construction, storage, planting of deep-rooted vegetation or change of ground level may take place within the right-of-way without the operator's written consent and a prior utility locate.

We require that you:
1. Stop all work within the right-of-way immediately.
2. Do not backfill, compact or move heavy equipment over the line until our crew has inspected it.
3. Contact us within 48 hours at {ctx.get("contact") or "[phone / email]"}.

We reserve all rights, including recovery of inspection, repair and restoration costs.

{ctx.get("signatory") or "[Name, title]"}
This template must be reviewed by your legal team before it is sent."""


def restoration(i, ctx):
    """Write the restoration request for the incident."""
    a = i["area_m2"]
    topsoil = a * 0.3
    seed = a / 10000 * 30
    steps = [
        (
            "Make safe",
            "Stop work, fence the area, call in a utility locate (one-call) before any digging.",
        ),
        (
            "Inspect the line",
            "Depth-of-cover survey and coating inspection over the disturbed length; check for dents or gouges.",
        ),
        ("Repair", "Recoat or sleeve any damaged section; replace marker posts and warning tape."),
        (
            "Reinstate cover",
            f"Restore minimum depth of cover; about {topsoil:,.0f} m³ of topsoil for a 0.3 m layer over {a:,} m².",
        ),
        (
            "Erosion control",
            f"Silt fence around the edge (about {4 * a**0.5:,.0f} m), straw wattles on slopes.",
        ),
        (
            "Revegetate",
            f"Shallow-rooted seed mix, about {seed:,.0f} kg at 30 kg/ha; no trees within the corridor.",
        ),
        (
            "Verify",
            "Re-run Lineward after 30 and 90 days; close the incident when vegetation index returns to baseline.",
        ),
    ]
    if "structure" in i["kind"]:
        steps.insert(
            2,
            (
                "Removal",
                "Agree removal of the structure or paving with the owner; record encroachment for the registry.",
            ),
        )
    if "water" in i["kind"]:
        steps.insert(
            2,
            (
                "Drainage",
                "Find the water source, pump out, check for washout of cover and buoyancy of the pipe.",
            ),
        )
    return {
        "area_m2": a,
        "topsoil_m3": round(topsoil),
        "seed_kg": round(seed),
        "steps": [{"title": t, "text": x} for t, x in steps],
    }
