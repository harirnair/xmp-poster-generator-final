#!/usr/bin/env python3
"""
Script to migrate the last 3 videos from videosbacklog collection to videobacklog2 collection
sorted by timestamp (most recent first)
Uses the same environment variables as firebase_api.py
"""

import os
import sys
from dotenv import load_dotenv
import firebase_admin
from firebase_admin import credentials, firestore
from datetime import datetime

# Load environment variables (same as firebase_api.py)
load_dotenv(override=True)

def initialize_firebase():
    """Initialize Firebase Admin SDK using the same method as firebase_api.py"""
    try:
        # Try to get the default app first
        app = firebase_admin.get_app()
        print("✅ Using existing Firebase app")
    except ValueError:
        # If no default app exists, initialize with service account
        json_file = os.environ.get("json_file_name").strip()
        if not json_file:
            print("❌ Error: json_file_name environment variable not set")
            print("Please set json_file_name in your .env file to point to your Firebase service account key")
            sys.exit(1)
        
        if not os.path.exists(json_file):
            print(f"❌ Error: Firebase service account file not found: {json_file}")
            print("Please check the path in your .env file")
            sys.exit(1)
            
        cred = credentials.Certificate(json_file)
        app = firebase_admin.initialize_app(cred)
        print("✅ Firebase app initialized with service account")
    
    return firestore.client()

def get_last_3_videos_from_backlog(db):
    """Get the last 3 videos from videosbacklog collection sorted by timestamp"""
    try:
        # Query videosbacklog collection, order by timestamp descending, limit to 3
        videos_ref = db.collection('videosbacklog')
        query = videos_ref.order_by('timestamp', direction=firestore.Query.DESCENDING).limit(3)
        
        docs = query.stream()
        videos = []
        
        for doc in docs:
            video_data = doc.to_dict()
            video_data['_backlog_doc_id'] = doc.id  # Store original document ID
            videos.append(video_data)
            print(f"📹 Found video: {video_data.get('filename', 'Unknown')} - {video_data.get('userName', 'Unknown User')}")
        
        print(f"✅ Found {len(videos)} videos in videosbacklog collection")
        return videos
        
    except Exception as e:
        print(f"❌ Error fetching videos from videosbacklog: {e}")
        return []

def check_video_exists_in_backlog2(db, video_data):
    """Check if video already exists in videobacklog2 collection"""
    try:
        # Check by filename (most reliable identifier)
        filename = video_data.get('filename')
        if not filename:
            return False
            
        videos_ref = db.collection('videobacklog2')
        query = videos_ref.where('filename', '==', filename)
        docs = list(query.stream())
        
        return len(docs) > 0
        
    except Exception as e:
        print(f"❌ Error checking if video exists: {e}")
        return False

def migrate_videos_to_backlog2(db, videos):
    """Migrate videos to videobacklog2 collection"""
    migrated_count = 0
    skipped_count = 0
    
    for video_data in videos:
        try:
            # Check if video already exists in videobacklog2 collection
            if check_video_exists_in_backlog2(db, video_data):
                print(f"⏭️  Skipping {video_data.get('filename', 'Unknown')} - already exists in videobacklog2 collection")
                skipped_count += 1
                continue
            
            # Remove the backlog document ID from the data
            video_data_copy = video_data.copy()
            video_data_copy.pop('_backlog_doc_id', None)
            
            # Add migration timestamp
            video_data_copy['migratedAt'] = firestore.SERVER_TIMESTAMP
            video_data_copy['migratedFrom'] = 'videosbacklog'
            
            # Add to videobacklog2 collection
            doc_ref = db.collection('videobacklog2').add(video_data_copy)
            print(f"✅ Migrated: {video_data.get('filename', 'Unknown')} - {video_data.get('userName', 'Unknown User')}")
            migrated_count += 1
            
        except Exception as e:
            print(f"❌ Error migrating video {video_data.get('filename', 'Unknown')}: {e}")
    
    return migrated_count, skipped_count

def main():
    """Main function"""
    print("🚀 Starting video migration from videosbacklog to videobacklog2 collection")
    print("=" * 60)
    
    try:
        # Initialize Firestore
        db = initialize_firebase()
        
        # Get last 3 videos from videosbacklog
        print("\n📋 Fetching last 3 videos from videosbacklog collection...")
        videos = get_last_3_videos_from_backlog(db)
        
        if not videos:
            print("❌ No videos found in videosbacklog collection")
            return
        
        print(f"\n📊 Found {len(videos)} videos to migrate")
        
        # Show videos that will be migrated
        print("\n📹 Videos to be migrated:")
        for i, video in enumerate(videos, 1):
            timestamp = video.get('timestamp', 'Unknown')
            filename = video.get('filename', 'Unknown')
            user = video.get('userName', 'Unknown User')
            print(f"  {i}. {filename} - {user} (Timestamp: {timestamp})")
        
        # Ask for confirmation
        print(f"\n⚠️  This will migrate {len(videos)} videos from videosbacklog to videobacklog2 collection")
        confirm = input("Do you want to proceed? (y/N): ").strip().lower()
        
        if confirm != 'y':
            print("❌ Migration cancelled by user")
            return
        
        # Migrate videos
        print("\n🔄 Starting migration...")
        migrated_count, skipped_count = migrate_videos_to_backlog2(db, videos)
        
        # Summary
        print("\n" + "=" * 60)
        print("📊 Migration Summary:")
        print(f"  ✅ Successfully migrated: {migrated_count} videos")
        print(f"  ⏭️  Skipped (already exist): {skipped_count} videos")
        print(f"  📋 Total processed: {migrated_count + skipped_count} videos")
        print("=" * 60)
        
    except Exception as e:
        print(f"❌ Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
