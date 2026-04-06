import os
import time
import requests
import threading
import shutil
import psutil
import boto3
import gc
from collections import deque
from dotenv import load_dotenv
from firebase_admin import credentials, initialize_app, firestore
import fal_client

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from email.mime.base import MIMEBase
from email import encoders
import uuid
import subprocess
import logging

load_dotenv(override=True)

# =========================
# 🔧 LOGGING SETUP (for EC2 monitoring)
# =========================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('firebase_processor.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# =========================
# 🔧 CONFIG
# =========================

# Theme-based prompts for video generation
# Note: For supermodel and superhero, outfit can change. For others, preserve both face AND outfit.
THEME_PROMPTS = {
    "ford-mustang": {
        "driving_prompt": "Same person in their original outfit, confident expression, getting into the driver's seat of vibrant red Ford Mustang supercar and driving it, front angle view showcasing iconic grill and aggressive headlights, person visible through windshield, car is the main highlight and focal point, dramatic front profile with prominent grill design and sleek headlights, person opening door and getting in then starting to drive, aerodynamic front end, aggressive styling, face identity preserved exactly, Ford Mustang aesthetic showcased prominently, modern scenic road or urban background, smooth driving motion, dynamic lighting emphasizing car's front features, cinematic automotive driving style",
        "parked_prompt": "Same person in their original outfit, confident expression, posing for a professional photoshoot next to a parked vibrant red Ford Mustang supercar, leaning confidently against the car or striking a model-like pose beside it for the camera, front angle view showcasing iconic grill and aggressive headlights, person and car as the main highlights, dramatic front profile with prominent grill design and sleek headlights, aerodynamic front end, aggressive styling, face identity preserved exactly, Ford Mustang aesthetic showcased prominently, modern scenic road or urban background, dynamic lighting emphasizing car's front features, cinematic automotive portrait style",
        "negative_prompt": "different face, changed identity, blurry, distorted, morphing face, face changing, clothing change, helmet, racing suit, costume change, damaged car, crashed car, low quality, erratic movement, jerky motion, unrealistic physics",
        "name": "Ford Mustang",
        "email_subject": "Your AI Ford Mustang Video",
        "email_body": "Your Ford Mustang video is ready!"
    },
    "chevrolet-corvette": {
        "driving_prompt": "Same person in their original outfit, confident expression, getting into the driver's seat of racing green Chevrolet Corvette supercar and driving it, front angle view showcasing iconic grill and aggressive headlights, person visible through windshield, car is the main highlight and focal point, dramatic front profile with prominent grill design and sleek headlights, person opening door and getting in then starting to drive, aerodynamic front end, aggressive styling, face identity preserved exactly, Chevrolet Corvette aesthetic showcased prominently, modern scenic road or urban background, smooth driving motion, dynamic lighting emphasizing car's front features, cinematic automotive driving style",
        "parked_prompt": "Same person in their original outfit, confident expression, posing for a professional photoshoot next to a parked racing green Chevrolet Corvette supercar, leaning confidently against the car or striking a model-like pose beside it for the camera, front angle view showcasing iconic grill and aggressive headlights, person and car as the main highlights, dramatic front profile with prominent grill design and sleek headlights, aerodynamic front end, aggressive styling, face identity preserved exactly, Chevrolet Corvette aesthetic showcased prominently, modern scenic road or urban background, dynamic lighting emphasizing car's front features, cinematic automotive portrait style",
        "negative_prompt": "different face, changed identity, blurry, distorted, morphing face, face changing, clothing change, helmet, racing suit, costume change, damaged car, crashed car, low quality, erratic movement, jerky motion, unrealistic physics",
        "name": "Chevrolet Corvette",
        "email_subject": "Your AI Chevrolet Corvette Video",
        "email_body": "Your Chevrolet Corvette video is ready!"
    },
    "shelby-cobra": {
        "driving_prompt": "Same person in their original outfit, confident expression, getting into the driver's seat of electric blue Shelby Cobra supercar and driving it, front angle view showcasing iconic grill and aggressive headlights, person visible through windshield, car is the main highlight and focal point, dramatic front profile with prominent grill design and sleek headlights, person opening door and getting in then starting to drive, aerodynamic front end, aggressive styling, face identity preserved exactly, Shelby Cobra aesthetic showcased prominently, modern scenic road or urban background, smooth driving motion, dynamic lighting emphasizing car's front features, cinematic automotive driving style",
        "parked_prompt": "Same person in their original outfit, confident expression, posing for a professional photoshoot next to a parked electric blue Shelby Cobra supercar, leaning confidently against the car or striking a model-like pose beside it for the camera, front angle view showcasing iconic grill and aggressive headlights, person and car as the main highlights, dramatic front profile with prominent grill design and sleek headlights, aerodynamic front end, aggressive styling, face identity preserved exactly, Shelby Cobra aesthetic showcased prominently, modern scenic road or urban background, dynamic lighting emphasizing car's front features, cinematic automotive portrait style",
        "negative_prompt": "different face, changed identity, blurry, distorted, morphing face, face changing, clothing change, helmet, racing suit, costume change, damaged car, crashed car, low quality, erratic movement, jerky motion, unrealistic physics",
        "name": "Shelby Cobra",
        "email_subject": "Your AI Shelby Cobra Video",
        "email_body": "Your Shelby Cobra video is ready!"
    }
}

# Default theme if none specified
DEFAULT_THEME = "ford-mustang"


def get_theme_config(theme_id, gender="person", car_color="vibrant", pose="ride"):
    """Get the prompt configuration for a given theme ID with gender-specific prompts"""
    theme_id = (theme_id or "").lower().strip()
    car_color = (car_color or "vibrant").strip()
    pose = (pose or "ride").lower().strip()
    
    # Normalize gender input and set all gender-related terms
    gender = (gender or "person").lower().strip()
    if gender == "male":
        gender_terms = {
            "{gender}": "man",
            "{adjective}": "masculine",
            "{possessive}": "his",
            "{possessive_cap}": "His",
            "{object}": "him",
        }
    elif gender == "female":
        gender_terms = {
            "{gender}": "woman",
            "{adjective}": "feminine",
            "{possessive}": "her",
            "{possessive_cap}": "Her",
            "{object}": "her",
        }
    else:
        gender_terms = {
            "{gender}": "person",
            "{adjective}": "",
            "{possessive}": "their",
            "{possessive_cap}": "Their",
            "{object}": "them",
        }
    
    def apply_gender_terms(text):
        """Replace all gender placeholders in text"""
        for placeholder, value in gender_terms.items():
            text = text.replace(placeholder, value)
        return text
    
    if theme_id in THEME_PROMPTS:
        config = THEME_PROMPTS[theme_id].copy()
        
        # Special handling for car themes which have separate templates for pose
        if theme_id in ["ford-mustang", "chevrolet-corvette", "shelby-cobra"]:
            template = config.get("driving_prompt") if pose == "ride" else config.get("parked_prompt")
            # Default to driving if prompt not found for some reason
            if not template:
                template = config.get("driving_prompt")
            
            config["prompt"] = template
        
        config["prompt"] = apply_gender_terms(config["prompt"])
        config["negative_prompt"] = apply_gender_terms(config["negative_prompt"])
        return config
    
    logger.warning(f"Unknown theme '{theme_id}', falling back to default: {DEFAULT_THEME}")
    config = THEME_PROMPTS[DEFAULT_THEME].copy()
    config["prompt"] = apply_gender_terms(config["prompt"])
    config["negative_prompt"] = apply_gender_terms(config["negative_prompt"])
    return config

# Firebase (only Firestore now)
cred = credentials.Certificate(os.environ.get("json_file_name").strip())
initialize_app(cred)

db = firestore.client()
doc_ref = db.collection(os.environ.get("server_key").strip())

# AWS S3 setup
s3_client = boto3.client("s3")
S3_BUCKET = os.environ.get("S3_BUCKET_NAME")

# Temp directory for all intermediate files
TEMP_DIR = "temp_processing"
DOWNLOADS_DIR = "downloads"

# Background music files
BACKGROUND_AUDIO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audio.mp3")
SPORTS_CAR_AUDIO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sportsmusic.mp3")
LOGO_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "RGB_BreitlingBorder.png")


def ensure_dirs():
    """Ensure working directories exist"""
    os.makedirs(TEMP_DIR, exist_ok=True)
    os.makedirs(DOWNLOADS_DIR, exist_ok=True)


def cleanup_all_temp_files():
    """Clean up all temporary files after processing"""
    temp_files = [
        os.path.join(TEMP_DIR, "input_image.jpg"),
        os.path.join(TEMP_DIR, "stitched.mp4"),
        os.path.join(TEMP_DIR, "reversed_temp.mp4"),
        os.path.join(TEMP_DIR, "concat_list.txt"),
        os.path.join(TEMP_DIR, "corrected.mp4"),
        os.path.join(TEMP_DIR, "first_frame.jpg"),
    ]
    for f in temp_files:
        try:
            if os.path.exists(f):
                os.remove(f)
        except Exception as e:
            logger.warning(f"Failed to delete temp file {f}: {e}")
    
    # Also clear downloads folder
    clear_folder(DOWNLOADS_DIR)
    
    # Force garbage collection
    gc.collect()


def extract_first_frame(video_path, output_image=None):
    """Extract the first frame from a video for use with PixVerse image-to-video."""
    if output_image is None:
        output_image = os.path.join(TEMP_DIR, "first_frame.jpg")
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vf", "select=eq(n\\,0)",
        "-vframes", "1",
        "-q:v", "2",
        output_image
    ]
    subprocess.run(cmd, check=True)
    logger.info(f"Extracted first frame -> {output_image}")
    return output_image


def correct_video(input_file, output_file=None):
    """Normalize video for WhatsApp and Runway API"""
    if output_file is None:
        output_file = os.path.join(TEMP_DIR, "corrected.mp4")
    cmd = [
        "ffmpeg", "-y",
        "-i", input_file,
        "-vf", "scale=720:1280,setsar=1:1,fps=30",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-profile:v", "main",
        "-level", "3.1",
        "-pix_fmt", "yuv420p",
        "-b:v", "1500k",
        "-c:a", "aac",
        "-b:a", "96k",
        "-ac", "2",
        "-ar", "44100",
        "-movflags", "+faststart",
        output_file
    ]
    subprocess.run(cmd, check=True)
    logger.info(f"Corrected video saved -> {output_file}")
    return output_file


def make_whatsapp_ready(input_file, output_file, audio_file=None, logo_path=None):
    """Process a video with FFmpeg, add logo overlay with border, and background music."""
    if audio_file is None:
        audio_file = BACKGROUND_AUDIO
    
    # Check files
    audio_exists = os.path.exists(audio_file)
    logo_exists = logo_path and os.path.exists(logo_path)
    
    # Logo settings
    logo_scale = 0.25
    margin = 20
    logo_padding = 15
    border_thickness = 4
    navy_black_color = "0x0a1929"
    
    # Base filters
    filters = "scale=720:1280,setsar=1:1,fps=30"
    
    cmd = ["ffmpeg", "-y", "-i", input_file]
    input_count = 1
    
    logo_input_idx = -1
    if logo_exists:
        cmd.extend(["-i", logo_path])
        logo_input_idx = input_count
        input_count += 1
        
    audio_input_idx = -1
    if audio_exists:
        cmd.extend(["-stream_loop", "-1", "-i", audio_file])
        audio_input_idx = input_count
        input_count += 1
    
    if logo_exists:
        # Complex filter for logo overlay with navy box
        filter_complex = (
            f"[0:v]{filters}[v_scaled];"
            f"[{logo_input_idx}:v]scale=iw*{logo_scale}:-1[logo_scaled];"
            f"[logo_scaled]pad=iw+{logo_padding*2}:ih+{logo_padding*2}:{logo_padding}:{logo_padding}:color=0x00000000[logo_padded];"
            f"[logo_padded]drawbox=x=0:y=0:w=iw:h=ih:color={navy_black_color}:t={border_thickness}[logo_boxed];"
            f"[v_scaled][logo_boxed]overlay=(W-w)/2:H-h-{margin}[v_final]"
        )
        cmd.extend(["-filter_complex", filter_complex, "-map", "[v_final]"])
    else:
        cmd.extend(["-vf", filters])
        
    if audio_exists:
        cmd.extend(["-map", f"{audio_input_idx}:a", "-shortest"])
    
    cmd.extend([
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-profile:v", "main",
        "-level", "3.1",
        "-pix_fmt", "yuv420p",
        "-b:v", "1500k",
        "-c:a", "aac",
        "-b:a", "128k",
        "-ar", "44100",
        "-movflags", "+faststart",
        output_file
    ])
    
    logger.info(f"Running FFmpeg command: {' '.join(cmd)}")
    subprocess.run(cmd, check=True)
    logger.info(f"Video processed for WhatsApp (Logo: {logo_exists}, Audio: {audio_exists}): {output_file}")


# =========================
# 🔧 HELPERS
# =========================
def clear_folder(folder_path):
    if not os.path.exists(folder_path):
        return
    for filename in os.listdir(folder_path):
        file_path = os.path.join(folder_path, filename)
        try:
            if os.path.isfile(file_path) or os.path.islink(file_path):
                os.unlink(file_path)
            elif os.path.isdir(file_path):
                shutil.rmtree(file_path)
        except Exception as e:
            logger.warning(f"Failed to delete {file_path}. Reason: {e}")


def download_runway_output(video_url, local_path):
    with requests.get(video_url, stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(local_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)


def upload_to_s3(local_file, s3_key):
    """Upload file to S3 and return public URL"""
    try:
        if local_file.lower().endswith(('.jpg', '.jpeg')):
            content_type = "image/jpeg"
        elif local_file.lower().endswith('.png'):
            content_type = "image/png"
        else:
            content_type = "video/mp4"
        
        s3_client.upload_file(
            local_file, S3_BUCKET, s3_key,
            ExtraArgs={"ACL": "public-read", "ContentType": content_type}
        )
        region = boto3.session.Session().region_name
        return f"https://{S3_BUCKET}.s3.{region}.amazonaws.com/{s3_key}"
    except Exception as e:
        logger.error(f"S3 upload failed: {e}")
        return None


def attach_and_send_email(recipient, subject, body, attachment_path, attachment_name=None):
    try:
        smtp_server = os.environ.get("SMTP_SERVER", "smtp.gmail.com")
        smtp_port = int(os.environ.get("SMTP_PORT", 587))
        smtp_user = os.environ.get("SMTP_USER")
        smtp_pass = os.environ.get("SMTP_PASS")

        if not smtp_user or not smtp_pass:
            logger.warning("SMTP credentials not set, skipping email send.")
            return False

        msg = MIMEMultipart()
        msg["From"] = smtp_user
        msg["To"] = recipient
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))

        with open(attachment_path, "rb") as f:
            part = MIMEBase("application", "octet-stream")
            part.set_payload(f.read())
        encoders.encode_base64(part)
        part.add_header(
            "Content-Disposition",
            f'attachment; filename="{attachment_name or os.path.basename(attachment_path)}"',
        )
        msg.attach(part)

        with smtplib.SMTP(smtp_server, smtp_port, timeout=60) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, recipient, msg.as_string())

        logger.info(f"Email with attachment sent to {recipient}")
        return True

    except Exception as e:
        logger.error(f"Failed to send email: {e}")
        return False


def kill(proc_pid):
    try:
        process = psutil.Process(proc_pid)
        for proc in process.children(recursive=True):
            proc.kill()
        process.kill()
    except Exception as e:
        logger.warning(f"kill() error: {e}")


def sendVideoOnWhatsApp(phoneNumber, url):
    logger.info("Sending WhatsApp message")
    username = "user" + str(uuid.uuid4()).split('-')[0]
    phoneNumber = "91" + phoneNumber
    data = {
        "apiKey": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpZCI6IjY2MzRhNWJhMWYxYjE4MGI3MTliZTFiNyIsIm5hbWUiOiJCaWdXaWcgUGhvdG9ib290aCIsImFwcE5hbWUiOiJBaVNlbnN5IiwiY2xpZW50SWQiOiI2NjI4OWY4ZTcwNTkyODBjMTYwMzI0YmQiLCJhY3RpdmVQbGFuIjoiTk9ORSIsImlhdCI6MTcxNDcyNjMzMH0.X69CqFC-4vk8_RzSDfZcfQ96lntdPLovjzhB3fM-QZg",
        "campaignName": "Blaize",
        "destination": phoneNumber,
        "userName": username,
        "templateParams": [],
        "media": {
            "url": url,
            "filename": "video.mp4"
        }
    }

    try:
        x = requests.post("https://backend.aisensy.com/campaign/t1/api/v2", json=data, timeout=30)
        logger.info(f"WhatsApp API response: {x.text}")
    except Exception as e:
        logger.error(f"WhatsApp send failed: {e}")


def reverse_and_stitch(input_video, output_video=None):
    """Reverse a video and then stitch forward + reversed into one video."""
    if output_video is None:
        output_video = os.path.join(TEMP_DIR, "stitched.mp4")
    
    reversed_video = os.path.join(TEMP_DIR, "reversed_temp.mp4")
    concat_list = os.path.join(TEMP_DIR, "concat_list.txt")

    try:
        subprocess.run([
            "ffmpeg", "-y",
            "-i", input_video,
            "-vf", "reverse",
            "-af", "areverse",
            reversed_video
        ], check=True)

        with open(concat_list, "w") as f:
            f.write(f"file '{os.path.abspath(input_video)}'\n")
            f.write(f"file '{os.path.abspath(reversed_video)}'\n")

        subprocess.run([
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", concat_list,
            "-c", "copy",
            output_video
        ], check=True)

        logger.info(f"Stitched video saved as {output_video}")
        return output_video

    except subprocess.CalledProcessError as e:
        logger.error(f"FFmpeg failed: {e}")
        raise

    finally:
        for temp_file in [reversed_video, concat_list]:
            if os.path.exists(temp_file):
                try:
                    os.remove(temp_file)
                except:
                    pass


def post_process(input_video, first_img, second_img, third_img, audio_file, output_video):
    """Overlay three PNGs (left, right, top-center) and replace/add audio track."""
    try:
        cmd = [
            "ffmpeg", "-y",
            "-i", input_video,
            "-i", first_img,
            "-i", second_img,
            "-i", third_img,
            "-i", audio_file,
            "-filter_complex",
            "[1:v]scale=200:-1[left];"
            "[2:v]scale=200:-1[right];"
            "[3:v]scale=200:-1[top];"
            "[0:v][left]overlay=20:20[tmp1];"
            "[tmp1][right]overlay=W-w-20:20[tmp2];"
            "[tmp2][top]overlay=(W-w)/2:20[v]",
            "-map", "[v]",
            "-map", "4:a",
            "-c:v", "libx264",
            "-profile:v", "high",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            "-shortest",
            output_video
        ]
        logger.info(f"Running FFmpeg: {' '.join(cmd)}")
        subprocess.run(cmd, check=True)
        logger.info(f"iPhone-compatible video saved at {output_video}")
    except subprocess.CalledProcessError as e:
        logger.error(f"FFmpeg failed: {e}")
        raise


def download_from_s3(url, local_file="input.mp4"):
    """Download file from S3 or any public URL"""
    r = requests.get(url, stream=True, timeout=300)
    if r.status_code == 200:
        with open(local_file, "wb") as f:
            for chunk in r.iter_content(1024 * 1024):
                f.write(chunk)
        logger.info(f"Downloaded file -> {local_file}")
        return local_file
    else:
        raise Exception(f"Failed to download, status {r.status_code}")


def extract_s3_key_from_url(url):
    """Extract S3 key from full S3 URL"""
    from urllib.parse import urlparse
    parsed = urlparse(url)
    return parsed.path.lstrip('/')


def download_from_s3_boto(s3_url, local_file):
    """Download file from S3 using boto3 (with AWS credentials)"""
    try:
        s3_key = extract_s3_key_from_url(s3_url)
        logger.info(f"Downloading S3 key: {s3_key}")
        s3_client.download_file(S3_BUCKET, s3_key, local_file)
        logger.info(f"Downloaded from S3 -> {local_file}")
        return local_file
    except Exception as e:
        logger.warning(f"S3 boto download failed: {e}, trying public URL...")
        return download_from_s3(s3_url, local_file)


# =========================
# 🔧 THREAD-SAFE STATE
# =========================
class ProcessorState:
    """Thread-safe state management for the processor"""
    def __init__(self):
        self._lock = threading.Lock()
        self._running = False
        self._docs = deque()  # Use deque for efficient FIFO operations
        self._processed_ids = set()  # Use set with max size for O(1) lookup
        self._max_processed_cache = 10000  # Keep only last N processed IDs
    
    @property
    def running(self):
        with self._lock:
            return self._running
    
    @running.setter
    def running(self, value):
        with self._lock:
            self._running = value
    
    def add_doc(self, doc):
        with self._lock:
            self._docs.append(doc)
    
    def pop_doc(self):
        with self._lock:
            if self._docs:
                return self._docs.popleft()
            return None
    
    def has_docs(self):
        with self._lock:
            return len(self._docs) > 0
    
    def docs_count(self):
        with self._lock:
            return len(self._docs)
    
    def mark_processed(self, doc_id):
        with self._lock:
            self._processed_ids.add(doc_id)
            # Trim the cache if it gets too large (prevent memory leak)
            if len(self._processed_ids) > self._max_processed_cache:
                # Remove oldest entries (convert to list, slice, convert back)
                self._processed_ids = set(list(self._processed_ids)[-self._max_processed_cache // 2:])
    
    def is_processed(self, doc_id):
        with self._lock:
            return doc_id in self._processed_ids
    
    def sort_docs(self):
        with self._lock:
            sorted_list = sorted(self._docs, key=lambda d: d._data.get("timestamp", 0))
            self._docs = deque(sorted_list)


state = ProcessorState()


def on_snapshot(doc_snapshot, changes, read_time):
    """Firestore snapshot listener callback"""
    for change in changes:
        if change.type.name == "ADDED":
            logger.info(f"New doc detected: {change.document.id}")
            state.add_doc(change.document)

    if not state.running and state.has_docs():
        state.running = True
        state.sort_docs()
        # Start processing in a separate thread to not block the listener
        threading.Thread(target=process_queue, daemon=True).start()


def process_single_doc(doc):
    """Process a single document - returns True on success, False on failure"""
    filename = ""
    
    logger.info(f"Processing Firestore doc: {doc.id}")
    
    if state.is_processed(doc.id):
        logger.info(f"Doc {doc.id} already processed, skipping")
        return True
    
    try:
        original_filename = doc._data.get("filename")
        if not original_filename:
            logger.warning("No filename found in doc, deleting...")
            doc.reference.delete()
            return True
        
        filename = original_filename.rsplit('.', 1)[0] + ".mp4"
        
    except Exception:
        logger.warning("Error reading filename, deleting doc...")
        doc.reference.delete()
        return True
    
    input_url = doc._data.get("photoUrl")
    name = doc._data.get("userName") or ""
    whatsapp = doc._data.get("phone") or ""
    email_addr = doc._data.get("email") or ""
    video_theme = doc._data.get("videoTheme") or DEFAULT_THEME
    gender = doc._data.get("gender") or "person"
    car_color = doc._data.get("carColor") or doc._data.get("color") or "vibrant"
    pose = doc._data.get("videoPose") or "ride"
    
    if not input_url:
        logger.warning("No photoUrl found in doc, deleting...")
        doc.reference.delete()
        return True
    
    # Get theme-specific configuration with gender, color and pose
    theme_config = get_theme_config(video_theme, gender, car_color, pose)
    logger.info(f"Using theme: {video_theme} -> {theme_config['name']} (gender: {gender})")
    
    try:
        # Ensure directories exist
        ensure_dirs()
        
        # Download image locally using boto3
        local_image = os.path.join(TEMP_DIR, "input_image.jpg")
        logger.info(f"Downloading image from: {input_url}")
        download_from_s3_boto(input_url, local_image)
        
        # Re-upload to S3 with public-read ACL
        public_s3_key = f"public_images/{original_filename}"
        public_image_url = upload_to_s3(local_image, public_s3_key)
        if not public_image_url:
            raise Exception("Failed to upload image to public S3 location")
        logger.info(f"Re-uploaded image with public access: {public_image_url}")
        
        # fal.ai PixVerse v5.5 image-to-video processing with theme-based prompt
        input_params = {
            "prompt": theme_config["prompt"],
            "image_url": public_image_url,
            "resolution": "720p",
            "duration": "5",
            "negative_prompt": theme_config["negative_prompt"],
            "aspect_ratio": "9:16",
        }
        
        logger.info("Starting fal.ai PixVerse v5.5 processing...")
        result = fal_client.subscribe(
            "fal-ai/pixverse/v5.5/image-to-video",
            arguments=input_params,
            with_logs=True
        )
        
        logger.info(f"fal.ai PixVerse result: {result}")
        
        if not result or "video" not in result:
            raise Exception(f"No output video found in PixVerse response: {result}")
        
        pixverse_output_url = result["video"]["url"]
        logger.info(f"PixVerse generated video URL: {pixverse_output_url}")
        
        # Download output video locally
        local_outfile = os.path.join(DOWNLOADS_DIR, filename)
        download_runway_output(pixverse_output_url, local_outfile)
        logger.info(f"Video downloaded locally to {local_outfile}")
        
        # Select audio based on theme
        audio_file = BACKGROUND_AUDIO
        if video_theme in ["ford-mustang", "chevrolet-corvette", "shelby-cobra"]:
            audio_file = SPORTS_CAR_AUDIO
            
        # Make WhatsApp compatible
        final_video = os.path.join(DOWNLOADS_DIR, "final_out.mp4")
        make_whatsapp_ready(local_outfile, final_video, audio_file=audio_file, logo_path=LOGO_PATH)
        
        # Upload to S3
        s3_key = "output_videos/" + filename
        output_url = upload_to_s3(final_video, s3_key)
        logger.info(f"Output URL: {output_url}")
        if not output_url:
            raise Exception("Failed to upload to S3")
        
        logger.info(f"Uploaded processed video to: {output_url}")
        
        # Add entry to Firestore output collection
        ts = time.time()
        file_info = {
            "filename": filename,
            "timestamp": ts,
            "url": output_url,
            "name": name,
            "whatsapp": whatsapp,
            "email": email_addr,
            "videoTheme": video_theme,
            "themeName": theme_config["name"],
        }
        
        state.mark_processed(doc.id)
        db.collection(os.environ.get("output_server")).add(file_info)
        
        # Send email or WhatsApp
        if email_addr:
            email_body = f"Hi {name or 'there'},\n\nThank you! {theme_config['email_body']}\n\nLove, from Universe!"
            attach_and_send_email(
                recipient=email_addr,
                subject=theme_config["email_subject"],
                body=email_body,
                attachment_path=final_video,
                attachment_name=filename,
            )
        elif whatsapp:
            sendVideoOnWhatsApp(whatsapp, output_url)
        
        # Delete original doc
        doc.reference.delete()
        
        logger.info(f"Processing completed for {filename}")
        return True
        
    except Exception as e:
        logger.error(f"Error during processing: {e}", exc_info=True)
        try:
            doc.reference.delete()
        except Exception:
            pass
        return False
    
    finally:
        # Always cleanup temp files after each document
        cleanup_all_temp_files()


def process_queue():
    """Process all documents in the queue using a loop (not recursion)"""
    logger.info("Starting queue processing...")
    processed_count = 0
    error_count = 0
    
    try:
        while state.has_docs():
            doc = state.pop_doc()
            if doc is None:
                break
            
            success = process_single_doc(doc)
            if success:
                processed_count += 1
            else:
                error_count += 1
            
            # Log progress periodically
            remaining = state.docs_count()
            if remaining > 0:
                logger.info(f"Queue status: {remaining} docs remaining, {processed_count} processed, {error_count} errors")
            
            # Small delay between processing to prevent overwhelming the system
            time.sleep(1)
    
    except Exception as e:
        logger.error(f"Queue processing error: {e}", exc_info=True)
    
    finally:
        state.running = False
        logger.info(f"Queue processing complete. Processed: {processed_count}, Errors: {error_count}")
        # Final cleanup
        cleanup_all_temp_files()


# Start listening
doc_ref.on_snapshot(on_snapshot)


if __name__ == "__main__":
    logger.info("Listener started, waiting for Firestore updates...")
    
    # Ensure working directories exist
    ensure_dirs()
    
    # Initial cleanup
    cleanup_all_temp_files()
    
    try:
        while True:
            # Health check logging every 5 minutes
            time.sleep(300)
            logger.info(f"Health check: Queue size={state.docs_count()}, Running={state.running}")
            
            # Periodic garbage collection
            gc.collect()
            
    except KeyboardInterrupt:
        logger.info("Shutting down gracefully...")
        cleanup_all_temp_files()
