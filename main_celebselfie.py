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

# FAL API key (hardcoded as per user reference in main_holi.py)

app = FastAPI(title="Celebrity Selfie Generator", version="1.0.0")

# S3 setup
s3_client = boto3.client("s3")
S3_BUCKET = "xmp-video-bucket"


# ---------- Request / Response models ----------

class CelebSelfieRequest(BaseModel):
    image_url: str | None = None          # Input 1: Person (direct URL)
    image_b64: str | None = None          # Input 1: Person (base64)
    celeb_image_url: str | None = None    # Input 2: Celebrity/Second Person (direct URL)
    celeb_image_b64: str | None = None    # Input 2: Celebrity/Second Person (base64)
    celebrity_name: str | None = "the celebrity" # For fallback or description
    filename: str = "person_selfie.png"
    celeb_filename: str = "celeb_image.png"
    template_id: str = "two_person_selfie"


class CelebSelfieResponse(BaseModel):
    url: str                              # Generated image URL
    celebrity_name: str | None = None
    template_id: str


# ---------- Templates ----------

TEMPLATES: dict[str, dict] = {
    "candid_selfie": {
        "name": "Candid Celebrity Selfie",
        "description": "A natural, high-quality selfie with your favorite celebrity (using name).",
        "prompt": (
            "Edit this photo to add the celebrity {celebrity_name} standing right next to the person. "
            "The original person is holding the phone as if taking a selfie. "
            "{celebrity_name} is leaning in close, shoulder-to-shoulder, smiling and looking directly at the camera lens for a friendly fan photo. "
            "Crucially, the original person's face structure, identity, expression, pose, and clothing must REMAIN UNCHANGED. "
            "Integrate {celebrity_name} with extreme photorealism, ensuring their lighting, skin texture, shadows, and focus perfectly match the original photo's environment. "
            "The result should look like a genuine, unedited smartphone selfie taken in a real-world setting. "
            "Highly detailed, 8K, cinematic lighting, realistic skin tones, sharp eyes."
        ),
    },
    "person_selfie": {
        "name": "Two-Person Selfie (Using Images)",
        "description": "A selfie of the person in image 1 with the person from image 2.",
        "prompt": (
            "You are provided with two images. Image 1 is the primary photo of a person holding a phone for a selfie. "
            "Image 2 is a reference photo of a second person (target celebrity or friend). "
            "Your task is to place the person from Image 2 into the scene of Image 1, standing right next to the first person. "
            "STRICT IDENTITY PRESERVATION: The faces, facial structures, features, and identities of BOTH people must be kept EXACTLY as they appear in their respective source images. Zero morphing or identity drift. "
            "Maintain all original details: If either person is wearing glasses, keep them exactly as is. Keep the facial expressions, gaze, and unique characteristics from the source images perfectly preserved. "
            "The person from Image 2 should appear to be leaning in, shoulder-to-shoulder with the first person for a joint selfie. "
            "Seamlessly adapt the lighting, shadows, skin texture, and color grading of the person from Image 2 to match the environment and atmosphere of Image 1 perfectly. "
            "It must look like a real, authentic, unedited smartphone selfie taken by two people together. "
            "Photorealistic, 8K, cinematic lighting, sharp details, no distortions."
        ),
    },
    "two_person_selfie": {
    "name": "Fan-Celebrity Selfie (Preserving Inputs)",
    "description": "A joint selfie photo taken by a fan (Image 1) with a celebrity (Image 2), preserving their original poses, outfits, and identities exactly.",
    "prompt":(
"You are generating the final, resulting photograph of a close-up selfie taken on a smartphone. "
"The view must be the actual captured image, as if viewing the photo on the phone screen after it was taken. "
"NO VISIBLE HANDS, ARMS, OR THE SMARTPHONE ITSELF are within the frame. "
"The composition is a natural, wider two-person portrait frame with a SIGNIFICANT PHYSICAL GAP AND CLEAR SPACE separating the two individuals. "
"The person from Image 1 (the fan) is positioned on one side of the frame. "
"The person from Image 2 (the celebrity) is positioned on the other side. "
"There is AMPLE, OBVIOUS AIRSPACE between their heads and bodies, ensuring they are distinct and not touching or leaning into each other excessively. "
"Both individuals are looking directly into the camera lens. "
"The fan's precise facial identity, smile, hairstyle, and the visible upper portion of their exact outfit and accessories from Image 1 are perfectly preserved. "
"The celebrity's exact facial features, expression, charismatic identity, hairstyle, and the visible details of their specific outfit from Image 2 are also perfectly preserved. "
"The background is completely blurred into a very shallow depth-of-field 'bokeh' of the event venue (e.g., bright, diffused lights, abstract colors, extremely blurred people and banners), typical of a close-up smartphone portrait shot. "
"STRICT IDENTITY PRESERVATION: There must be absolutely no identity morphing or blending. The two individuals must be clearly and distinctly the fan from Image 1 and the celebrity from Image 2. "
"The lighting must be natural, flattering, single-point lighting (like an intense selfie flash or direct ambient light) creating realistic skin textures and natural highlights, making it look like an authentic, high-quality, modern smartphone photograph. "
"Photorealistic, 8K, cinematic event lighting, natural smartphone camera noise, sharp details on faces and clothing fabric."
),
},
    "event_selfie": {
        "name": "Event/Gala Selfie",
        "description": "A selfie with a celebrity at a high-end event or red carpet.",
        "prompt": (
            "Edit this photo to place the person and the celebrity at a glamorous evening event. "
            "Keep the original person's identity and face exactly the same. "
            "Add the celebrity next to them, both posing for a selfie. "
            "The celebrity is dressed in elegant formal wear. "
            "The background should be a festive event with warm ambient lighting and soft bokeh effects. "
            "The lighting on both subjects should be consistent and look like it's coming from the event's atmosphere. "
            "Photorealistic, high-end photography, cinematic feel."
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

    s3_key = f"celeb_selfie_inputs/{uuid.uuid4().hex}_{safe_filename}"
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

@app.get("/templates")
def list_templates():
    """List all available Selfie style templates."""
    return [
        {"template_id": tid, "name": t["name"], "description": t["description"]}
        for tid, t in TEMPLATES.items()
    ]


@app.post("/generate-celeb-selfie", response_model=CelebSelfieResponse)
async def generate_celeb_selfie(body: CelebSelfieRequest):
    """
    Input 1: User's face (image_url or image_b64)
    Input 2: Celebrity (celeb_image_url or celeb_image_b64 OR celebrity_name)
    """
    # 0. Resolve template
    template = TEMPLATES.get(body.template_id)
    if not template:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown template_id '{body.template_id}'. Valid options: {list(TEMPLATES.keys())}"
        )
    
    # Format prompt (handling optional celebrity_name)
    prompt = template["prompt"]
    if "{celebrity_name}" in prompt:
        prompt = prompt.format(celebrity_name=body.celebrity_name or "the celebrity")

    print(f"⏳ Processing selfie: {body.filename} | template: {body.template_id}")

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
        raise HTTPException(status_code=400, detail="Provide image_url or image_b64.")

    # 2. Resolve image URL for Input 2 (Celebrity/Friend)
    celeb_url = None
    if body.celeb_image_url:
        celeb_url = body.celeb_image_url
    elif body.celeb_image_b64:
        try:
            file_bytes = decode_b64(body.celeb_image_b64)
            celeb_url = upload_bytes_to_s3(file_bytes, body.celeb_filename)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Celebrity upload failed: {e}")

    # List of images for FAL
    image_urls = [image_url]
    if celeb_url:
        image_urls.append(celeb_url)

    # 3. Call FAL API
    def on_queue_update(update):
        if isinstance(update, fal_client.InProgress):
            for log in update.logs:
                print(log["message"])

    try:
        result = fal_client.subscribe(
            # "fal-ai/nano-banana-pro/edit",
            "fal-ai/gpt-image-1.5/edit",
            arguments={
                "prompt": prompt,
                "image_urls": image_urls, 
                # "aspect_ratio": "2:3",  
                "image_size": "1024x1536",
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

    print(f"✅ Generated Selfie: {generated_url}")
    return CelebSelfieResponse(
        url=generated_url, 
        celebrity_name=body.celebrity_name, 
        template_id=body.template_id
    )


@app.get("/health")
def health():
    return {"status": "ok"}
