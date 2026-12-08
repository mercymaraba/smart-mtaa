import datetime
from fastapi import FastAPI, HTTPException, Form
from fastapi.responses import PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import firebase_admin
from firebase_admin import credentials, firestore

# 1. Initialize Firebase Admin SDK
# Download your serviceAccountKey.json from Firebase Project Settings
cred = credentials.Certificate("serviceAccountKey.json")
firebase_admin.initialize_app(cred)
db = firestore.client()

app = FastAPI()

# Enable CORS so your frontend web app can communicate with this API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# 2. Define the incoming data structures
class ReportModel(BaseModel):
    asset_id: str
    issue: str


class ForwardModel(BaseModel):
    agency: str = ""


@app.post("/api/reports")
async def create_report(report: ReportModel):
    try:
        # Check if the asset actually exists in our registry
        asset_ref = db.collection("assets").document(report.asset_id)
        asset_doc = asset_ref.get()

        if not asset_doc.exists:
            raise HTTPException(status_code=404, detail="Asset ID not recognized")

        # 3. Write a new report record to Firestore
        report_data = {
            "asset_id": report.asset_id,
            "issue": report.issue,
            "timestamp": firestore.SERVER_TIMESTAMP,
            "status": "Pending",
            "channel": "QR",
        }
        db.collection("reports").add(report_data)

        # 4. Update the parent asset's status to alert the dashboard
        asset_ref.update({"status": "Issue Reported"})

        return {"status": "success", "message": "Report logged successfully"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/reports/{report_id}/forward")
async def forward_report(report_id: str, body: ForwardModel):
    try:
        report_ref = db.collection("reports").document(report_id)
        report_doc = report_ref.get()

        if not report_doc.exists:
            raise HTTPException(status_code=404, detail="Report not found")

        if report_doc.to_dict().get("status") == "Resolved":
            raise HTTPException(status_code=400, detail="Report is already resolved")

        report_ref.update({
            "status": "Forwarded",
            "forwarded_to": body.agency[:100],
            "forwarded_at": firestore.SERVER_TIMESTAMP,
        })

        return {"status": "success", "message": "Report forwarded"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/reports/{report_id}/resolve")
async def resolve_report(report_id: str):
    try:
        report_ref = db.collection("reports").document(report_id)
        report_doc = report_ref.get()

        if not report_doc.exists:
            raise HTTPException(status_code=404, detail="Report not found")

        asset_id = report_doc.to_dict().get("asset_id")

        # Mark this report as resolved
        report_ref.update({
            "status": "Resolved",
            "resolved_at": firestore.SERVER_TIMESTAMP,
        })

        # If the asset has no other open reports, set it back to Operational
        open_reports = [
            r for r in db.collection("reports").where("asset_id", "==", asset_id).stream()
            if r.to_dict().get("status") != "Resolved"
        ]
        if len(open_reports) == 0:
            db.collection("assets").document(asset_id).update({"status": "Operational"})

        return {"status": "success", "message": "Report resolved"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ---------- USSD channel (feature phones) ----------

FIRE = ("Fire Emergency", "Moto / Dharura")

# (English name saved in the database, Kiswahili name shown on the phone)
ISSUE_MENUS = {
    "WTR": [
        ("Burst Pipe / Water Leak", "Bomba Limepasuka"),
        ("Dry Tap / Outage", "Hakuna Maji"),
        FIRE,
    ],
    "PWR": [
        ("Transformer / Line Fault", "Hitilafu ya Transfoma"),
        ("Power Outage", "Hakuna Umeme"),
        FIRE,
    ],
    "SAN": [
        ("Overflowing Waste / Skip", "Taka Zimefurika"),
        ("Illegal Dumping", "Utupaji Taka Haramu"),
        FIRE,
    ],
    "LGT": [
        ("Streetlight Out", "Taa Haziwaki"),
        ("Damaged Pole", "Nguzo Imeharibika"),
        FIRE,
    ],
    "SWR": [
        ("Burst Sewage", "Maji Taka Yamepasuka"),
        ("Blocked Drain / Manhole", "Mfereji Umeziba"),
        FIRE,
    ],
    "RD": [
        ("Road Blocked", "Barabara Imefungwa"),
        ("Pothole / Damaged Road", "Shimo Barabarani"),
        FIRE,
    ],
}
GENERIC_MENU = [("Other Fault", "Tatizo Lingine"), FIRE]


def find_asset_id(code: str):
    """Accept a full ID (NBI-WTR-KLM01) or a short code (KLM01)."""
    code = code.strip().upper()
    if not code:
        return None
    for doc in db.collection("assets").stream():
        if doc.id == code or doc.id.endswith("-" + code):
            return doc.id
    return None


@app.post("/ussd", response_class=PlainTextResponse)
async def ussd_callback(
    sessionId: str = Form(default=""),
    serviceCode: str = Form(default=""),
    phoneNumber: str = Form(default=""),
    text: str = Form(default=""),
):
    parts = text.split("*") if text else []
    sw = len(parts) > 0 and parts[0] == "2"

    # Step 0: language menu
    if len(parts) == 0:
        return "CON Smart-Mtaa\n1. English\n2. Kiswahili"

    if parts[0] not in ("1", "2"):
        return "END Invalid choice. Please dial again."

    # Step 1: ask for the code printed on the tag
    if len(parts) == 1:
        if sw:
            return "CON Weka nambari iliyo kwenye kibao (mfano KLM01)"
        return "CON Enter the code on the tag (e.g. KLM01)"

    # Step 2: look up the asset and show the problem menu
    asset_id = find_asset_id(parts[1])
    if asset_id is None:
        if sw:
            return "END Nambari haijapatikana. Jaribu tena."
        return "END Code not found. Please try again."

    asset_type = asset_id.split("-")[1] if "-" in asset_id else ""
    issues = ISSUE_MENUS.get(asset_type, GENERIC_MENU)

    if len(parts) == 2:
        header = "Chagua tatizo:" if sw else "Choose the problem:"
        lines = [
            f"{i + 1}. {names[1] if sw else names[0]}"
            for i, names in enumerate(issues)
        ]
        return "CON " + header + "\n" + "\n".join(lines)

    # Step 3: save the report
    choice = parts[2]
    if not choice.isdigit() or not (1 <= int(choice) <= len(issues)):
        return "END Chaguo si sahihi." if sw else "END Invalid choice."

    issue_text = issues[int(choice) - 1][0]  # always stored in English

    try:
        # The public report holds no personal data
        _, report_ref = db.collection("reports").add({
            "asset_id": asset_id,
            "issue": issue_text,
            "timestamp": firestore.SERVER_TIMESTAMP,
            "status": "Pending",
            "channel": "USSD",
        })
        # The caller's phone number goes in a private collection (see the Firestore rules)
        db.collection("contacts").document(report_ref.id).set({
            "phone": phoneNumber,
            "asset_id": asset_id,
            "created_at": firestore.SERVER_TIMESTAMP,
        })
        db.collection("assets").document(asset_id).update({"status": "Issue Reported"})
    except Exception:
        return "END Hitilafu. Jaribu tena." if sw else "END Error. Please try again."

    if issue_text.startswith("Fire"):
        if sw:
            return "END Ripoti imetumwa. Ikiwa moto unawaka, piga 999 au 112 SASA."
        return "END Report sent. If the fire is burning, call 999 or 112 NOW."

    if sw:
        return "END Asante. Ripoti yako imetumwa kwa kaunti."
    return "END Thank you. Your report has been sent to the county."


# ---------- Landlord portal (rooms in rental buildings and institutions) ----------
# Tenants scan a room QR code and report any problem in the room.
# The landlord assigns it to the caretaker or a fundi and ticks it when fixed.
# Power and water problems the building cannot fix (a KPLC or water company
# outage) are escalated to the Smart-Mtaa team, who forward them to the agency
# and follow up.

from typing import Optional

CATEGORIES = ["power", "water", "plumbing", "electrical", "doors", "security", "cleaning", "other"]
LANDLORD_AGENCIES = {
    "power": "Kenya Power (KPLC)",
    "water": "Nairobi City Water & Sewerage Co.",
}

# Created automatically the first time the landlord page loads
DEMO_PROPERTIES = [
    {
        "id": "PROP-KLM-01",
        "name": "Kilimani Court Apartments",
        "area": "Kilimani, Lenana Road",
        "landlord": "Demo landlord",
        "lat": -1.2905,
        "lng": 36.7990,
        "units": [str(n) for n in range(1, 21)],
    },
    {
        "id": "PROP-WST-01",
        "name": "Woodvale Heights",
        "area": "Westlands, Woodvale Grove",
        "landlord": "Demo landlord",
        "lat": -1.2630,
        "lng": 36.8050,
        "units": [str(n) for n in range(1, 13)],
    },
    {
        "id": "PROP-WST-02",
        "name": "Muthithi Road Hostel",
        "area": "Westlands, Muthithi Road",
        "landlord": "Demo landlord",
        "lat": -1.2668,
        "lng": 36.8088,
        "units": ["A1", "A2", "A3", "A4", "B1", "B2", "B3", "B4"],
    },
]


class UnitReportModel(BaseModel):
    property_id: str
    unit: str
    service: str
    issue: str
    note: str = ""
    channel: str = "QR"


class UnitActionModel(BaseModel):
    # assign, escalate, forward, follow_up, resolve, reopen
    action: str
    assignee: str = ""


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def _iso(value):
    return value.isoformat() if hasattr(value, "isoformat") else None


def _ensure_demo_properties():
    existing = list(db.collection("properties").limit(1).stream())
    if existing:
        return
    for p in DEMO_PROPERTIES:
        db.collection("properties").document(p["id"]).set({
            "name": p["name"],
            "area": p["area"],
            "landlord": p["landlord"],
            "coordinates": firestore.GeoPoint(p["lat"], p["lng"]),
            "units": p["units"],
            "created_at": _now(),
        })


def _property_out(doc):
    d = doc.to_dict()
    c = d.get("coordinates")
    return {
        "id": doc.id,
        "name": d.get("name", doc.id),
        "area": d.get("area", ""),
        "landlord": d.get("landlord", ""),
        "lat": c.latitude if c else None,
        "lng": c.longitude if c else None,
        "units": d.get("units", []),
    }


def _unit_report_out(doc):
    d = doc.to_dict()
    return {
        "id": doc.id,
        "property_id": d.get("property_id"),
        "unit": d.get("unit"),
        "service": d.get("service"),
        "issue": d.get("issue"),
        "note": d.get("note", ""),
        "status": d.get("status"),
        "channel": d.get("channel", "QR"),
        "assignee": d.get("assignee", ""),
        "agency": d.get("agency", ""),
        "follow_ups": d.get("follow_ups", 0),
        "created_at": _iso(d.get("created_at")),
        "assigned_at": _iso(d.get("assigned_at")),
        "escalated_at": _iso(d.get("escalated_at")),
        "forwarded_at": _iso(d.get("forwarded_at")),
        "last_follow_up_at": _iso(d.get("last_follow_up_at")),
        "resolved_at": _iso(d.get("resolved_at")),
    }


@app.get("/api/landlord/properties")
def list_properties():
    try:
        _ensure_demo_properties()
        props = [_property_out(d) for d in db.collection("properties").stream()]
        props.sort(key=lambda p: p["name"])
        return props
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/landlord/reports")
def list_unit_reports(property_id: Optional[str] = None):
    try:
        q = db.collection("unit_reports")
        if property_id:
            q = q.where("property_id", "==", property_id)
        items = [_unit_report_out(d) for d in q.stream()]
        items.sort(key=lambda r: r["created_at"] or "", reverse=True)
        return items[:300]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/landlord/reports")
def create_unit_report(body: UnitReportModel):
    service = body.service.strip().lower()
    if service not in CATEGORIES:
        raise HTTPException(status_code=400, detail="Unknown problem category")

    prop_doc = db.collection("properties").document(body.property_id).get()
    if not prop_doc.exists:
        raise HTTPException(status_code=404, detail="Property not found")

    unit = body.unit.strip()
    if unit not in prop_doc.to_dict().get("units", []):
        raise HTTPException(status_code=400, detail="Room not found in this property")

    issue = body.issue.strip()[:100]
    if not issue:
        raise HTTPException(status_code=400, detail="Choose a problem")

    now = _now()
    try:
        _, ref = db.collection("unit_reports").add({
            "property_id": body.property_id,
            "unit": unit,
            "service": service,
            "issue": issue,
            "note": body.note.strip()[:300],
            # Every report goes to the landlord first
            "status": "Reported",
            "channel": body.channel if body.channel in ("QR", "Landlord") else "QR",
            "follow_ups": 0,
            "created_at": now,
        })
        return {"status": "success", "id": ref.id, "created_at": now.isoformat()}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/landlord/reports/{report_id}/action")
def unit_report_action(report_id: str, body: UnitActionModel):
    ref = db.collection("unit_reports").document(report_id)
    doc = ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Report not found")

    d = doc.to_dict()
    status = d.get("status")
    action = body.action
    now = _now()

    if action == "reopen":
        if status != "Resolved":
            raise HTTPException(status_code=400, detail="Report is still open")
        if d.get("forwarded_at"):
            back = "Sent to agency"
        elif d.get("escalated_at"):
            back = "Escalated"
        elif d.get("assigned_at"):
            back = "Assigned"
        else:
            back = "Reported"
        ref.update({"status": back, "resolved_at": None})
    elif status == "Resolved":
        raise HTTPException(status_code=400, detail="Report is already resolved")
    elif action == "assign":
        who = body.assignee.strip()[:60]
        if not who:
            raise HTTPException(status_code=400, detail="Choose who will fix it")
        update = {"assignee": who, "assigned_at": now}
        if status == "Reported":
            update["status"] = "Assigned"
        ref.update(update)
    elif action == "escalate":
        if d.get("service") not in LANDLORD_AGENCIES:
            raise HTTPException(status_code=400, detail="Only power and water problems can be escalated")
        if d.get("escalated_at"):
            raise HTTPException(status_code=400, detail="Already escalated")
        ref.update({
            "status": "Escalated",
            "agency": LANDLORD_AGENCIES[d.get("service")],
            "escalated_at": now,
        })
    elif action == "forward":
        if not d.get("escalated_at"):
            raise HTTPException(status_code=400, detail="Escalate the problem first")
        ref.update({"status": "Sent to agency", "forwarded_at": now})
    elif action == "follow_up":
        ref.update({"follow_ups": firestore.Increment(1), "last_follow_up_at": now})
    elif action == "resolve":
        ref.update({"status": "Resolved", "resolved_at": now})
    else:
        raise HTTPException(status_code=400, detail="Unknown action")

    return _unit_report_out(ref.get())


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)