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
app=FastAPI()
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
            "status": "Pending"
        }
        db.collection("reports").add(report_data)

        # 4. Update the parent asset's status to alert the dashboard
        asset_ref.update({"status": "Issue Reported"})

        return {"status": "success", "message": "Report logged successfully"}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)