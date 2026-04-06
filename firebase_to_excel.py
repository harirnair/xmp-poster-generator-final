import os
import pandas as pd
from datetime import datetime
from dotenv import load_dotenv
from firebase_admin import credentials, initialize_app, firestore

# Load environment variables
load_dotenv(override=True)

# Initialize Firebase
try:
    cred = credentials.Certificate(os.environ.get("json_file_name").strip())
    initialize_app(cred)
    print("✅ Firebase initialized successfully")
except ValueError:
    # App already initialized
    print("ℹ️ Firebase already initialized")

db = firestore.client()

def export_collection_to_excel(collection_name, output_file=None):
    """
    Export a Firestore collection to Excel
    
    Args:
        collection_name: Name of the Firestore collection
        output_file: Optional custom output filename
    """
    try:
        # Get all documents from the collection
        docs = db.collection(collection_name).stream()
        
        # Convert to list of dictionaries
        data_list = []
        for doc in docs:
            doc_data = doc.to_dict()
            doc_data['document_id'] = doc.id  # Add document ID
            
            # Convert timestamp to readable format if exists
            if 'timestamp' in doc_data and isinstance(doc_data['timestamp'], (int, float)):
                doc_data['timestamp_readable'] = datetime.fromtimestamp(doc_data['timestamp']).strftime('%Y-%m-%d %H:%M:%S')
            
            data_list.append(doc_data)
        
        if not data_list:
            print(f"⚠️ No documents found in collection '{collection_name}'")
            return None
        
        # Create DataFrame
        df = pd.DataFrame(data_list)
        
        # Generate filename if not provided
        if output_file is None:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            output_file = f"{collection_name}_{timestamp}.xlsx"
        
        # Export to Excel
        df.to_excel(output_file, index=False, engine='openpyxl')
        print(f"✅ Exported {len(data_list)} records from '{collection_name}' to {output_file}")
        
        return output_file
        
    except Exception as e:
        print(f"❌ Error exporting collection '{collection_name}': {e}")
        return None


def export_all_collections():
    """Export both input and output collections to separate Excel files"""
    input_collection = os.environ.get("server_key", "photos").strip()
    output_collection = os.environ.get("output_server", "outputVideos").strip()
    
    print(f"\n📊 Starting Firebase to Excel export...")
    print(f"Input collection: {input_collection}")
    print(f"Output collection: {output_collection}")
    print("-" * 50)
    
    # Export input collection
    input_file = export_collection_to_excel(input_collection)
    
    # Export output collection
    output_file = export_collection_to_excel(output_collection)
    
    print("-" * 50)
    print("✨ Export completed!")
    
    if input_file or output_file:
        print("\n📁 Generated files:")
        if input_file:
            print(f"  - {input_file}")
        if output_file:
            print(f"  - {output_file}")


def export_combined():
    """Export both collections to a single Excel file with multiple sheets"""
    input_collection = os.environ.get("server_key", "photos").strip()
    output_collection = os.environ.get("output_server", "outputVideos").strip()
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    output_file = f"firebase_data_{timestamp}.xlsx"
    
    print(f"\n📊 Exporting to single Excel file with multiple sheets...")
    
    try:
        with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
            # Export input collection
            try:
                docs = db.collection(input_collection).stream()
                data_list = []
                for doc in docs:
                    doc_data = doc.to_dict()
                    doc_data['document_id'] = doc.id
                    if 'timestamp' in doc_data and isinstance(doc_data['timestamp'], (int, float)):
                        doc_data['timestamp_readable'] = datetime.fromtimestamp(doc_data['timestamp']).strftime('%Y-%m-%d %H:%M:%S')
                    data_list.append(doc_data)
                
                if data_list:
                    df = pd.DataFrame(data_list)
                    df.to_excel(writer, sheet_name=input_collection, index=False)
                    print(f"✅ Added sheet '{input_collection}' with {len(data_list)} records")
                else:
                    print(f"⚠️ No data in '{input_collection}'")
            except Exception as e:
                print(f"❌ Error exporting '{input_collection}': {e}")
            
            # Export output collection
            try:
                docs = db.collection(output_collection).stream()
                data_list = []
                for doc in docs:
                    doc_data = doc.to_dict()
                    doc_data['document_id'] = doc.id
                    if 'timestamp' in doc_data and isinstance(doc_data['timestamp'], (int, float)):
                        doc_data['timestamp_readable'] = datetime.fromtimestamp(doc_data['timestamp']).strftime('%Y-%m-%d %H:%M:%S')
                    data_list.append(doc_data)
                
                if data_list:
                    df = pd.DataFrame(data_list)
                    df.to_excel(writer, sheet_name=output_collection, index=False)
                    print(f"✅ Added sheet '{output_collection}' with {len(data_list)} records")
                else:
                    print(f"⚠️ No data in '{output_collection}'")
            except Exception as e:
                print(f"❌ Error exporting '{output_collection}': {e}")
        
        print(f"\n✨ Combined export completed: {output_file}")
        return output_file
        
    except Exception as e:
        print(f"❌ Error creating combined Excel file: {e}")
        return None


if __name__ == "__main__":
    print("\n" + "="*50)
    print("🔥 Firebase to Excel Exporter")
    print("="*50)
    
    # Export both collections to separate files automatically
    export_all_collections()
    
    # Also export combined for convenience
    export_combined()
    
    print("\n" + "="*50)

