import os
import io
import uuid
import base64
import httpx
import boto3
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from dotenv import load_dotenv
from PIL import Image
from google import genai
from google.genai import types

load_dotenv(override=True)

# ── Google API key ──────────────────────────────────────────────────────────
# Set GOOGLE_API_KEY in your .env file or the environment.
# The google-genai SDK will automatically pick it up from the env, but we
# also support an explicit override here.
GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")
if not GOOGLE_API_KEY:
    raise RuntimeError("GOOGLE_API_KEY is not set. Add it to .env or your environment.")

gemini_client = genai.Client(api_key=GOOGLE_API_KEY)
GEMINI_MODEL = "gemini-3-pro-image-preview"

# Local folder to also save generated images for inspection
OUTPUT_DIR = Path("outputs")
OUTPUT_DIR.mkdir(exist_ok=True)

app = FastAPI(title="Holi Image Generator (Gemini)", version="1.0.0")

# ── S3 setup ────────────────────────────────────────────────────────────────
s3_client = boto3.client("s3")
S3_BUCKET = "xmp-video-bucket"


# ── Request / Response models ────────────────────────────────────────────────

class HoliRequest(BaseModel):
    image_url: str | None = None     # direct public URL (e.g. already on S3)
    image_b64: str | None = None     # base64-encoded image (with or without data URI prefix)
    filename: str = "image.png"      # used for content-type detection when uploading b64
    template_id: str = "powder"      # "powder" | "colored_water"
    aspect_ratio: str = "2:3"        # Gemini-supported: "1:1","2:3","3:2","3:4","4:3",
                                     # "4:5","5:4","9:16","16:9","21:9"
    resolution: str = "2K"           # "1K" | "2K" | "4K"

class HoliResponse(BaseModel):
    url: str           # generated image URL (S3 public)
    template_id: str   # template that was applied


# ── Templates (identical to main.py) ─────────────────────────────────────────

TEMPLATES: dict[str, dict] = {
    # ── FEMALE TEMPLATES (Identity-Locked Caricature Figures - Real Head/Illustrated Body Style) ────
    "female_scientist": {
        "name": "Girl Scientist Caricature",
        "description": "Real photographic head on a small, 2D illustrated scientist body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP the original head angle, pose, and exact expression perfectly. "
            "Real human skin texture and PRESERVE THE ORIGINAL FULL-LENGTH HAIR with zero edits. Do NOT chop or cut the hair; keep its natural length and flow exactly as in the input image. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in a white lab coat over a floral dress. "
            "If a neck is visible, it must be part of the 2D illustration and blended into the body. "
            "The original long hair (if any) should naturally fall over the illustrated outfit. "
            "The body features thick black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED science lab with bold lines and vibrant colors."
        ),
    },
    "female_astronaut": {
        "name": "Girl Astronaut Caricature",
        "description": "Real photographic head on a small, 2D illustrated astronaut body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP the original head angle, pose, and exact expression perfectly. "
            "Real human skin texture and PRESERVE THE ORIGINAL FULL-LENGTH HAIR with zero edits. Do NOT chop or cut the hair; keep its natural length and flow exactly as in the input image. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in a sleek white spacesuit with pink accents. "
            "If a neck is visible, it must be animated and blended into the 2D suit. "
            "The original long hair (if any) should naturally fall over the illustrated outfit. "
            "The body features bold black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED deep space with stylized stars."
        ),
    },
    "female_superhero": {
        "name": "Girl Superhero Caricature",
        "description": "Real photographic head on a small, 2D illustrated superhero body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP the original head angle, pose, and exact expression perfectly. "
            "Real human skin texture and PRESERVE THE ORIGINAL FULL-LENGTH HAIR with zero edits. Do NOT chop or cut the hair; keep its natural length and flow exactly as in the input image. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in a teal and gold SUPERHERO SUIT with a bright red cape. "
            "If a neck is visible, it must be part of the 2D illustration and blended into the superhero suit. "
            "The original long hair (if any) should naturally fall over the illustrated outfit. "
            "The body features bold black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED sunset cityscape in comic-book style."
        ),
    },
    "female_doctor": {
        "name": "Girl Doctor Caricature",
        "description": "Real photographic head on a small, 2D illustrated doctor body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP original head angle, pose, and expression perfectly. "
            "Real human skin texture and PRESERVE THE ORIGINAL FULL-LENGTH HAIR with zero edits. Do NOT chop or cut the hair; keep its natural length and flow exactly as in the input image. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in teal scrubs and a white coat. "
            "If a neck is visible, it must be part of the 2D illustration. "
            "The original long hair (if any) should naturally fall over the illustrated outfit. "
            "The body features thick black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED modern hospital hallway with clean lines."
        ),
    },
    "female_chef": {
        "name": "Girl Chef Caricature",
        "description": "Real photographic head on a small, 2D illustrated chef body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP the original head angle, pose, and hair exactly as in the photo. "
            "Real human skin texture and PRESERVE THE ORIGINAL FULL-LENGTH HAIR with zero edits. Do NOT chop or cut the hair; keep its natural length and flow exactly as in the input image. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in a chef's jacket and tall white hat. "
            "Any visible neck must be part of the 2D animation. "
            "The original long hair (if any) should naturally fall over the illustrated outfit. "
            "The body features bold black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED professional kitchen with stylized details."
        ),
    },
    "female_pilot": {
        "name": "Girl Pilot Caricature",
        "description": "Real photographic head on a small, 2D illustrated pilot body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP original head angle and pose perfectly. "
            "Real human skin and PRESERVE THE ORIGINAL FULL-LENGTH HAIR with zero edits. Do NOT chop or cut the hair; keep its natural length and flow exactly as in the input image. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in a brown leather flight jacket. "
            "If a neck is visible, it must be animated and blended into the 2D body. "
            "The original long hair (if any) should naturally fall over the illustrated outfit. "
            "The body features bold black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED airfield and blue sky with bold clouds."
        ),
    },
    "female_athlete": {
        "name": "Girl Soccer Star Caricature",
        "description": "Real photographic head on a small, 2D illustrated athlete body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP original head angle, pose, and expression perfectly. "
            "Real human skin and PRESERVE THE ORIGINAL FULL-LENGTH HAIR with zero edits. Do NOT chop or cut the hair; keep its natural length and flow exactly as in the input image. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in a soccer jersey. "
            "The neck must be part of the 2D illustration. "
            "The original long hair (if any) should naturally fall over the illustrated outfit. "
            "The body features thick black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED stadium with bright lights and bold colors."
        ),
    },
    "female_firefighter": {
        "name": "Girl Firefighter Caricature",
        "description": "Real photographic head on a small, 2D illustrated firefighter body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP original head angle and posing perfectly. "
            "Real human skin and PRESERVE THE ORIGINAL FULL-LENGTH HAIR with zero edits. Do NOT chop or cut the hair; keep its natural length and flow exactly as in the input image. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in yellow protective gear with a red helmet. "
            "Any visible neck must be animated and part of the 2D body. "
            "The original long hair (if any) should naturally fall over the illustrated outfit. "
            "The body features bold black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED red fire truck in stylized art."
        ),
    },

    # ── MALE TEMPLATES (Identity-Locked Caricature Figures - Real Head/Illustrated Body Style) ──────
    "male_scientist": {
        "name": "Boy Scientist Caricature",
        "description": "Real photographic head on a small, 2D illustrated scientist body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP original head angle, pose, and natural hair perfectly with zero edits. "
            "Real human skin texture. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in a white lab coat. "
            "If a neck is visible, it must be part of the 2D illustration. "
            "The body features thick black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED high-tech laboratory."
        ),
    },
    "male_astronaut": {
        "name": "Boy Astronaut Caricature",
        "description": "Real photographic head on a small, 2D illustrated astronaut body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP original head angle, pose, and hair perfectly with zero edits. "
            "Real human skin texture. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in a bulky white spacesuit. "
            "The neck must be animated and blended into the suit. "
            "The body features bold black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED Earth seen from the moon."
        ),
    },
    "male_superhero": {
        "name": "Boy Superhero Caricature",
        "description": "Real photographic head on a small, 2D illustrated superhero body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP original head angle, pose, and natural hair perfectly with zero edits. "
            "Real natural skin and face features. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in a navy and orange SUPERHERO SUIT with a long cape. "
            "If a neck is visible, it must be part of the 2D illustration and blended into the superhero suit. "
            "The body features thick black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED comic-style city skyline."
        ),
    },
    "male_doctor": {
        "name": "Boy Doctor Caricature",
        "description": "Real photographic head on a small, 2D illustrated doctor body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP original head angle, pose, and hair perfectly with zero modifications. "
            "Real human skin texture. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in blue scrubs and a white coat. "
            "Any visible neck must be part of the 2D animation. "
            "The body features thick black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED modern hospital hallway."
        ),
    },
    "male_chef": {
        "name": "Boy Chef Caricature",
        "description": "Real photographic head on a small, 2D illustrated chef body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP original head angle, pose, and hair perfectly with zero edits. "
            "Real human skin texture. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in a white chef's jacket and hat. "
            "If a neck is visible, it must be part of the 2D illustration. "
            "The body features bold black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED professional kitchen."
        ),
    },
    "male_pilot": {
        "name": "Boy Pilot Caricature",
        "description": "Real photographic head on a small, 2D illustrated pilot body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP original head angle and posing perfectly with zero modifications. "
            "Real human skin and real hair. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in a pilot uniform and cap. "
            "The neck must be animated and blended into the 2D body. "
            "The body features thick black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED airplane cockpit."
        ),
    },
    "male_athlete": {
        "name": "Boy Basketball Star Caricature",
        "description": "Real photographic head on a small, 2D illustrated athlete body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP original head angle, pose, and hair perfectly with no edits. "
            "Real human skin. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in a basketball jersey. "
            "If a neck is visible, it must be part of the 2D animation. "
            "The body features thick black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED basketball arena."
        ),
    },
    "male_firefighter": {
        "name": "Boy Firefighter Caricature",
        "description": "Real photographic head on a small, 2D illustrated firefighter body.",
        "prompt": (
            "A high-resolution photograph. "
            "HEAD: Directly transplant the 100% AUTHENTIC head from the input image. "
            "KEEP original head angle and posing perfectly with no AI edits. "
            "Real human skin and real hair. "
            "BODY & NECK: A small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature body in yellow protective gear and a red helmet. "
            "Any visible neck must be animated and part of the 2D illustration. "
            "The body features bold black ink outlines and sharp cel-shading. "
            "NO BASE: No pedestal. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED red fire truck."
        ),
    },
    "group_caricature": {
        "name": "Group Caricature",
        "description": "Real photographic heads for everyone on small, 2D illustrated professional outfits.",
        "prompt": (
            "A high-resolution photograph of a group of people. "
            "HEADS: Directly transplant the 100% AUTHENTIC heads for EVERY person from the input image. "
            "KEEP original head angles, poses, and exact expressions for each person perfectly. "
            "Real human skin texture and PRESERVE THE ORIGINAL FULL-LENGTH HAIR for everyone with zero edits. Do NOT chop or cut the hair; keep its natural length and flow as it appears in the photo. "
            "BODIES & NECKS: Each person is assigned a UNIQUE, different professional outfit from this list: (Astronaut spacesuit, Superhero suit, Chef jacket, Scientist lab coat, Pilot uniform, Doctor scrubs). "
            "The bodies are small, disproportionately scaled, 2D HAND-DRAWN ILLUSTRATED caricature bodies. "
            "The outfits feature bold black ink outlines and sharp cel-shading. "
            "If necks are visible, they must be part of the 2D illustration. The original long hair (if any) should naturally fall over the illustrated outfits. "
            "NO BASE: No pedestals. "
            "BACKGROUND: A 2D ILLUSTRATED/ANIMATED classroom setting with a large chalkboard (blackboard) covered in stylized chalk drawings and doodles."
        ),
    },
}


# ── Helpers ──────────────────────────────────────────────────────────────────

def decode_b64(image_b64: str) -> bytes:
    """Strip optional data URI prefix and decode base64 to bytes."""
    if "," in image_b64:
        image_b64 = image_b64.split(",", 1)[1]
    return base64.b64decode(image_b64)


def mime_from_filename(filename: str) -> str:
    fn = filename.lower()
    if fn.endswith((".jpg", ".jpeg")):
        return "image/jpeg"
    if fn.endswith(".webp"):
        return "image/webp"
    return "image/png"


def upload_bytes_to_s3(file_bytes: bytes, filename: str) -> str:
    """Upload raw bytes to S3 and return a public HTTPS URL."""
    import re
    content_type = mime_from_filename(filename)
    safe_filename = re.sub(r"[^A-Za-z0-9._-]", "_", filename)
    s3_key = f"holi_outputs/{uuid.uuid4().hex}_{safe_filename}"
    s3_client.put_object(
        Bucket=S3_BUCKET,
        Key=s3_key,
        Body=file_bytes,
        ACL="public-read",
        ContentType=content_type,
    )
    region = boto3.session.Session().region_name
    return f"https://{S3_BUCKET}.s3.{region}.amazonaws.com/{s3_key}"


# ── Endpoints ────────────────────────────────────────────────────────────────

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
      - image_url  → fetched and sent to Gemini as image bytes
      - image_b64  → decoded and sent to Gemini directly
    template_id selects the style: "powder" (default) or "colored_water"
    Then calls Gemini gemini-3-pro-image-preview, uploads the result to S3,
    and returns the public URL.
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

    # 1. Get raw image bytes + mime type
    if body.image_url:
        print(f"🔗 Fetching image from URL: {body.image_url}")
        try:
            resp = httpx.get(body.image_url, follow_redirects=True, timeout=30)
            resp.raise_for_status()
            image_bytes = resp.content
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Could not fetch image URL: {e}")
        # Try to detect mime type from Content-Type header, fall back to filename
        ct = resp.headers.get("content-type", "")
        mime_type = ct.split(";")[0].strip() if ct else mime_from_filename(body.filename)

    elif body.image_b64:
        try:
            image_bytes = decode_b64(body.image_b64)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid base64 image: {e}")
        mime_type = mime_from_filename(body.filename)

    else:
        raise HTTPException(
            status_code=400,
            detail="Provide either 'image_url' or 'image_b64'."
        )

    # 2. Call Gemini via Chat API (gemini-3-pro-image-preview)
    # Exactly as shown in Google docs: client.chats.create + chat.send_message
    print(f"🤖 Calling {GEMINI_MODEL} | aspect_ratio: {body.aspect_ratio} | resolution: {body.resolution}")
    try:
        # Open image bytes as PIL so chat.send_message can accept it directly
        pil_image = Image.open(io.BytesIO(image_bytes))

        chat = gemini_client.chats.create(
            model=GEMINI_MODEL,
            config=types.GenerateContentConfig(
                response_modalities=["TEXT", "IMAGE"],
                image_config=types.ImageConfig(
                    aspect_ratio=body.aspect_ratio,
                    image_size=body.resolution,
                ),
            ),
        )

        # Send image + prompt as a list (the pattern from Google docs)
        response = chat.send_message([pil_image, prompt])

    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Gemini API error: {e}")

    # 3. Extract image from response — pattern straight from Google docs
    generated_image_bytes: bytes | None = None
    local_path: str | None = None

    for part in response.parts:
        if part.text is not None:
            # Print everything the model says
            print(f"💬 Gemini says: {part.text}")
            continue

        if part.inline_data is not None:
            # inline_data.data is raw bytes (or occasionally a base64 string)
            raw = part.inline_data.data
            if isinstance(raw, str):
                raw = base64.b64decode(raw)

            if raw:
                generated_image_bytes = raw

                # Also save locally using as_image().save(path) — no format kwarg
                try:
                    img_obj = part.as_image()
                    if img_obj is not None:
                        local_filename = f"outputs/gemini_holi_{uuid.uuid4().hex}.png"
                        img_obj.save(local_filename)   # SDK Image.save only takes a path
                        local_path = local_filename
                        print(f"💾 Saved locally: {local_filename}")
                except Exception as ex:
                    print(f"⚠️  Local save failed (non-fatal): {ex}")

                break

    if not generated_image_bytes:
        raise HTTPException(
            status_code=502,
            detail="Gemini returned no image in the response."
        )

    # 4. Upload result to S3 and return
    out_filename = f"gemini_holi_{uuid.uuid4().hex}.png"
    try:
        generated_url = upload_bytes_to_s3(generated_image_bytes, out_filename)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"S3 upload failed: {e}")

    print(f"✅ Generated & uploaded: {generated_url}")
    return HoliResponse(url=generated_url, template_id=body.template_id)


@app.get("/health")
def health():
    return {"status": "ok", "backend": "gemini", "model": GEMINI_MODEL}
