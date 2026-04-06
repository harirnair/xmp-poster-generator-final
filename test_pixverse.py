"""
Test script for fal.ai PixVerse v5.5 image-to-video
Run: python test_pixverse.py path/to/your/image.jpg
"""

import os
import sys
import random
import requests
import boto3
import subprocess
from pathlib import Path
from dotenv import load_dotenv
import fal_client

load_dotenv(override=True)

# Luxury sports car brands - one will be randomly selected for each video
SPORTS_CAR_BRANDS = [
    "Lamborghini Aventador",
    "Ferrari 488 GTB",
    "Porsche 911 Turbo",
    "McLaren 720S",
    "Bugatti Chiron",
    "Aston Martin Vantage",
    "Lamborghini Huracán",
    "Ferrari F8 Tributo",
    "Porsche Taycan Turbo S",
    "McLaren GT",
    "Bentley Continental GT",
    "Audi R8 V10",
    "Mercedes-AMG GT",
    "Corvette C8 Stingray",
    "Nissan GT-R",
    "BMW M8 Competition"
]

# Car color options - will be paired with the sports car
CAR_COLORS = [
    "vibrant red",
    "electric blue", 
    "neon green",
    "bright yellow",
    "racing orange",
    "metallic silver",
    "glossy black",
    "pearl white",
    "deep purple",
    "racing green"
]

# Base prompt template - brand and color will be injected dynamically
PROMPT_TEMPLATE = "A cinematic camera pans smoothly across the polished front of a classic open-top vintage Shelby Cobra as it speeds down a sunlit street lined with magnificent architecture. The same person from the input image is seen clearly driving, sat firmly in the driver's seat with both hands gripping the steering wheel. Their facial identity and original outfit are perfectly preserved, capturing a look of confident relaxation as they control the powerful vehicle. Sunlight glints off the car's chrome details and curved bodywork, while the tires spin rapidly on the asphalt. The impressive buildings in the background are rendered with cinematic motion blur to emphasize the speed and dynamic movement of the scene. The video features photorealistic 4k quality with volumetric lighting and high production value throughout."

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


def add_logo_overlay(input_video_path, output_video_path=None, logo_scale=0.25, margin=20, logo_padding=15):
    """
    Add Breitling logo overlay with navy black border box and background music to video using FFmpeg.
    
    Args:
        input_video_path (str): Path to the input video file
        output_video_path (str, optional): Path for the output video. If None, generates automatically
        logo_scale (float): Scale factor for the logo relative to video width (default: 0.25 = 25%)
        margin (int): Margin from the top-right corner in pixels (default: 20)
        logo_padding (int): Padding between logo and border box in pixels (default: 15)
    """
    
    # Set logo and music paths
    script_dir = Path(__file__).parent
    logo_path = script_dir / "RGB_Breitling.png"
    music_path = script_dir / "sportsmusic.mp3"
    
    # Check if logo exists
    if not os.path.exists(logo_path):
        print(f"⚠️  Warning: Logo file not found: {logo_path}")
        print(f"   Skipping logo overlay...")
        return input_video_path
    
    # Check if music exists
    if not os.path.exists(music_path):
        print(f"⚠️  Warning: Music file not found: {music_path}")
        music_path = None
    
    # Generate output path if not provided
    if output_video_path is None:
        input_path = Path(input_video_path)
        output_video_path = input_path.parent / f"{input_path.stem}_branded{input_path.suffix}"
    
    print(f"\n🎨 Adding Breitling logo with navy black border box and background music to video...")
    print(f"   Input: {input_video_path}")
    print(f"   Logo: {logo_path}")
    if music_path:
        print(f"   Music: {music_path}")
    print(f"   Output: {output_video_path}")
    
    try:
        if music_path:
            # FFmpeg command with logo overlay, navy black border box, AND background music
            # Filter explanation:
            # 1. Scale logo to desired size
            # 2. Pad logo with transparent space for the border
            # 3. Draw navy black box border around padded logo
            # 4. Overlay the framed logo on video
            # Audio: Use background music at 100% volume (original has no audio)
            border_thickness = 4
            navy_black_color = "0x0a1929"  # Navy black RGB color
            
            filter_complex = (
                f"[1:v]scale=iw*{logo_scale}:-1[logo_scaled];"
                f"[logo_scaled]pad=iw+{logo_padding*2}:ih+{logo_padding*2}:{logo_padding}:{logo_padding}:color=0x00000000[logo_padded];"
                f"[logo_padded]drawbox=x=0:y=0:w=iw:h=ih:color={navy_black_color}:t={border_thickness}[logo_boxed];"
                f"[0:v][logo_boxed]overlay=W-w-{margin}:{margin}[v]"
            )
            
            cmd = [
                "ffmpeg", "-y",  # overwrite output file if exists
                "-i", str(input_video_path),  # input video (no audio)
                "-i", str(logo_path),  # input logo image
                "-i", str(music_path),  # input background music
                "-filter_complex", filter_complex,  # overlay filter for video
                "-map", "[v]",  # map the video output
                "-map", "2:a",  # map the music audio (100% volume)
                "-c:v", "libx264",  # video codec
                "-preset", "fast",  # encoding preset
                "-crf", "18",  # quality (lower = better, 18 is high quality)
                "-c:a", "aac",  # audio codec
                "-b:a", "192k",  # audio bitrate
                "-shortest",  # finish when shortest input ends (trim music to video length)
                str(output_video_path)
            ]
        else:
            # Fallback: just logo overlay with border box, without music
            border_thickness = 4
            navy_black_color = "0x0a1929"  # Navy black RGB color
            
            filter_complex = (
                f"[1:v]scale=iw*{logo_scale}:-1[logo_scaled];"
                f"[logo_scaled]pad=iw+{logo_padding*2}:ih+{logo_padding*2}:{logo_padding}:{logo_padding}:color=0x00000000[logo_padded];"
                f"[logo_padded]drawbox=x=0:y=0:w=iw:h=ih:color={navy_black_color}:t={border_thickness}[logo_boxed];"
                f"[0:v][logo_boxed]overlay=W-w-{margin}:{margin}"
            )
            
            cmd = [
                "ffmpeg", "-y",  # overwrite output file if exists
                "-i", str(input_video_path),  # input video
                "-i", str(logo_path),  # input logo image
                "-filter_complex", filter_complex,  # overlay filter
                "-c:a", "copy",  # copy audio without re-encoding
                "-c:v", "libx264",  # video codec
                "-preset", "fast",  # encoding preset
                "-crf", "18",  # quality (lower = better, 18 is high quality)
                str(output_video_path)
            ]
        
        # Run FFmpeg command
        subprocess.run(cmd, check=True, capture_output=True, text=True)
        
        print(f"✅ Logo and music added successfully!")
        
        # Delete the original video without logo
        try:
            os.remove(input_video_path)
            print(f"   Cleaned up temporary file: {input_video_path}")
        except:
            pass
        
        return str(output_video_path)
        
    except subprocess.CalledProcessError as e:
        print(f"⚠️  FFmpeg error: {e.stderr if hasattr(e, 'stderr') else str(e)}")
        print(f"   Returning original video without enhancements")
        return input_video_path
    except Exception as e:
        print(f"⚠️  Error adding logo/music: {str(e)}")
        print(f"   Returning original video without enhancements")
        return input_video_path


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
    
    # Select random sports car brand and color
    selected_brand = random.choice(SPORTS_CAR_BRANDS)
    selected_color = random.choice(CAR_COLORS)
    prompt_text = PROMPT_TEMPLATE.format(brand=selected_brand, color=selected_color)
    
    # Call PixVerse API
    print("\n🚀 Starting fal.ai PixVerse v5.5 processing...")
    print(f"   Selected sports car: {selected_color} {selected_brand}")
    print(f"   Prompt: {prompt_text[:80]}...")
    
    input_params = {
        "prompt": prompt_text,
        "image_url": image_url,
        "resolution": "720p",
        "duration": "5",
        "negative_prompt": "different face, changed identity, blurry, distorted, morphing face, face changing, clothing change, helmet, racing suit, costume change, damaged car, crashed car, low quality, erratic movement, jerky motion, unrealistic physics",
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
        
        # Download the generated video (temporary without logo)
        temp_filename = os.path.splitext(filename)[0] + "_pixverse_temp.mp4"
        download_video(video_url, temp_filename)
        
        # Add Breitling logo overlay
        final_filename = os.path.splitext(filename)[0] + "_pixverse.mp4"
        branded_video = add_logo_overlay(temp_filename, final_filename)
        
        print(f"\n🎉 SUCCESS! Final branded video saved as: {branded_video}")
        
    except Exception as e:
        print(f"❌ PixVerse API error: {e}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python test_pixverse.py <path_to_image>")
        print("Example: python test_pixverse.py photo.jpg")
        sys.exit(1)
    
    image_path = sys.argv[1]
    test_pixverse(image_path)

