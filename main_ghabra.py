import os
import fal_client
from dotenv import load_dotenv
import boto3
import uuid
import re

# Load environment variables
load_dotenv(override=True)

# S3 Configuration
S3_BUCKET = "xmp-video-bucket"
s3_client = boto3.client("s3")

def upload_to_s3(file_path: str) -> str:
    """Upload a local file to S3 and return its public URL."""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")
    
    filename = os.path.basename(file_path)
    if filename.lower().endswith((".jpg", ".jpeg")):
        content_type = "image/jpeg"
    elif filename.lower().endswith(".png"):
        content_type = "image/png"
    else:
        content_type = "application/octet-stream"

    # Sanitize filename
    safe_filename = re.sub(r"[^A-Za-z0-9._-]", "_", filename)
    s3_key = f"ghabra_inputs/{uuid.uuid4().hex}_{safe_filename}"
    
    with open(file_path, "rb") as f:
        s3_client.put_object(
            Bucket=S3_BUCKET,
            Key=s3_key,
            Body=f,
            ACL="public-read",
            ContentType=content_type,
        )
    
    region = boto3.session.Session().region_name or "ap-south-1" # Default to the region in .env or Mumbai
    return f"https://{S3_BUCKET}.s3.{region}.amazonaws.com/{s3_key}"

# Path to the input image (provided by the user)
INPUT_IMAGE_PATH = r"C:\Users\harir\Downloads\input.jpeg"

# 1. Prompt for IMAGE EDITING (Turning the person into Garba style)
IMAGE_EDIT_PROMPT = (
    """Edit this image by changing ONLY the outfit and background.

Keep the person’s face, hairstyle, expression, skin tone, body proportions, camera angle, lighting direction, and pose EXACTLY the same.

Outfit:
Replace the current clothes with traditional Gujarati Garba attire:
- If male: Use a vibrant Kediyu (short, flared, and heavily pleated kurta) and matching Chorno (tight trousers) with mirror work and embroidery.
- If female: Use a colorful Chaniya Choli (long, flared skirt and matching blouse) with heavy traditional embroidery, mirror work, and a decorative Dupatta (stole) draped over the shoulder.
- The attire must look high-quality, festive, and photorealistic.

Background:
Replace the background with a festive Navratri Garba ground at night:
- A large, decorated circular dance floor (Prangan).
- Bright, colorful festive lighting, streamers, and traditional lanterns (Kandils).
- A decorative central shrine or 'Garbi' with lamps in the distance.
- Soft bokeh effect on the festive lights in the background.

Make the edit look photorealistic with consistent cinematic night-time lighting, shadows from the festive lights, and realistic textures on the embroidered fabric.
Do not alter facial features or identity in any way."""
)

# 2. Prompt for VIDEO GENERATION (Making the Garba image dance)
GARBA_PROMPT = (
    """STRICTLY MAINTAIN THE SAME FACE: The person must have the EXACT same face, features, and identity from the input image throughout the entire video. Zero morphing, zero flickering, and zero identity drift between frames.

Keep the outfit and background exactly as they appear in the source image.

DANCE MOVEMENT FOCUS:
Perform the traditional 'Tran Taali' (three-clap) Garba dance. The person moves in a graceful, rhythmic circular pattern. They step forward and bend slightly to clap their hands in a precise 1-2-3 rhythm, then execute a smooth, elegant spin. The motion must be fluid and rhythmic—STRICTLY NO jumping, running, or aggressive movements. Focus on graceful hand gestures and consistent circular footwork.

The video must be ultra-stable, photorealistic, and 4K, with smooth cinematic camera tracking."""
)

def on_queue_update(update):
    """Callback triggered whenever there's an update in the generation queue."""
    if isinstance(update, fal_client.InProgress):
        for log in update.logs:
           print(f"[LOG] {log['message']}")

def main():
    if not os.path.exists(INPUT_IMAGE_PATH):
        print(f"❌ Input image not found: {INPUT_IMAGE_PATH}")
        return

    print(f"🚀 Initializing Garba (Ghabra) generation process...")
    
    # --- PHASE 1: UPLOAD ORIGINAL TO S3 ---
    print(f"📤 Uploading original image to S3: {INPUT_IMAGE_PATH}...")
    try:
        original_image_url = upload_to_s3(INPUT_IMAGE_PATH)
        print(f"✅ Original uploaded to S3: {original_image_url}\n")
    except Exception as e:
        print(f"❌ Failed to upload to S3: {e}")
        return

    # --- PHASE 2: GENERATE GARBA STYLE IMAGE ---
    print(f"🎨 Step 1: Generating Garba-style base image using gpt-image-1.5/edit...")
    try:
        edit_result = fal_client.subscribe(
            "fal-ai/gpt-image-1.5/edit",
            arguments={
                "prompt": IMAGE_EDIT_PROMPT,
                "image_urls": [original_image_url],
                "image_size": "1024x1536", # 9:16 vertical
            },
            with_logs=True,
            on_queue_update=on_queue_update,
        )
        
        # Extract the generated image URL
        images = edit_result.get("images") or edit_result.get("works") or []
        if not images:
            print(f"❌ Failed to generate Garba image: {edit_result}")
            return
        
        garba_image_url = images[0]["url"]
        print(f"✅ Garba-style image generated: {garba_image_url}\n")
        
    except Exception as e:
        print(f"❌ Error during image editing: {e}")
        return

    # --- PHASE 3: GENERATE VIDEOS FROM GARBA IMAGE ---
    models = [
        {
            "name": "Pixverse v5.5",
            "id": "fal-ai/pixverse/v5.5/image-to-video",
            "args": {
                "prompt": GARBA_PROMPT,
                "image_url": garba_image_url,
                "aspect_ratio": "9:16" 
            }
        }
    ]

    final_results = {}

    for idx, model in enumerate(models, 1):
        model_name = model["name"]
        model_id = model["id"]
        print(f"🎬 [{idx}/{len(models)}] Starting {model_name}...")
        
        try:
            result = fal_client.subscribe(
                model_id,
                arguments=model["args"],
                with_logs=True,
                on_queue_update=on_queue_update,
            )
            
            video_url = ""
            if isinstance(result, dict):
                video_url = result.get("video", {}).get("url") or result.get("url") or str(result)
            
            print(f"✅ {model_name} completed!")
            print(f"🔗 Video URL: {video_url}\n")
            final_results[model_name] = video_url
            
        except Exception as e:
            print(f"❌ Error with {model_name}: {e}\n")
            final_results[model_name] = f"Error: {e}"

    # --- FINAL SUMMARY ---
    print("=" * 60)
    print("📊 ALL STEPS COMPLETED - SUMMARY")
    print("=" * 60)
    print(f"🖼️ Base Garba Image: {garba_image_url}")
    print("-" * 60)
    for model_name, res in final_results.items():
        print(f"🔹 {model_name:<15}: {res}")
    print("=" * 60)

if __name__ == "__main__":
    main()
