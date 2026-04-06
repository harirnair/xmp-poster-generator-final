import os
import uuid
import base64
import fal_client
import boto3
import re
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv(override=True)

# FAL API key (hardcoded or from env)
# s3 bucket
S3_BUCKET = "xmp-video-bucket"

app = FastAPI(title="Futuristic Warrior Poster Generator", version="1.0.0")

# S3 setup
s3_client = boto3.client("s3")


# ---------- Request / Response models ----------

class PosterRequest(BaseModel):
    image_url: str | None = None          # Input 1: Person (direct URL)
    image_b64: str | None = None          # Input 1: Person (base64)
    bg_image_url: str | None = None       # Input 2: Background (direct URL)
    bg_image_b64: str | None = None       # Input 2: Background (base64)
    filename: str = "person.png"
    bg_filename: str = "background.png"
    template_id: str = "futuristic_warrior"


class PosterResponse(BaseModel):
    url: str                              # Generated image URL
    template_id: str


# ---------- Templates ----------

TEMPLATES: dict[str, dict] = {
    "futuristic_warrior": {
        "name": "Futuristic Warrior Movie Poster",
        "description": "Transforms a person into a futuristic warrior with advanced armor and gadgets, placed in front of a custom background.",
        "prompt": (
            "You are provided with two images. Image 1 is a photo of a person. Image 2 is a reference background scene. "
            "Your task is to convert the person from Image 1 into a highly detailed futuristic warrior. "
            "STRICT IDENTITY AND POSE PRESERVATION: The person's exact face structure, features, expression, and original pose from Image 1 MUST remain identical. "
            "Change their current clothing into a premium, high-tech futuristic combat suit or tactical armor. "
            "The armor should feature intricate mechanical details, carbon fiber textures, glowing neon circuits (choose a color that matches the background), "
            "and advanced futuristic gadgets such as wrist-mounted displays, tactical holographic interfaces, and utility belts with sci-fi equipment. "
            "Integrate these gadgets naturally onto the suit. "
            "Place this transformed warrior into the environment shown in Image 2. "
            "The lighting, shadows, and color grading of the warrior MUST be adjusted to perfectly match the atmosphere, light sources, and mood of the background from Image 2. "
            "The final result should look like a professional, high-budget cinematic movie poster. "
            "Photorealistic, 8K resolution, cinematic lighting, sharp details, futuristic aesthetic, no distortions on the face."
        ),
    }
}


# ---------- Helpers ----------

def decode_b64(image_b64: str) -> bytes:
    """Strip optional data URI prefix and decode base64 to bytes."""
    if "," in image_b64:
        image_b64 = image_b64.split(",", 1)[1]
    return base64.b64decode(image_b64)


def upload_bytes_to_s3(file_bytes: bytes, filename: str) -> str:
    """Upload raw bytes to S3 and return a valid public HTTPS URL."""
    if filename.lower().endswith((".jpg", ".jpeg")):
        content_type = "image/jpeg"
    elif filename.lower().endswith(".png"):
        content_type = "image/png"
    else:
        content_type = "application/octet-stream"

    # Sanitize filename
    safe_filename = re.sub(r"[^A-Za-z0-9._-]", "_", filename)

    s3_key = f"poster_inputs/{uuid.uuid4().hex}_{safe_filename}"
    s3_client.put_object(
        Bucket=S3_BUCKET,
        Key=s3_key,
        Body=file_bytes,
        ACL="public-read",
        ContentType=content_type,
    )
    region = boto3.session.Session().region_name
    return f"https://{S3_BUCKET}.s3.{region}.amazonaws.com/{s3_key}"


# ---------- Endpoints ----------

@app.post("/generate-poster", response_model=PosterResponse)
async def generate_poster(body: PosterRequest):
    """
    Input 1: User's face/body (image_url or image_b64)
    Input 2: Background (bg_image_url or bg_image_b64)
    """
    # 0. Resolve template
    template = TEMPLATES.get(body.template_id, TEMPLATES["futuristic_warrior"])
    prompt = template["prompt"]

    print(f"⏳ Processing poster: {body.filename} -> {body.bg_filename}")

    # 1. Resolve image URL for Input 1 (Person)
    if body.image_url:
        image_url = body.image_url
    elif body.image_b64:
        try:
            file_bytes = decode_b64(body.image_b64)
            image_url = upload_bytes_to_s3(file_bytes, body.filename)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Person upload failed: {e}")
    else:
        raise HTTPException(status_code=400, detail="Provide image_url or image_b64 for the person.")

    # 2. Resolve image URL for Input 2 (Background)
    bg_url = None
    if body.bg_image_url:
        bg_url = body.bg_image_url
    elif body.bg_image_b64:
        try:
            file_bytes = decode_b64(body.bg_image_b64)
            bg_url = upload_bytes_to_s3(file_bytes, body.bg_filename)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Background upload failed: {e}")
    else:
        # User explicitly asked to use a second image as background, so we make it required.
        raise HTTPException(status_code=400, detail="Provide bg_image_url or bg_image_b64 for the background.")

    # List of images for FAL
    # The prompt refers to Image 1 (person) and Image 2 (background)
    image_urls = [image_url, bg_url]

    # 3. Call FAL API
    def on_queue_update(update):
        if isinstance(update, fal_client.InProgress):
            for log in update.logs:
                print(f"FAL: {log['message']}")

    try:
        result = fal_client.subscribe(
            "fal-ai/gpt-image-1.5/edit",
            arguments={
                "prompt": prompt,
                "image_urls": image_urls, 
                "image_size": "1024x1536", # Portrait size, good for posters
            },
            with_logs=True,
            on_queue_update=on_queue_update,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"FAL API error: {e}")

    # 4. Extract and return
    try:
        works = result.get("works") or result.get("images") or []
        generated_url = works[0]["url"]
    except (KeyError, IndexError, TypeError):
        raise HTTPException(status_code=502, detail="Unexpected FAL response")

    print(f"✅ Generated Poster: {generated_url}")
    return PosterResponse(
        url=generated_url, 
        template_id=body.template_id
    )


@app.get("/health")
def health():
    return {"status": "ok"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=5001) # Using a different port to avoid conflict
