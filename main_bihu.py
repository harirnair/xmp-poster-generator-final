import os
import fal_client
from dotenv import load_dotenv

# Load environment variables (for FAL_KEY)
load_dotenv()

# Ensure FAL_KEY is available
if "FAL_KEY" not in os.environ:
    raise RuntimeError("FAL_KEY is not set. Add it to .env or your environment.")

# Path to the input image (provided by the user)
INPUT_IMAGE_PATH = r"C:\Users\harir\Downloads\WhatsApp Image 2026-03-26 at 1.57.11 PM.jpeg"

# 1. Prompt for IMAGE EDITING (Turning the person into Bihu style)
IMAGE_EDIT_PROMPT = (
    """Edit this image by changing ONLY the outfit and background.

Keep the person’s face, hairstyle, expression, skin tone, body proportions, camera angle, lighting direction, and pose EXACTLY the same.

Outfit:
Replace the current clothes with traditional Assamese Bihu attire:
- Cream/off-white kurta with red Assamese patterns
- Red and white gamosa draped around the neck
- Traditional Assamese dhoti style bottom (if visible)
- Add a traditional dhol hanging across the chest (realistic strap placement)

Background:
Replace the background with an authentic Assamese rural setting:
- Bamboo huts
- Greenery (banana trees, plants)
- Traditional Assamese decorative elements
- Soft natural daylight

Make the edit look photorealistic, with consistent lighting, shadows, and perspective.
Do not alter facial features or identity in any way."""
)

# 2. Prompt for VIDEO GENERATION (Making the Bihu image dance)
BIHU_PROMPT = (
    """Strictly maintain the person's identity and outfit exactly as shown in the input image. 
A young Assamese man performing elegant and subtle traditional Bihu dance movements, focusing on rhythmic hand gestures and gentle waist sways rather than jumping or aggressive steps. He is wearing his existing fully secured and properly draped traditional attire: a white dhoti that is tightly wrapped and layered, along with a red-and-white gamosa. The outfit must remain intact and identical to the source image.

The animation should be smooth and graceful, with no extreme jumping or rapid shifting of position. The dhoti behaves like securely fastened performance clothing with realistic, controlled fluid motion.

CRITICAL: The dancer MUST have the EXACT SAME FACE and BEARD from the input image throughout the entire video. Medium-length neatly trimmed beard, ultra-stable identity, no morphing, no flickering, and no features changing.

He performs these subtle Bihu movements in an outdoor festive Assamese setting with dhol and pepa musicians visible in the background.

Camera is cinematic with smooth tracking and natural motion blur. Lighting is warm golden hour, ultra-realistic, 4K."""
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

    print(f"🚀 Initializing process...")
    
    # --- PHASE 1: UPLOAD ORIGINAL ---
    print(f"📤 Uploading original image: {INPUT_IMAGE_PATH}...")
    original_image_url = fal_client.upload_file(INPUT_IMAGE_PATH)
    print(f"✅ Original uploaded: {original_image_url}\n")

    # --- PHASE 2: GENERATE BIHU STYLE IMAGE ---
    print(f"🎨 Step 1: Generating Bihu-style base image using gpt-image-1.5/edit...")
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
            print(f"❌ Failed to generate Bihu image: {edit_result}")
            return
        
        bihu_image_url = images[0]["url"]
        print(f"✅ Bihu-style image generated: {bihu_image_url}\n")
        
    except Exception as e:
        print(f"❌ Error during image editing: {e}")
        return

    # --- PHASE 3: GENERATE VIDEOS FROM BIHU IMAGE ---
    models = [
        {
            "name": "Pixverse v5.5",
            "id": "fal-ai/pixverse/v5.5/image-to-video",
            "args": {
                "prompt": BIHU_PROMPT,
                "image_url": bihu_image_url,
                "aspect_ratio": "9:16" 
            }
        },
        # {
        #     "name": "Veo 3.1 Fast",
        #     "id": "fal-ai/veo3.1/fast/image-to-video",
        #     "args": {
        #         "prompt": BIHU_PROMPT,
        #         "image_url": bihu_image_url,
        #         "aspect_ratio": "9:16"
        #     }
        # },
        # {
        #     "name": "Sora 2",
        #     "id": "fal-ai/sora-2/image-to-video",
        #     "args": {
        #         "prompt": BIHU_PROMPT,
        #         "image_url": bihu_image_url,
        #         "aspect_ratio": "9:16"
        #     }
        # },
        # {
        #     "name": "Kling v3 Pro",
        #     "id": "fal-ai/kling-video/v3/pro/image-to-video",
        #     "args": {
        #         "prompt": BIHU_PROMPT,
        #         "start_image_url": bihu_image_url,
        #         "aspect_ratio": "9:16" 
        #     }
        # }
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
    print(f"🖼️ Base Bihu Image: {bihu_image_url}")
    print("-" * 60)
    for model_name, res in final_results.items():
        print(f"🔹 {model_name:<15}: {res}")
    print("=" * 60)

if __name__ == "__main__":
    main()
