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


# 2. Define the incoming data structure
class ReportModel(BaseModel):
    asset_id: str
    issue: str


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
        }
        db.collection("reports").add(report_data)

        # 4. Update the parent asset's status to alert the dashboard
        asset_ref.update({"status": "Issue Reported"})

        return {"status": "success", "message": "Report logged successfully"}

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

ISSUE_MENUS = {
    "WTR": [
        ("Burst Pipe / Water Leak", "Bomba Limepasuka"),
        ("Dry Tap / Outage", "Hakuna Maji"),
    ],
    "PWR": [
        ("Transformer / Line Fault", "Hitilafu ya Transfoma"),
        ("Power Outage", "Hakuna Umeme"),
    ],
    "SAN": [
        ("Overflowing Skip", "Taka Zimefurika"),
        ("Illegal Dumping", "Utupaji Taka Haramu"),
    ],
    "LGT": [
        ("Streetlight Out", "Taa Haziwaki"),
        ("Damaged Pole", "Nguzo Imeharibika"),
    ],
}


def find_asset_id(code: str):
    """Accept a full ID (NBI-WTR-KLM01) or a short code (KLM01)."""
    code = code.strip().upper()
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

    asset_type = asset_id.split("-")[1]
    issues = ISSUE_MENUS.get(asset_type, ISSUE_MENUS["WTR"])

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
        return "END Invalid choice." if not sw else "END Chaguo si sahihi."

    issue_text = issues[int(choice) - 1][0]  # always stored in English

    try:
        db.collection("reports").add({
            "asset_id": asset_id,
            "issue": issue_text,
            "timestamp": firestore.SERVER_TIMESTAMP,
            "status": "Pending",
            "channel": "USSD",
            "phone": phoneNumber,
        })
        db.collection("assets").document(asset_id).update({"status": "Issue Reported"})
    except Exception:
        return "END Error. Please try again." if not sw else "END Hitilafu. Jaribu tena."

    if sw:
        return "END Asante. Ripoti yako imetumwa kwa kaunti."
    return "END Thank you. Your report has been sent to the county."

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)