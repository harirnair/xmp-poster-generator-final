import os
import time
import datetime
from firebase_admin import credentials, initialize_app, firestore
import pytz

import pandas as pd

# Config
JSON_FILE = "airockstar-firebase-adminsdk-fbsvc-ac9ab9ba0d.json"
COLLECTION_NAME = "photos_backup"

def main():
    rows = []
    # Initialize Firebase
    if not os.path.exists(JSON_FILE):
        print(f"Error: Credential file {JSON_FILE} not found.")
        return

    # Check if app is already initialized to avoid errors if running multiple times/contexts
    try:
        app = initialize_app(credentials.Certificate(JSON_FILE))
    except ValueError:
        # App might be already initialized
        import firebase_admin
        app = firebase_admin.get_app()

    db = firestore.client()
    collection_ref = db.collection(COLLECTION_NAME)

    # Calculate timestamp for today 6am
    # Current date is 2026-01-31
    # Assuming user is in local time "Asia/Kolkata" based on +05:30 annotation in metadata
    # "The current local time is: 2026-01-31T10:56:56+05:30"
    
    tz = pytz.timezone("Asia/Kolkata")
    now = datetime.datetime.now(tz)
    
    # Construct 6am today
    target_time = now.replace(hour=6, minute=0, second=0, microsecond=0)
    target_timestamp = target_time.timestamp()

    print(f"Checking for documents in '{COLLECTION_NAME}' after {target_time} (Timestamp: {target_timestamp})")

    # Fetch all docs and filter (safer if we are unsure of index) or use query if possible
    # Given we suspect 'timestamp' is the field and it is a number.
    
    # Try querying if 'timestamp' exists
    try:
        # We can try to order by timestamp and start at
        # query = collection_ref.where("timestamp", ">=", target_timestamp)
        # However, if 'timestamp' is string or mix, this might fail or return weird results if not careful.
        # Let's just fetch all and filter in python to be verbose and safe, assuming collection isn't massive.
        # If it is massive, we should use a query. Let's try query first.
        
        docs_stream = collection_ref.stream()
        
        count = 0
        print("\nDocuments found:")
        for doc in docs_stream:
            data = doc.to_dict()
            ts = data.get("timestamp")
            
            # Handle different timestamp formats
            doc_ts_unix = 0
            raw_ts = ts
            
            if isinstance(ts, (int, float)):
                # If it's huge (e.g. > 30000000000), assume it is YYYYMMDDHHMMSS
                if ts > 30000000000:
                    try:
                        # Parse YYYYMMDDHHMMSS
                        ts_str = str(int(ts))
                        # minimal validation
                        if len(ts_str) == 14:
                           dt = datetime.datetime.strptime(ts_str, "%Y%m%d%H%M%S")
                           dt = dt.replace(tzinfo=tz) # Assuming it's in local time or we treat as such
                           doc_ts_unix = dt.timestamp()
                        else:
                             # Fallback or unknown
                             doc_ts_unix = 0 
                    except Exception as e:
                        print(f"Failed to parse large timestamp {ts}: {e}")
                        doc_ts_unix = 0
                else:
                    doc_ts_unix = ts
            elif hasattr(ts, 'timestamp'): # formatted firestore timestamp
                doc_ts_unix = ts.timestamp()
            elif isinstance(ts, str):
                try:
                    # check if string is numeric
                    val = float(ts)
                    if val > 30000000000:
                         # logic repeated, simplified for brevity here:
                         dt = datetime.datetime.strptime(str(int(val)), "%Y%m%d%H%M%S")
                         dt = dt.replace(tzinfo=tz)
                         doc_ts_unix = dt.timestamp()
                    else:
                         doc_ts_unix = val
                except:
                    pass # ignore or handle parse
            
            if doc_ts_unix >= target_timestamp:
                try:
                    readable_time = datetime.datetime.fromtimestamp(doc_ts_unix, tz)
                except Exception as e:
                    readable_time = f"Error converting {doc_ts_unix}: {e}"
                
                print(f"ID: {doc.id}, Timestamp: {raw_ts} ({readable_time})")
                
                # Flatten data for excel
                row = data.copy()
                row['id'] = doc.id
                row['readable_time'] = str(readable_time)
                # Ensure timestamp is string for clarity if it was huge
                row['timestamp_raw'] = raw_ts
                
                rows.append(row)
                count += 1
        
        print(f"\nTotal documents found after 6am today: {count}")

        if rows:
            df = pd.DataFrame(rows)
            output_file = "photos_backup_report.xlsx"
            # Reorder columns to have id and time first if possible, but pandas handles it ok
            cols = ['id', 'readable_time', 'timestamp_raw'] + [c for c in df.columns if c not in ['id', 'readable_time', 'timestamp_raw']]
            df = df[cols]
            
            df.to_excel(output_file, index=False)
            print(f"Successfully saved report to {output_file}")
        else:
            print("No new documents to save.")

    except Exception as e:
        print(f"Error querying collection: {e}")

if __name__ == "__main__":
    main()
