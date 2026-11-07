# Smart-Mtaa

Smart-Mtaa lets residents of Nairobi report broken public infrastructure in seconds, and gives the county a live map and analytics to act on those reports.

A citizen scans a QR tag fixed to a public asset such as a water valve, transformer, streetlight, skip, sewer manhole or road point. They pick the problem in Kiswahili or English and send it. People without a smartphone dial a USSD code and type the short code printed on the tag. The report appears on the county dashboard within a second, on a map, at the exact asset, with the responsible agency named.

## The problem

Faults in public infrastructure are often reported late, by phone, with vague locations such as "near the big tree on the road". Several bodies own different assets (water, power, waste, roads, fire), so the county rarely sees one picture of what is broken and where. Residents without smartphones are left out of most digital reporting tools.

## How it works

1. Every public asset gets a unique ID (for example `NBI-WTR-KLM01`, a water valve in Kilimani) and a printed card with a QR code and a short code.
2. A resident scans the QR code and lands on the report page for that exact asset. The page shows only the problems that make sense for that type of asset, plus a fire option.
3. A resident with a basic phone dials the USSD code, picks a language, enters the short code (for example `KLM01`) and chooses the problem.
4. The report is saved and shows up on the county dashboard. The asset's location is already known from the asset registry, so no GPS or smartphone is needed.
5. The county operator sees the asset, the problem and the agency responsible, forwards the report to that agency, and marks it resolved when the fix is done.
6. Every report is stored, so the Analytics tab shows which areas and assets have the most faults and how long fixes take.

## Features

Citizen side
- QR report page in Kiswahili and English, remembering the chosen language
- Problem list adapts to the asset type: water, power, sanitation, streetlight, sewer and roads
- Fire option on every asset, with a clear message to call 999 or 112 first
- USSD reporting for feature phones, in both languages

County dashboard
- Live map of all registered assets with status colours: green for operational, red for waiting for action, amber for forwarded to an agency
- Live alert feed, updated without refreshing
- Each alert names the responsible agency and has a Forward to agency button and a Mark as Resolved button
- Marker returns to green only when every open report on that asset is closed

Analytics tab
- Totals, open and resolved counts, and average time to resolve
- Reports by area, asset type, responsible agency and problem
- Repeat offenders: the assets with the most reports, useful for maintenance planning
- Share of reports arriving by QR scan versus USSD
- Reports per day, with a table view of the same numbers
- Date range filter and a CSV download for use in Power BI or Excel (phone numbers are not included in the export)

## Asset types and responsible agencies

| Tag code | Asset type | Responsible agency shown |
|---|---|---|
| WTR | Water valve or pipeline | Nairobi City Water and Sewerage Company |
| SWR | Sewer manhole | Nairobi City Water and Sewerage Company |
| PWR | Transformer or substation | Kenya Power |
| SAN | Public skip | Nairobi City County, Environment and Sanitation |
| LGT | Streetlight | Nairobi City County, Streetlights |
| RD | Road point | Nairobi City County Roads or KURA |
| Any | Fire | Nairobi County Fire and Disaster Management |

The agency names are a working assumption for the prototype and should be confirmed with the real bodies before any deployment.

## Architecture

```
Smartphone                 Feature phone
scan QR code               dial USSD code
    |                          |
report.html (Vercel)       Africa's Talking
    |                          |
    +-----------+--------------+
                |
        FastAPI backend (Render)
                |
        Firestore database (Firebase)
                |
        dashboard.html (Vercel)
        live map, alerts, analytics
```

## Tech stack

| Part | Technology |
|---|---|
| Citizen page and dashboard | HTML, Tailwind CSS, vanilla JavaScript |
| Map | Leaflet with OpenStreetMap tiles |
| Live updates | Firebase JavaScript SDK, Firestore real time listener |
| Backend | Python, FastAPI, Uvicorn |
| Database | Google Firestore (region africa-south1) |
| USSD | Africa's Talking sandbox |
| Hosting | Vercel for the pages, Render for the API |
| QR cards | Python with qrcode and Pillow |

## Live demo

- Dashboard: https://smart-mtaa-git-main-mercy-maraba.vercel.app/dashboard.html
- Example report page: https://smart-mtaa-git-main-mercy-maraba.vercel.app/report.html?asset=NBI-WTR-KLM01
- USSD (Africa's Talking simulator only): dial `*384*5742#`, then enter a short code such as `KLM01`

The API runs on a free Render plan that sleeps when idle. The first report after a quiet period can take up to a minute. Later requests are fast.

## Project structure

| File | Purpose |
|---|---|
| `report.html` | Citizen report page opened by the QR code |
| `dashboard.html` | County dashboard: live map, alert feed, analytics |
| `main.py` | FastAPI backend: reports, forward, resolve and USSD |
| `assets.json` | Registry of public assets with coordinates |
| `seed.py` | Loads `assets.json` into Firestore |
| `make_qr.py` | Generates the printable QR and USSD cards in `qr_codes/` |
| `requirements.txt` | Python packages for the backend |

## API

| Method and path | What it does |
|---|---|
| `POST /api/reports` | Creates a report. Body: `asset_id` and `issue`. Rejects unknown asset IDs. |
| `POST /api/reports/{id}/forward` | Marks a report as forwarded to an agency. Body: `agency`. |
| `POST /api/reports/{id}/resolve` | Marks a report resolved. Sets the asset back to operational when no open reports remain. |
| `POST /ussd` | Callback for Africa's Talking. Runs the menu and saves the report. |

Data model, in Firestore:
- `assets`: one document per asset, with location and status
- `reports`: asset_id, issue, status (Pending, Forwarded or Resolved), channel (QR or USSD), timestamps, and the agency it was forwarded to

## Run it yourself

1. Create a Firebase project with Firestore, and download a service account key as `serviceAccountKey.json` into the project folder. Never commit this file.
2. Install the packages:
   ```
   pip install -r requirements.txt
   pip install qrcode pillow
   ```
3. Load the assets:
   ```
   python3 seed.py
   ```
4. Start the backend:
   ```
   python3 -m uvicorn main:app --reload
   ```
5. In `report.html` set `ENDPOINT`, and in `dashboard.html` set `API_BASE`, to your backend address. Put your own Firebase web config in `dashboard.html`.
6. Open the pages in a browser, or deploy them to any static host.
7. Generate the QR cards with `python3 make_qr.py` after setting `BASE_URL` in that file to your public address.

To add a new asset, add an entry to `assets.json`, run `seed.py`, add its coordinates to `staticAssets` in `dashboard.html`, and add it to `ASSETS` in `make_qr.py`. The asset type comes from the middle part of the ID (WTR, PWR, SAN, LGT, SWR or RD).

## How a report gets closed

Today the loop is closed by a person. The county operator forwards the report to the responsible agency, learns from the agency that the fault is fixed (by phone, message or a site visit), and then clicks Mark as Resolved. Smart-Mtaa does not connect to the systems of Kenya Power, the water companies or any other agency, and agencies do not send updates back automatically. The average time to resolve shown in Analytics therefore depends on how quickly the operator records the fix.

Planned ways to close the loop automatically
1. Agency logins. Each agency sees only the reports assigned to it and marks them Work started and Fixed. The county sees every update live.
2. One tap links by SMS or email. When a report is forwarded, the agency duty officer receives a message with a link to confirm the fix, with no login or new system needed on their side.
3. Citizen confirmation. The person who reported, or anyone who scans the tag again, is asked whether the fault is fixed. USSD reporters can be asked by SMS. A report would then carry a status such as Verified fixed by a resident, which catches faults that were marked resolved but still exist.
4. Integration with agency ticketing and customer care systems, which depends on agreements with each agency.

## Adopting Smart-Mtaa in another county

The problem is not specific to Nairobi. All 47 counties have a county government, a water and sewerage provider, fire and roads departments, and Kenya Power, which is a national company and already covers every county. The reporting flow, the dashboard, forwarding and analytics work the same way anywhere. Only the data changes.

What is the same in every county
- QR and USSD reporting flow
- Dashboard, forwarding, resolving and analytics
- The asset ID pattern: county prefix, asset type, then place (for example `NBI-WTR-KLM01`)
- Kenya Power as the agency for transformers and power lines

What is specific to Nairobi in this prototype

| Item | Where it is set now | What another county would change |
|---|---|---|
| Asset list and coordinates | `assets.json` and `staticAssets` in `dashboard.html` | Their own assets |
| Agency names | `AGENCIES` in `dashboard.html` | Their own water company and county departments |
| Map centre | One line in `dashboard.html` | Their own centre point |
| ID prefix and web address | `assets.json` and `make_qr.py` | Their own prefix and link |
| USSD shortcode | Africa's Talking | Their own code, or a shared code with a county menu |
| Languages | English and Kiswahili | Local languages where useful |

To set up a new county in this prototype today, create a copy of the project, replace `assets.json`, update `staticAssets`, `AGENCIES` and the map centre in `dashboard.html`, change the prefix and link in `make_qr.py`, and connect a new Firebase project.

The planned next step is true multi-county support: a county settings record in Firestore holding the name, map centre, agencies and languages, assets loaded from the database instead of the page, and every report tagged with its county. Adding a county would then mean adding data, with no code changes.

What a real rollout needs beyond the software
- An asset registry: scouting, tagging and recording the coordinates of each valve, transformer, streetlight and skip. This is the main effort.
- Agreements with the agencies, so that forwarded reports are received and acted on.
- A funding or partnership plan, because USSD sessions are charged by the mobile operators.
- Compliance with the Kenya Data Protection Act for any personal data such as phone numbers.
- A pilot in one ward with the county ICT office before wider use.

## Current limits

This is a hackathon prototype. These points are known and honest:

- USSD runs against the Africa's Talking sandbox simulator. A live code needs a shortcode from a mobile operator, which requires an application and approval.
- Forwarding to an agency changes the report status and records who it was sent to. Automatic SMS or email to the agency is not built yet.
- The dashboard has no operator login. Anyone with the link can use the Forward and Resolve buttons.
- There is no spam or rate limiting on the report endpoint yet.
- Phone numbers from USSD reports are stored with the report so the county can call back. Before any real deployment they should move to a private collection that the public dashboard cannot read.
- The agency names and the coordinates of some assets are working assumptions for the demo.
- The free hosting plan causes a slow first request after idle time.

## Roadmap

1. Operator accounts, so only authorised county staff can forward and resolve
2. Automatic SMS and email to the responsible agency when a report is forwarded
3. A live USSD shortcode through a mobile operator
4. Photo upload on the report page
5. Rate limiting and duplicate detection, so ten people reporting the same burst pipe become one incident
6. Agency logins with their own view of reports assigned to them
7. A full asset registry covering every valve, transformer and streetlight in a ward
8. Multi-county support, with county settings and assets stored in the database so a new county is added with data instead of code
9. A pilot in one ward with a county ICT office and the agencies involved
10. Closing the loop: agency logins, SMS or email links for agencies to confirm a fix, and citizen confirmation that a fault is really fixed

## Author

Mercy Jerobon Maraba, medical laboratory scientist and health data analyst, Kenya.
GitHub: github.com/mercymaraba