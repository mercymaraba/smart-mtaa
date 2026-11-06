import datetime
from fastapi import FastAPI, HTTPException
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


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)