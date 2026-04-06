import os
import uuid
import base64
import fal_client
import boto3
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv(override=True)

# FAL API key (loaded via load_dotenv from .env)
# os.environ["FAL_KEY"] = "5acc9e16-8997-..." (REMOVED)

app = FastAPI(title="Holi Image Generator", version="1.0.0")

# S3 setup
s3_client = boto3.client("s3")
S3_BUCKET = "xmp-video-bucket"


# ---------- Request / Response models ----------

class HoliRequest(BaseModel):
    image_url: str | None = None    # direct public URL (e.g. already uploaded to S3)
    image_b64: str | None = None    # base64-encoded image (with or without data URI prefix)
    refimage_b64: str | None = None    # base64-encoded image (with or without data URI prefix)
    filename: str = "image.png"
    refimage_filename: str = "refimage.png"     # used for content-type detection when uploading b64
    template_id: str = "powder"     # which style template to use: "powder" | "colored_water"

class HoliResponse(BaseModel):
    url: str                    # generated image URL from FAL
    template_id: str            # template that was applied


# ---------- Templates ----------

TEMPLATES: dict[str, dict] = {
    # ── FEMALE TEMPLATES (Updated for foreground splash framing the face) ────
    "female_powder_1": {
        "name": "Female Holi Powder (Pink/Yellow/Blue Particles)",
        "description": "Female subject with sharp bursts of pink, yellow, and blue powder bits framing the face.",
        "prompt": (
            "Edit this photo to add a vibrant Holi powder effect. "
            "Do NOT change the person's face structure, identity, expression, pose, hands, or original outfit. "
            "Add these effects: (1) A dynamic, high-speed burst of crisp, tiny Holi powder particles and granules erupting **in front of** and directly around the face. A sharp spray of pink powder bits bursts on the left, and a bright mix of blue and yellow powder particles explodes on the right. The powder must consist of distinct, sharply focused individual grains suspended in mid-air, creating a vibrant foreground frame. Ensure there are NO dense or soft background powder clouds. Sculpt the particle burst to leave the central facial features (eyes, nose, mouth) completely clear and visible through a central opening. "
            "(2) Face and neck are heavily smeared with vibrant pink, yellow, and blue Holi colors. "
            "(3) The person's original outfit is heavily splattered with thick powder patches. "
            "(4) Background: heavily blurred outdoor Holi festival scene, free of floating dust clouds. "
            "Photorealistic, high-speed macro photography, sharp particles, cinematic lighting."
        ),
    },
    "female_powder_2": {
        "name": "Female Holi Powder (Green/Yellow/Orange Particles)",
        "description": "Female subject with sharp bursts of green, yellow, and orange powder bits framing the face.",
        "prompt": (
            "Edit this photo to add a vibrant Holi powder effect. "
            "Do NOT change the person's face structure, identity, expression, pose, hands, or original outfit. "
            "Add these effects: (1) A sharp, high-speed burst of distinct Holi powder granules erupting **in front of** the subject. A spray of tiny green powder bits bursts on the left, and a bright mix of yellow and orange powder particles explodes on the right. The powder must look like sharp, individual grains and small clumps suspended in the foreground air, completely avoiding any soft, blurry background clouds or smoke. The particle spray forms a dramatic halo around the head, strictly leaving a clear, unobstructed view of the face through the center. "
            "(2) Face and neck are heavily smeared with vibrant green, yellow, and orange Holi colors. "
            "(3) The person's original outfit is heavily splattered with vibrant powder stains. "
            "(4) Background: joyful blurred crowd with festive energy, free of floating dust. "
            "Photorealistic, vibrant colors, sharp particles, 8K detail."
        ),
    },
    "female_water_1": {
        "name": "Female Holi Water (Teal/Magenta Splash)",
        "description": "Female subject with teal and magenta water splashes bursting in front of and arcing around the face.",
        "prompt": (
            "Edit this photo to add a vibrant Holi water effect. "
            "Do NOT change the person's face structure, identity, expression, pose, hands, or original outfit. "
            "Add these effects: (1) Add two dynamic, high-speed splashes of colored water bursting **in front of** the subject, arcing **around** the face and shoulders. A vibrant teal splash shoots from the left, and a magenta splash from the right. The water forms a chaotic, shimmering curtain in the foreground, but the main streams are directed to frame the head, leaving a clear view of the face through the center of the splash. "
            "(2) Face and neck have messy, wet smears of teal and magenta colors. "
            "(3) The person's original outfit is heavily splattered with wet liquid stains. "
            "(4) Background: blurred outdoor festival setting with crowd. "
            "Photorealistic, high-speed shutter, liquid physics, crystal clear water droplets."
        ),
    },
    "female_water_2": {
        "name": "Female Holi Water (Red/Blue Splash)",
        "description": "Female subject with red and blue water splashes bursting in front of and arcing around the face.",
        "prompt": (
            "Edit this photo to add a vibrant Holi water effect. "
            "Do NOT change the person's face structure, identity, expression, pose, hands, or original outfit. "
            "Add these effects: (1) Add two massive, dynamic splashes of colored water bursting **in front of** the subject. A bright red splash erupts from the left, and a vibrant blue splash from the right. The water forms a dramatic, arching frame **around** the subject's head in the foreground, ensuring the face remains perfectly clear and visible through the center of the action. "
            "(2) Face and neck are smeared with vibrant, wet red and blue Holi colors. "
            "(3) The person's original outfit appears wet with heavy, colorful liquid streaks and splatters. "
            "(4) Background: festive outdoor scene with natural sunlight and joyful energy. "
            "Photorealistic, dynamic liquid motion, sharp droplets, shallow depth of field."
        ),
    },

    # ── MALE TEMPLATES (Updated for foreground splash framing the face) ──────
"male_powder_1": {
        "name": "Male Holi Powder (Green/Yellow Particles)",
        "description": "Male subject with sharp bursts of green and yellow powder bits framing the face.",
        "prompt": (
            "Edit this photo to add a vibrant Holi powder effect. "
            "Do NOT change the person's face structure, identity, expression, pose, hands, or original outfit. "
            "Add these effects: (1) A dynamic burst of crisp, tiny Holi powder particles erupting intensely **in front of** the head and shoulders. A sharp spray of green powder granules bursts on the left, and a massive explosion of yellow powder bits on the right. The effect should look like individual, sharply focused grains of powder frozen in time, acting as a vivid foreground element. There should be NO soft, smoky background clouds of powder. Ensure the facial features remain completely clear and unobstructed through a central opening in the particle burst. "
            "(2) Vivid smears of red, green, and yellow powder already on the forehead, cheeks, and neck. "
            "(3) The person's original clothing is splattered with thick powder patches. "
            "(4) Background: heavily blurred outdoor Holi festival scene, free of floating dust clouds. "
            "Photorealistic, high-speed macro photography, sharp particles, cinematic powder physics."
        ),
    },
    "male_powder_2": {
        "name": "Male Holi Powder (Pink/Blue Particles)",
        "description": "Male subject with sharp bursts of pink and blue powder bits framing the face.",
        "prompt": (
            "Edit this photo to add a vibrant Holi powder effect. "
            "Do NOT change the person's face structure, identity, expression, pose, hands, or original outfit. "
            "Add these effects: (1) Surround the subject with a high-speed burst of distinct, granular Holi powder particles blooming **in front of** the subject. A sharp spray of pink powder bits erupts on the left, and bright blue powder granules explode on the right. The powder must be rendered as crisp, individual grains and tiny clumps suspended in the foreground air, without any soft or smoky background clouds. The particles form a vibrant halo around the head, leaving the face completely visible and uncovered through the center. "
            "(2) Face and neck are heavily smeared with vibrant red, pink, and blue Holi colors. "
            "(3) The person's original outfit is heavily splattered with vibrant splatches of pink and blue powder. "
            "(4) Background: joyful blurred crowd with festive energy, free of floating dust. "
            "Photorealistic, vibrant colors, sharp particles, 8K detail."
        ),
    },
    "male_water_1": {
        "name": "Male Holi Water (Blue/Magenta Splash)",
        "description": "Male subject with blue and magenta water splashes bursting in front of and arcing around the face.",
        "prompt": (
            "Edit this photo to add a vibrant Holi water effect. "
            "Do NOT change the person's face structure, identity, expression, pose, hands, or original outfit. "
            "Add these effects: (1) Add two dynamic, high-speed splashes of colored water bursting **in front of** the subject, creating a foreground 'liquid frame' effect. A vibrant blue splash shoots from the left, and a magenta and yellow mixed splash from the right. The liquid bursts around the face and shoulders, leaving the central facial features completely clear and untouched by the main splash. "
            "(2) Face and neck have messy, wet smears of blue, pink, and yellow colors. "
            "(3) The person's original outfit is heavily splattered with wet blue and magenta liquid stains. "
            "(4) Background: blurred outdoor festival setting with crowd. "
            "Photorealistic, high-speed shutter, liquid physics, crystal clear water droplets."
        ),
    },
    "male_water_2": {
        "name": "Male Holi Water (Pink/Blue Splash)",
        "description": "Male subject with pink and blue water splashes bursting in front of and arcing around the face.",
        "prompt": (
            "Edit this photo to add a vibrant Holi water effect. "
            "Do NOT change the person's face structure, identity, expression, pose, hands, or original outfit. "
            "Add these effects: (1) Add two dynamic, high-speed splashes of colored water bursting **in front of** the subject, looking like liquid wings arcing **around** the face. A bright pink splash erupts from the left, and a vibrant blue splash from the right. The water forms a dramatic foreground element, ensuring the face remains perfectly clear through the center of the splash. "
            "(2) Face and beard are smeared with vibrant, wet blue and yellow Holi colors. "
            "(3) The person's original outfit appears wet with heavy, colorful liquid streaks and splatters. "
            "(4) Background: festive outdoor scene with natural sunlight and joyful energy. "
            "Photorealistic, dynamic liquid motion, sharp droplets, shallow depth of field."
        ),
    },
}

# ---------- Helpers ----------

def decode_b64(image_b64: str) -> bytes:
    """Strip optional data URI prefix and decode base64 to bytes."""
    if "," in image_b64:
        image_b64 = image_b64.split(",", 1)[1]
    return base64.b64decode(image_b64)


def upload_bytes_to_s3(file_bytes: bytes, filename: str) -> str:
    """Upload raw bytes to S3 and return a valid public HTTPS URL."""
    import re
    if filename.lower().endswith((".jpg", ".jpeg")):
        content_type = "image/jpeg"
    elif filename.lower().endswith(".png"):
        content_type = "image/png"
    else:
        content_type = "application/octet-stream"

    # Sanitize filename: replace spaces and unsafe URL characters with underscores
    safe_filename = re.sub(r"[^A-Za-z0-9._-]", "_", filename)

    s3_key = f"holi_inputs/{uuid.uuid4().hex}_{safe_filename}"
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
    """List all available Holi style templates."""
    return [
        {"template_id": tid, "name": t["name"], "description": t["description"]}
        for tid, t in TEMPLATES.items()
    ]


@app.post("/generate-holi", response_model=HoliResponse)
async def generate_holi(body: HoliRequest):
    """
    Accepts either:
      - image_url  → used directly (no S3 upload needed)
      - image_b64  → decoded and uploaded to S3 first
    template_id selects the style: "powder" (default) or "colored_water"
    Then calls FAL nano-banana-pro/edit and returns the generated image URL.
    """
    # 0. Resolve template
    template = TEMPLATES.get(body.template_id)
    if not template:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown template_id '{body.template_id}'. Valid options: {list(TEMPLATES.keys())}"
        )
    prompt = template["prompt"]
    print(f"⏳ Processing file: {body.filename} | template: {body.template_id}")

    # 1. Resolve image URL
    if body.image_url:
        # Frontend already uploaded to S3 — use URL directly
        print(f"🔗 Using provided URL: {body.image_url}")
        image_url = body.image_url

    elif body.image_b64:
        # Decode base64 and upload to S3
        try:
            file_bytes = decode_b64(body.image_b64)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid base64 image: {e}")
        try:
            image_url = upload_bytes_to_s3(file_bytes, body.filename)
            print(f"☁️  Uploaded to S3: {image_url}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"S3 upload failed: {e}")

    else:
        raise HTTPException(
            status_code=400,
            detail="Provide either 'image_url' or 'image_b64'."
        )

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
                "image_urls": [image_url], 
                # "aspect_ratio": "2:3",  # nano-banana-pro takes a list
                "image_size": "1024x1536",
            },
            with_logs=True,
            on_queue_update=on_queue_update,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"FAL API error: {e}")

    # 4. Extract and return the generated image URL
    # Kling returns: {"works": [{"url": "..."}]} or {"images": [{"url": "..."}]}
    try:
        works = result.get("works") or result.get("images") or []
        generated_url = works[0]["url"]
    except (KeyError, IndexError, TypeError):
        raise HTTPException(status_code=502, detail=f"Unexpected FAL response: {result}")

    print(f"✅ Generated: {generated_url}")
    return HoliResponse(url=generated_url, template_id=body.template_id)


@app.get("/health")
def health():
    return {"status": "ok"}