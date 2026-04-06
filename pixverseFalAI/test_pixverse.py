"""
Test script for fal.ai PixVerse v5.5 image-to-video
Run: python test_pixverse.py path/to/your/image.jpg
"""

import os
import sys
import requests
import boto3
from dotenv import load_dotenv
import fal_client

load_dotenv(override=True)

# Prompt for video generation
PROMPT_TEXT = "Same person as rockstar playing guitar on concert stage, preserve face identity, stadium lights, cheering crowd, smoke effects, cinematic"

# S3 setup
s3_client = boto3.client("s3")
S3_BUCKET = os.environ.get("S3_BUCKET_NAME")


def upload_to_s3(local_file, s3_key):
    """Upload file to S3 and return public URL"""
    try:
        if local_file.lower().endswith(('.jpg', '.jpeg')):
            content_type = "image/jpeg"
        elif local_file.lower().endswith('.png'):
            content_type = "image/png"
        else:
            content_type = "application/octet-stream"
        
        s3_client.upload_file(
            local_file, S3_BUCKET, s3_key,
            ExtraArgs={"ACL": "public-read", "ContentType": content_type}
        )
        region = boto3.session.Session().region_name
        url = f"https://{S3_BUCKET}.s3.{region}.amazonaws.com/{s3_key}"
        print(f"✅ Uploaded to S3: {url}")
        return url
    except Exception as e:
        print(f"❌ S3 upload failed: {e}")
        return None


def download_video(url, output_path):
    """Download video from URL"""
    print(f"📥 Downloading video to {output_path}...")
    with requests.get(url, stream=True) as r:
        r.raise_for_status()
        with open(output_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)
    print(f"✅ Video saved to {output_path}")


def test_pixverse(image_path):
    """Test PixVerse with a local image"""
    
    # Check if image exists
    if not os.path.exists(image_path):
        print(f"❌ Image not found: {image_path}")
        return
    
    print(f"🖼️  Input image: {image_path}")
    
    # Upload image to S3
    filename = os.path.basename(image_path)
    s3_key = f"test_images/{filename}"
    image_url = upload_to_s3(image_path, s3_key)
    
    if not image_url:
        print("❌ Failed to upload image to S3")
        return
    
    # Call PixVerse API
    print("\n🚀 Starting fal.ai PixVerse v5.5 processing...")
    print(f"   Prompt: {PROMPT_TEXT[:50]}...")
    
    input_params = {
        "prompt": PROMPT_TEXT,
        "image_url": image_url,
        "resolution": "720p",
        "duration": "5",
        "negative_prompt": "different face, changed identity, blurry, distorted, morphing face",
        "aspect_ratio": "9:16",  # Portrait mode
    }
    
    try:
        result = fal_client.subscribe(
            "fal-ai/pixverse/v5.5/image-to-video",
            arguments=input_params,
            with_logs=True,
            on_queue_update=lambda update: print(f"   Queue status: {update.status}") if hasattr(update, 'status') else None
        )
        
        print("\n🔎 PixVerse result:", result)
        
        if not result or "video" not in result:
            print(f"❌ No video in response: {result}")
            return
        
        video_url = result["video"]["url"]
        print(f"\n✅ PixVerse generated video URL: {video_url}")
        
        # Download the generated video
        output_filename = os.path.splitext(filename)[0] + "_pixverse.mp4"
        download_video(video_url, output_filename)
        
        print(f"\n🎉 SUCCESS! Video saved as: {output_filename}")
        
    except Exception as e:
        print(f"❌ PixVerse API error: {e}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python test_pixverse.py <path_to_image>")
        print("Example: python test_pixverse.py photo.jpg")
        sys.exit(1)
    
    image_path = sys.argv[1]
    test_pixverse(image_path)

