import os
import pandas as pd
from datetime import datetime, timezone
from firebase_admin import credentials, initialize_app, firestore
from dotenv import load_dotenv
import pytz

# Load environment variables
load_dotenv(override=True)

# Initialize Firebase
cred = credentials.Certificate(os.environ.get("json_file_name").strip())
initialize_app(cred)
db = firestore.client()

def get_videos_backup_data():
    """
    Extract data from videos_backup collection from September 22, 2025 after 11:00 AM
    """
    print("🔍 Querying videos_backup collection...")
    
    # Create timestamp for September 22, 2025 at 11:00 AM IST
    ist = pytz.timezone('Asia/Kolkata')
    target_date = datetime(2025, 9, 22, 11, 0, 0, tzinfo=ist)
    target_timestamp = target_date.timestamp()
    
    print(f"📅 Filtering from: {target_date} (timestamp: {target_timestamp})")
    
    # Query videos_backup collection
    videos_backup_ref = db.collection('videos_backup')
    
    # Filter by timestamp (greater than target timestamp)
    query = videos_backup_ref.where('timestamp', '>', target_timestamp)
    docs = query.stream()
    
    videos_data = []
    for doc in docs:
        data = doc.to_dict()
        data['doc_id'] = doc.id
        videos_data.append(data)
    
    print(f"📊 Found {len(videos_data)} records from videos_backup")
    return videos_data

def get_output_videos_data():
    """
    Extract all data from outputVideos collection
    """
    print("🔍 Querying outputVideos collection...")
    
    output_videos_ref = db.collection('outputVideos')
    docs = output_videos_ref.stream()
    
    output_data = {}
    for doc in docs:
        data = doc.to_dict()
        filename = data.get('filename', '')
        if filename:
            output_data[filename] = data
    
    print(f"📊 Found {len(output_data)} records from outputVideos")
    return output_data

def convert_timezone_aware_datetime(dt):
    """
    Convert timezone-aware datetime to timezone-naive datetime for Excel compatibility
    """
    if dt is None or dt == '':
        return dt
    
    # If it's already a datetime object
    if isinstance(dt, datetime):
        # If it's timezone-aware, convert to naive
        if dt.tzinfo is not None:
            return dt.replace(tzinfo=None)
        return dt
    
    # If it's a timestamp (float/int), convert to datetime
    if isinstance(dt, (int, float)):
        try:
            # Check if timestamp is reasonable (between 1970 and 2100)
            if 0 <= dt <= 4102444800:  # 1970-01-01 to 2100-01-01
                return datetime.fromtimestamp(dt)
            else:
                print(f"⚠️ Invalid timestamp value: {dt}, returning as string")
                return str(dt)
        except (OSError, ValueError, OverflowError) as e:
            print(f"⚠️ Error converting timestamp {dt}: {e}, returning as string")
            return str(dt)
    
    return dt

def combine_and_export_data(videos_backup_data, output_videos_data):
    """
    Combine data from both collections and export to Excel
    """
    print("🔄 Combining data and preparing Excel export...")
    
    combined_data = []
    
    for video in videos_backup_data:
        filename = video.get('filename', '')
        input_video_url = video.get('videoUrl', '')
        
        # Get corresponding output data
        output_data = output_videos_data.get(filename, {})
        output_video_url = output_data.get('url', '')
        
        # Only include records that have both input and output videos
        if input_video_url and output_video_url:
            # Create combined record
            record = {
                'email': video.get('email', ''),
                'filename': filename,
                'phone': video.get('phone', ''),
                'source': video.get('source', ''),
                'status': video.get('status', ''),
                'timestamp': convert_timezone_aware_datetime(video.get('timestamp', '')),
                'uploadedAt': convert_timezone_aware_datetime(video.get('uploadedAt', '')),
                'userName': video.get('userName', ''),
                'inputVideoUrl': input_video_url,
                'outputEmail': output_data.get('email', ''),
                'outputName': output_data.get('name', ''),
                'outputTimestamp': convert_timezone_aware_datetime(output_data.get('timestamp', '')),
                'outputUrl': output_video_url,
                'outputWhatsapp': output_data.get('whatsapp', '')
            }
            
            combined_data.append(record)
    
    # Create DataFrame
    df = pd.DataFrame(combined_data)
    
    # Sort by uploadedAt instead of timestamp
    df = df.sort_values('uploadedAt', ascending=True)
    
    # Export to Excel
    output_filename = f"videos_data_export_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    
    with pd.ExcelWriter(output_filename, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Videos Data', index=False)
        
        # Get the workbook and worksheet
        workbook = writer.book
        worksheet = writer.sheets['Videos Data']
        
        # Auto-adjust column widths
        for column in worksheet.columns:
            max_length = 0
            column_letter = column[0].column_letter
            for cell in column:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            adjusted_width = min(max_length + 2, 50)  # Cap at 50 characters
            worksheet.column_dimensions[column_letter].width = adjusted_width
    
    print(f"✅ Data exported to: {output_filename}")
    print(f"📊 Total records exported: {len(combined_data)}")
    
    # Print summary statistics
    print("\n📈 Summary:")
    print(f"   - Records with both input and output videos: {len(combined_data)}")
    print(f"   - Records with email: {len([r for r in combined_data if r['email']])}")
    print(f"   - Records with phone: {len([r for r in combined_data if r['phone']])}")
    print(f"   - Total videos_backup records processed: {len(videos_backup_data)}")
    print(f"   - Records excluded (missing input/output): {len(videos_backup_data) - len(combined_data)}")
    
    return output_filename

def main():
    """
    Main function to execute the data extraction and export process
    """
    try:
        print("🚀 Starting video data extraction...")
        print("=" * 50)
        
        # Step 1: Get videos_backup data
        videos_backup_data = get_videos_backup_data()
        
        if not videos_backup_data:
            print("⚠️ No data found in videos_backup collection for the specified date range")
            return
        
        # Step 2: Get outputVideos data
        output_videos_data = get_output_videos_data()
        
        # Step 3: Combine and export data
        output_file = combine_and_export_data(videos_backup_data, output_videos_data)
        
        print("=" * 50)
        print(f"🎉 Process completed successfully!")
        print(f"📁 Output file: {output_file}")
        
    except Exception as e:
        print(f"❌ Error during execution: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()
