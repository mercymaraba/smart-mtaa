import json
import firebase_admin
from firebase_admin import credentials, firestore

# Initialize Firebase SDK
cred = credentials.Certificate("serviceAccountKey.json")
firebase_admin.initialize_app(cred)
db = firestore.client()

def seed_database():
    with open("assets.json", "r") as file:
        assets_data = json.load(file)
        
    for asset in assets_data:
        doc_id = asset["id"]
        
        # Structure payload properly for Firestore GeoPoints
        payload = {
            "asset_type": asset["asset_type"],
            "agency": asset["agency"],
            "location_name": asset["location_name"],
            # Convert dictionary coordinates to native Firestore GeoPoint object
            "coordinates": firestore.GeoPoint(asset["coordinates"]["latitude"], asset["coordinates"]["longitude"]),
            "status": asset["status"],
            "last_inspected": asset["last_inspected"]
        }
        
        # Set doc with the custom Asset ID
        db.collection("assets").document(doc_id).set(payload)
        print(f"Successfully seeded: {doc_id}")

if __name__ == "__main__":
    seed_database()
