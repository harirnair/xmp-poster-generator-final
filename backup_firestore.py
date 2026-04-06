import firebase_admin
from firebase_admin import credentials, firestore
import os

# CONFIG
JSON_FILE = "airockstar-firebase-adminsdk-fbsvc-ac9ab9ba0d.json"
SOURCE_COLLECTION = "outputVideos"
TARGET_COLLECTION = "rockstarcollection"

def main():
    if not os.path.exists(JSON_FILE):
        print(f"Error: {JSON_FILE} not found.")
        return

    # Initialize Firebase
    cred = credentials.Certificate(JSON_FILE)
    firebase_admin.initialize_app(cred)
    db = firestore.client()

    print(f"--- Starting Migration from '{SOURCE_COLLECTION}' to '{TARGET_COLLECTION}' ---")

    # Get all documents from source
    source_ref = db.collection(SOURCE_COLLECTION)
    docs = source_ref.stream()

    count = 0
    for doc in docs:
        data = doc.to_dict()
        doc_id = doc.id
        
        print(f"Moving doc: {doc_id} ...", end=" ")
        
        # 1. Write to target collection
        db.collection(TARGET_COLLECTION).document(doc_id).set(data)
        
        # 2. Delete from source collection
        source_ref.document(doc_id).delete()
        
        print("Done.")
        count += 1

    print(f"--- Migration Completed. {count} documents moved. ---")

if __name__ == "__main__":
    main()
