import os
import uuid
import base64
import random
import io
import requests
import fal_client
import boto3
from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from dotenv import load_dotenv
from PIL import Image

load_dotenv(override=True)

# FAL API key (loaded via load_dotenv from .env)
# os.environ["FAL_KEY"] = "5acc9e16-8997-..." (REMOVED)

app = FastAPI(title="Holi Image Generator", version="1.0.0")

# S3 setup
s3_client = boto3.client("s3")
S3_BUCKET = "xmp-video-bucket"
# OVERLAY_IMAGE_URL = "https://xmp-video-bucket.s3.ap-south-1.amazonaws.com/test_images/Frame-01.png"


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

TEMPLATES: dict[str, dict] = {
    # ── FEMALE TEMPLATES (Realistic Head on Athletic Female Figure) ──
    "female_csk": {
        "name": "Female Player - Yellow Kit",
        "description": "Realistic female figure in a clean yellow cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "ref_image_url": "https://xmp-video-bucket.s3.ap-south-1.amazonaws.com/reference_jerseys/csk_jersey.png",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image, preserving their exact expression, head angle, and features. Keep the original skin texture and facial lighting. Integrate the hair naturally with the head, matching its length and flow to the pose. "
            "BODY: A photorealistic female body figure, athletic build, standing upright in a confident pose. The jersey must look exactly like the reference jersey in the second image. It is a vibrant canary yellow with clean lines and subtle blue and gold trim. Bold blue and gold 'IPL 2026' text is centered on the chest. No sponsor logos. The matching trousers are yellow. "
            "BACKGROUND: Standing on the cricket field. In the background, the stadium stands are packed with a vibrant, high-energy crowd. Fans are visible cheering, waving yellow flags, and celebrating. Soft bokeh on the crowd to maintain focus on the player. Cinematic stadium lighting."
        ),
    },
    "female_mi": {
        "name": "Female Player - Blue and Gold Kit",
        "description": "Realistic female figure in a clean blue and gold cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "ref_image_url": "https://xmp-video-bucket.s3.ap-south-1.amazonaws.com/reference_jerseys/mi_jersey.png",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image, preserving expression and angle. Keep the original skin texture. "
            "BODY: A photorealistic female body figure, athletic build, standing in a confident pose. The jersey must look exactly like the reference jersey in the second image. It is deep sapphire blue with metallic gold trim and patterns. Bold gold 'IPL 2026' text is centered on the chest. No sponsor logos. Matching blue trousers. "
            "BACKGROUND: Standing on the cricket field. The background shows blurred stadium stands filled with a roaring crowd waving blue flags and cheering. Bright stadium floodlights illuminate the scene."
        ),
    },
    "female_rcb": {
        "name": "Female Player - Red and Black Kit",
        "description": "Realistic female figure in a clean red and black cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "ref_image_url": "https://xmp-video-bucket.s3.ap-south-1.amazonaws.com/reference_jerseys/rcb_jersey.png",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image, preserving expression and angle. Keep the original skin texture. "
            "BODY: A photorealistic female body figure, athletic build, standing in a confident pose. The jersey must look exactly like the reference jersey in the second image. It is split horizontally: the top half (shoulders and upper chest) is solid black/navy, and the bottom half is vibrant red. The sleeves are solid black/navy. Bold gold 'IPL 2026' text is centered on the chest. No sponsor logos. The trousers are vibrant red. "
            "BACKGROUND: Standing on the cricket field. Behind the player, the stadium stands are overflowing with fans in red, cheering wildly and waving flags. Dynamic stadium atmosphere with bright lights."
        ),
    },
    "female_dc": {
        "name": "Female Player - Blue and Red Kit",
        "description": "Realistic female figure in a clean blue and red cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image, preserving expression and angle. "
            "BODY: A photorealistic female body figure, athletic build, standing in a confident pose. The jersey is a vibrant royal blue with red and white side panels. Bold red and white 'IPL 2026' text is centered on the chest. No sponsor logos. Blue trousers. "
            "BACKGROUND: Standing on the cricket field. The background features the stadium stands packed with a cheering crowd waving blue and red flags. Atmospheric stadium lighting."
        ),
    },
    "female_kkr": {
        "name": "Female Player - Purple and Gold Kit",
        "description": "Realistic female figure in a clean purple and gold cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image, preserving expression and angle. "
            "BODY: A photorealistic female body figure, athletic build, standing in a confident pose. The jersey is a luxurious deep purple with metallic gold piping. Bold gold 'IPL 2026' text is centered on the chest. No sponsor logos. Purple trousers. "
            "BACKGROUND: Standing on the cricket field. In the background, the stands are filled with fans waving purple and gold flags, cheering enthusiastically. Night stadium lighting."
        ),
    },
    "female_pbks": {
        "name": "Female Player - Red and Silver Kit",
        "description": "Realistic female figure in a clean red and silver cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image. "
            "BODY: A photorealistic female body figure, athletic build, standing in a confident pose. The jersey is a bold crimson red with silver trim. Bold silver 'IPL 2026' text is centered on the chest. No sponsor logos. Red trousers. "
            "BACKGROUND: Standing on the cricket field. The background shows a massive crowd in the stands cheering and waving red banners. Cinematic lighting from stadium towers."
        ),
    },
    "female_rr": {
        "name": "Female Player - Pink and Blue Kit",
        "description": "Realistic female figure in a clean pink and blue cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image. "
            "BODY: A photorealistic female body figure, athletic build, standing in a confident pose. The jersey is vibrant hot pink with navy blue accents. Bold navy blue 'IPL 2026' text is centered on the chest. No sponsor logos. Navy blue trousers. "
            "BACKGROUND: Standing on the cricket field. Behind the player, the stands are packed with a roaring crowd waving pink flags. Bright, clear stadium lighting."
        ),
    },
    "female_lsg": {
        "name": "Female Player - Cyan-Blue Kit",
        "description": "Realistic female figure in a clean cyan-blue cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image. "
            "BODY: A photorealistic female body figure, athletic build, standing in a confident pose. The jersey is cyan-blue with green and orange accents. Bold orange 'IPL 2026' text is centered on the chest. No sponsor logos. Cyan trousers. "
            "BACKGROUND: Standing on the cricket field. The background features stadium stands filled with cheering fans waving cyan flags. Modern stadium environment."
        ),
    },
    "female_gt": {
        "name": "Female Player - Dark Blue and Gold Kit",
        "description": "Realistic female figure in a clean dark blue and gold cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image. "
            "BODY: A photorealistic female body figure, athletic build, standing in a confident pose. The jersey is a sophisticated dark navy blue with metallic gold trim. Bold gold 'IPL 2026' text is centered on the chest. No sponsor logos. Dark blue trousers. "
            "BACKGROUND: Standing on the cricket field. In the background, the massive stadium stands are full of cheering fans waving navy and gold banners. Dramatic floodlight lighting."
        ),
    },
    "female_srh": {
        "name": "Female Player - Orange and Black Kit",
        "description": "Realistic female figure in a clean orange and black cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image. "
            "BODY: A photorealistic female body figure, athletic build, standing in a confident pose. The jersey is vibrant orange with black sleeve patterns. Bold black 'IPL 2026' text is centered on the chest. No sponsor logos. Black trousers. "
            "BACKGROUND: Standing on the cricket field. The background shows stadium stands with a massive crowd cheering and waving orange flags. Golden hour stadium lighting."
        ),
    },

    # ── MALE TEMPLATES (Realistic Head on Athletic Male Figure) ──────
    "male_csk": {
        "name": "Male Player - Yellow Kit",
        "description": "Realistic male figure in a clean yellow cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "ref_image_url": "https://xmp-video-bucket.s3.ap-south-1.amazonaws.com/reference_jerseys/csk_jersey.png",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image, preserving their exact expression, head angle, and features. Keep original skin texture and facial hair. "
            "BODY: A photorealistic male body figure, athletic build, standing upright in a confident pose. The jersey must look exactly like the reference jersey in the second image. It is a vibrant canary yellow with clean lines and subtle blue and gold trim. Bold blue and gold 'IPL 2026' text is centered on the chest. No sponsor logos. The matching trousers are yellow. "
            "BACKGROUND: Standing on the cricket field. In the background, the stadium stands are packed with a vibrant crowd. Fans are visible cheering and waving yellow flags. Cinematic stadium lighting."
        ),
    },
    "male_mi": {
        "name": "Male Player - Blue and Gold Kit",
        "description": "Realistic male figure in a clean blue and gold cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "ref_image_url": "https://xmp-video-bucket.s3.ap-south-1.amazonaws.com/reference_jerseys/mi_jersey.png",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image, preserving facial hair and skin texture. "
            "BODY: A photorealistic male body figure, athletic build, standing in a confident pose. The jersey must look exactly like the reference jersey in the second image. It is deep sapphire blue with metallic gold trim and patterns. Bold gold 'IPL 2026' text is centered on the chest. No sponsor logos. Blue trousers. "
            "BACKGROUND: Standing on the cricket field. The background shows blurred stadium stands filled with a roaring crowd waving blue flags and cheering."
        ),
    },
    "male_rcb": {
        "name": "Male Player - Red and Black Kit",
        "description": "Realistic male figure in a clean red and black cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "ref_image_url": "https://xmp-video-bucket.s3.ap-south-1.amazonaws.com/reference_jerseys/rcb_jersey.png",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image, preserving facial hair and skin texture. "
            "BODY: A photorealistic male body figure, athletic build, standing in a confident pose. The jersey must look exactly like the reference jersey in the second image. It is split horizontally: the top half (shoulders and upper chest) is solid black/navy, and the bottom half is vibrant red. The sleeves are solid black/navy. Bold gold 'IPL 2026' text is centered on the chest. No sponsor logos. The trousers are vibrant red. "
            "BACKGROUND: Standing on the cricket field. Behind the player, the stadium stands are overflowing with fans in red, cheering wildly and waving flags. Dynamic stadium lights."
        ),
    },
    "male_dc": {
        "name": "Male Player - Blue and Red Kit",
        "description": "Realistic male figure in a clean blue and red cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image. "
            "BODY: A photorealistic male body figure, athletic build, standing in a confident pose. The jersey is royal blue with red side panels. Bold red and white 'IPL 2026' text is centered on the chest. No sponsor logos. Blue trousers. "
            "BACKGROUND: Standing on the cricket field. The background features the stadium stands packed with a cheering crowd waving blue and red flags."
        ),
    },
    "male_kkr": {
        "name": "Male Player - Purple and Gold Kit",
        "description": "Realistic male figure in a clean purple and gold cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image. "
            "BODY: A photorealistic male body figure, athletic build, standing in a confident pose. The jersey is deep purple with metallic gold trim. Bold gold 'IPL 2026' text is centered on the chest. No sponsor logos. Purple trousers. "
            "BACKGROUND: Standing on the cricket field. In the background, the stands are filled with fans waving purple and gold flags, cheering enthusiastically."
        ),
    },
    "male_pbks": {
        "name": "Male Player - Red and Silver Kit",
        "description": "Realistic male figure in a clean red and silver cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image. "
            "BODY: A photorealistic male body figure, athletic build, standing in a confident pose. The jersey is crimson red with silver trim. Bold silver 'IPL 2026' text is centered on the chest. No sponsor logos. Red trousers. "
            "BACKGROUND: Standing on the cricket field. The background shows a massive crowd in the stands cheering and waving red banners."
        ),
    },
    "male_rr": {
        "name": "Male Player - Pink and Blue Kit",
        "description": "Realistic male figure in a clean pink and blue cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image. "
            "BODY: A photorealistic male body figure, athletic build, standing in a confident pose. The jersey is vibrant hot pink with navy blue accents. Bold navy blue 'IPL 2026' text is centered on the chest. No sponsor logos. Navy blue trousers. "
            "BACKGROUND: Standing on the cricket field. Behind the player, the stands are packed with a roaring crowd waving pink flags."
        ),
    },
    "male_lsg": {
        "name": "Male Player - Cyan-Blue Kit",
        "description": "Realistic male figure in a clean cyan-blue cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image. "
            "BODY: A photorealistic male body figure, athletic build, standing in a confident pose. The jersey is cyan-blue with green and orange accents. Bold orange 'IPL 2026' text is centered on the chest. No sponsor logos. Cyan trousers. "
            "BACKGROUND: Standing on the cricket field. The background features stadium stands filled with cheering fans waving cyan flags."
        ),
    },
    "male_gt": {
        "name": "Male Player - Dark Blue and Gold Kit",
        "description": "Realistic male figure in a clean dark blue and gold cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image. "
            "BODY: A photorealistic male body figure, athletic build, standing in a confident pose. The jersey is dark navy blue with metallic gold trim. Bold gold 'IPL 2026' text is centered on the chest. No sponsor logos. Dark blue trousers. "
            "BACKGROUND: Standing on the cricket field. In the background, the massive stadium stands are full of cheering fans waving navy and gold banners."
        ),
    },
    "male_srh": {
        "name": "Male Player - Orange and Black Kit",
        "description": "Realistic male figure in a clean orange and black cricket kit with 'IPL 2026', standing in a stadium with cheering fans.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the user's authentic head from the source image. "
            "BODY: A photorealistic male body figure, athletic build, standing in a confident pose. The jersey is vibrant orange with black accents. Bold black 'IPL 2026' text is centered on the chest. No sponsor logos. Black trousers. "
            "BACKGROUND: Standing on the cricket field. The background shows stadium stands with a massive crowd cheering and waving orange flags."
        ),
    },

    # ── KID TEMPLATES (Realistic Head on Child Figure) ──────
    "kid_csk": {
        "name": "Kid Player - Yellow Kit",
        "description": "Realistic child figure in a clean yellow cricket kit with 'IPL 2026', standing in a stadium.",
        "ref_image_url": "https://xmp-video-bucket.s3.ap-south-1.amazonaws.com/reference_jerseys/csk_jersey.png",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the child's authentic head from the source image, preserving expression and features. "
            "BODY: A photorealistic child body figure (boy or girl as per input), small build, standing in a stadium. The jersey must look exactly like the reference jersey in the second image: vibrant canary yellow with clean blue and gold trim. Bold blue and gold 'IPL 2026' text is centered on the chest. No sponsor logos. Yellow trousers. "
            "BACKGROUND: Standing on the cricket field. In the background, the stadium stands are filled with cheering fans waving yellow flags. Cinematic stadium lighting."
        ),
    },
    "kid_mi": {
        "name": "Kid Player - Blue and Gold Kit",
        "description": "Realistic child figure in a clean blue and gold cricket kit with 'IPL 2026', standing in a stadium.",
        "ref_image_url": "https://xmp-video-bucket.s3.ap-south-1.amazonaws.com/reference_jerseys/mi_jersey.png",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the child's authentic head from the source image. "
            "BODY: A photorealistic child body figure, small build, standing in a stadium. The jersey must look exactly like the reference jersey in the second image: deep sapphire blue with metallic gold trim. Bold gold 'IPL 2026' text is centered on the chest. No sponsor logos. Blue trousers. "
            "BACKGROUND: Standing on the cricket field. The background shows blurred stadium stands filled with a roaring crowd waving blue flags and cheering."
        ),
    },
    "kid_rcb": {
        "name": "Kid Player - Red and Black Kit",
        "description": "Realistic child figure in a clean red and black cricket kit with 'IPL 2026', standing in a stadium.",
        "ref_image_url": "https://xmp-video-bucket.s3.ap-south-1.amazonaws.com/reference_jerseys/rcb_jersey.png",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the child's authentic head from the source image. "
            "BODY: A photorealistic child body figure, small build. The jersey must look exactly like the reference jersey in the second image: split horizontally with black top and red bottom. Bold gold 'IPL 2026' text is centered on the chest. No sponsor logos. Red trousers. "
            "BACKGROUND: Standing on the cricket field. Behind the player, the stadium stands are overflowing with fans in red, cheering wildly."
        ),
    },
    "kid_dc": {
        "name": "Kid Player - Blue and Red Kit",
        "description": "Realistic child figure in a clean blue and red cricket kit with 'IPL 2026', standing in a stadium.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the child's authentic head from the source image. "
            "BODY: A photorealistic child body figure, small build. The jersey is vibrant royal blue with red side panels. Bold red and white 'IPL 2026' text is centered on the chest. No sponsor logos. Blue trousers. "
            "BACKGROUND: Standing on the cricket field. The background features stadium stands packed with a cheering crowd waving blue and red flags."
        ),
    },
    "kid_kkr": {
        "name": "Kid Player - Purple and Gold Kit",
        "description": "Realistic child figure in a clean purple and gold cricket kit with 'IPL 2026', standing in a stadium.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the child's authentic head from the source image. "
            "BODY: A photorealistic child body figure, small build. The jersey is luxurious deep purple with metallic gold trim. Bold gold 'IPL 2026' text is centered on the chest. No sponsor logos. Purple trousers. "
            "BACKGROUND: Standing on the cricket field. In the background, the stands are filled with fans waving purple and gold flags."
        ),
    },
    "kid_pbks": {
        "name": "Kid Player - Red and Silver Kit",
        "description": "Realistic child figure in a clean red and silver cricket kit with 'IPL 2026', standing in a stadium.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the child's authentic head from the source image. "
            "BODY: A photorealistic child body figure, small build. The jersey is bold crimson red with silver trim. Bold silver 'IPL 2026' text is centered on the chest. No sponsor logos. Red trousers. "
            "BACKGROUND: Standing on the cricket field. The background shows a massive crowd in the stands waving red banners."
        ),
    },
    "kid_rr": {
        "name": "Kid Player - Pink and Blue Kit",
        "description": "Realistic child figure in a clean pink and blue cricket kit with 'IPL 2026', standing in a stadium.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the child's authentic head from the source image. "
            "BODY: A photorealistic child body figure, small build. The jersey is vibrant hot pink with navy blue accents. Bold navy blue 'IPL 2026' text is centered on the chest. No sponsor logos. Navy blue trousers. "
            "BACKGROUND: Standing on the cricket field. Behind the player, the stands are packed with a roaring crowd waving pink flags."
        ),
    },
    "kid_lsg": {
        "name": "Kid Player - Cyan-Blue Kit",
        "description": "Realistic child figure in a clean cyan-blue cricket kit with 'IPL 2026', standing in a stadium.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the child's authentic head from the source image. "
            "BODY: A photorealistic child body figure, small build. The jersey is cyan-blue with green and orange accents. Bold orange 'IPL 2026' text is centered on the chest. No sponsor logos. Cyan trousers. "
            "BACKGROUND: Standing on the cricket field. The background features stadium stands filled with cheering fans waving cyan flags."
        ),
    },
    "kid_gt": {
        "name": "Kid Player - Dark Blue and Gold Kit",
        "description": "Realistic child figure in a clean dark blue and gold cricket kit with 'IPL 2026', standing in a stadium.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the child's authentic head from the source image. "
            "BODY: A photorealistic child body figure, small build. The jersey is a sophisticated dark navy blue with metallic gold trim. Bold gold 'IPL 2026' text is centered on the chest. No sponsor logos. Dark blue trousers. "
            "BACKGROUND: Standing on the cricket field. In the background, the massive stadium stands are full of cheering fans waving navy and gold banners."
        ),
    },
    "kid_srh": {
        "name": "Kid Player - Orange and Black Kit",
        "description": "Realistic child figure in a clean orange and black cricket kit with 'IPL 2026', standing in a stadium.",
        "prompt": (
            "A high-resolution, photorealistic shot. "
            "HEAD: Directly transplant the child's authentic head from the source image. "
            "BODY: A photorealistic child body figure, small build. The jersey is vibrant orange with black sleeve patterns. Bold black 'IPL 2026' text is centered on the chest. No sponsor logos. Black trousers. "
            "BACKGROUND: Standing on the cricket field. The background shows stadium stands with a massive crowd waving orange flags."
        ),
    },

    # ── GENERIC / OTHER TEMPLATES ──────
    "stadium_cheer": {
        "name": "Stadium Cheer",
        "description": "A wide shot of a cheering crowd in a cricket stadium.",
        "prompt": "A high-resolution, photorealistic wide shot of a massive, cheering crowd in a cricket stadium. Thousands of fans are waving various colorful team flags, wearing team jerseys, and celebrating a boundary. Bright stadium floodlights, dynamic atmosphere, cinematic lighting."
    },
    "group_caricature": {
        "name": "Generic Group Caricature",
        "description": "Realistic group of people in cricket kits.",
        "prompt": "A high-resolution, photorealistic shot of a group of people. HEADS: Directly transplant the authentic heads of all individuals from the source image. BODIES: Photorealistic body figures for all individuals, preserving their original age, height, and build (including children if present), standing together in cricket kits. BACKGROUND: Standing on a cricket field in a stadium."
    },

    # ── GROUP TEMPLATES (Handling Multiple People) ──────
    "group_csk": {
        "name": "Group - Yellow Kit",
        "description": "Realistic group of people in clean yellow cricket kits with 'IPL 2026', standing in a stadium.",
        "ref_image_url": "https://xmp-video-bucket.s3.ap-south-1.amazonaws.com/reference_jerseys/csk_jersey.png",
        "prompt": (
            "A high-resolution, photorealistic shot of a group of people. "
            "HEADS: Directly transplant the authentic heads of all individuals from the source image, preserving their exact expressions, head angles, and features. Keep original skin textures and facial details. "
            "BODIES: Photorealistic body figures for all individuals, preserving their original age, height, and build (including children if present), standing together in a confident group pose. All individuals must be wearing jerseys that look exactly like the reference jersey in the second image. It is a vibrant canary yellow with clean lines and subtle blue and gold trim. Bold blue and gold 'IPL 2026' text is centered on the chests. No sponsor logos. Matching yellow trousers. "
            "BACKGROUND: Standing together on the cricket field. In the background, the stadium stands are packed with a vibrant, high-energy crowd waving yellow flags and celebrating. Cinematic stadium lighting."
        ),
    },
    "group_mi": {
        "name": "Group - Blue and Gold Kit",
        "description": "Realistic group of people in clean blue and gold cricket kits with 'IPL 2026', standing in a stadium.",
        "ref_image_url": "https://xmp-video-bucket.s3.ap-south-1.amazonaws.com/reference_jerseys/mi_jersey.png",
        "prompt": (
            "A high-resolution, photorealistic shot of a group of people. "
            "HEADS: Directly transplant the authentic heads of all individuals from the source image, preserving their expressions and angles. Keep original skin textures. "
            "BODIES: Photorealistic body figures for all individuals, preserving their original age, height, and build (including children if present), standing together. All individuals must be wearing jerseys that look exactly like the reference jersey in the second image. It is deep sapphire blue with metallic gold trim and patterns. Bold gold 'IPL 2026' text is centered on the chests. No sponsor logos. Matching blue trousers. "
            "BACKGROUND: Standing together on the cricket field. The background shows blurred stadium stands filled with a roaring crowd waving blue flags and cheering. Bright stadium floodlights."
        ),
    },
    "group_rcb": {
        "name": "Group - Red and Black Kit",
        "description": "Realistic group of people in clean red and black cricket kits with 'IPL 2026', standing in a stadium.",
        "ref_image_url": "https://xmp-video-bucket.s3.ap-south-1.amazonaws.com/reference_jerseys/rcb_jersey.png",
        "prompt": (
            "A high-resolution, photorealistic shot of a group of people. "
            "HEADS: Directly transplant the authentic heads of all individuals from the source image, preserving expressions and angles. "
            "BODIES: Photorealistic body figures for all individuals, preserving their original age, height, and build (including children if present), standing together. All individuals must be wearing jerseys that look exactly like the reference jersey in the second image. It is split horizontally: the top half is solid black/navy, and the bottom half is vibrant red. The sleeves are solid black/navy. Bold gold 'IPL 2026' text is centered on the chests. No sponsor logos. Red trousers. "
            "BACKGROUND: Standing together on the cricket field. Behind the players, the stadium stands are overflowing with fans in red, cheering wildly and waving flags. Dynamic stadium atmosphere."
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


# def overlay_and_upload(generated_url: str) -> str:
#     """Download generated image, overlay Frame-01.png from S3, and upload result to S3."""
#     try:
#         # 1. Load generated image
#         resp = requests.get(generated_url)
#         resp.raise_for_status()
#         base_img = Image.open(io.BytesIO(resp.content)).convert("RGBA")
# 
#         # 2. Load overlay image from S3
#         overlay_resp = requests.get(OVERLAY_IMAGE_URL)
#         overlay_resp.raise_for_status()
#         overlay_img = Image.open(io.BytesIO(overlay_resp.content)).convert("RGBA")
# 
#         # 3. Force base image to match overlay size and 2:3 aspect ratio
#         from PIL import ImageOps
#         base_img = ImageOps.fit(base_img, overlay_img.size, Image.Resampling.LANCZOS)
# 
#         # 4. Composite
#         combined = Image.alpha_composite(base_img, overlay_img)
#         combined = combined.convert("RGB") # Final output usually doesn't need alpha if it's a photo
# 
#         # 5. Save to bytes
#         out_buf = io.BytesIO()
#         combined.save(out_buf, format="JPEG", quality=95)
#         out_bytes = out_buf.getvalue()
# 
#         # 6. Upload to S3
#         s3_key = f"holi_outputs/{uuid.uuid4().hex}_overlayed.jpg"
#         s3_client.put_object(
#             Bucket=S3_BUCKET,
#             Key=s3_key,
#             Body=out_bytes,
#             ACL="public-read",
#             ContentType="image/jpeg",
#         )
#         
#         region = boto3.session.Session().region_name
#         return f"https://{S3_BUCKET}.s3.{region}.amazonaws.com/{s3_key}"
#     except Exception as e:
#         print(f"❌ Overlay failed: {e}")
#         return generated_url  # Fallback to original if overlay fails


# ---------- Endpoints ----------

@app.get("/templates")
def list_templates():
    """List all available Holi style templates."""
    return [
        {"template_id": tid, "name": t["name"], "description": t["description"]}
        for tid, t in TEMPLATES.items()
    ]


@app.post("/generate-ipl", response_model=HoliResponse)
async def generate_ipl(body: HoliRequest):
    """
    Accepts either:
      - image_url  → used directly (no S3 upload needed)
      - image_b64  → decoded and uploaded to S3 first
    template_id selects the style: "powder" (default) or "colored_water"
    Then calls FAL nano-banana-pro/edit and returns the generated image URL.
    """
    # 0. Handle generic IDs
    requested_id = body.template_id
    if requested_id == "male":
        male_options = [tid for tid in TEMPLATES.keys() if tid.startswith("male_")]
        body.template_id = random.choice(male_options)
    elif requested_id == "female":
        female_options = [tid for tid in TEMPLATES.keys() if tid.startswith("female_")]
        body.template_id = random.choice(female_options)
    elif requested_id == "group":
        group_options = [tid for tid in TEMPLATES.keys() if tid.startswith("group_")]
        body.template_id = random.choice(group_options)
    elif requested_id == "kid":
        kid_options = [tid for tid in TEMPLATES.keys() if tid.startswith("kid_")]
        if not kid_options: # Fallback if no specific kid templates yet
            body.template_id = "group_caricature" 
        else:
            body.template_id = random.choice(kid_options)
    elif requested_id == "ground":
        body.template_id = "stadium_cheer"

    # 1. Resolve template
    template = TEMPLATES.get(body.template_id)
    if not template:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown template_id '{body.template_id}'. Valid options: {list(TEMPLATES.keys())} or 'male', 'female', 'group'"
        )
    prompt = template["prompt"]
    print(f"⏳ Processing file: {body.filename} | requested: {requested_id} | using: {body.template_id}")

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

    def on_queue_update(update):
        if isinstance(update, fal_client.InProgress):
            for log in update.logs:
                print(log["message"])

    try:
        # Check if template has a reference image
        image_urls = [image_url]
        if template and "ref_image_url" in template:
            image_urls.append(template["ref_image_url"])
            print(f"🖼️ Using reference jersey: {template['ref_image_url']}")

        result = fal_client.subscribe(
                # "fal-ai/nano-banana-pro/edit",
                    # "fal-ai/nano-banana-2/edit",
            "fal-ai/gpt-image-1.5/edit",
            arguments={
                "prompt": prompt,
                "image_urls": image_urls, 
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
    
    # 5. Overlay Frame-01.png
    # print("🎨 Applying overlay...")
    # final_url = overlay_and_upload(generated_url)
    # print(f"✨ Final Overlayed URL: {final_url}")

    return HoliResponse(url=generated_url, template_id=body.template_id)


@app.get("/health")
def health():
    return {"status": "ok"}
