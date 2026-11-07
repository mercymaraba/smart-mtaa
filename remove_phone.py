# One-off cleanup: removes the old "phone" field from reports saved before the privacy fix.
import firebase_admin
from firebase_admin import credentials, firestore

cred = credentials.Certificate("serviceAccountKey.json")
firebase_admin.initialize_app(cred)
db = firestore.client()

cleaned = 0
for doc in db.collection("reports").stream():
    if "phone" in doc.to_dict():
        doc.reference.update({"phone": firestore.DELETE_FIELD})
        cleaned += 1

print("Removed phone numbers from " + str(cleaned) + " reports")