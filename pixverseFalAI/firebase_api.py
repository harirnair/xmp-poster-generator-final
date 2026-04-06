import os
import time
import requests
import threading
import shutil
import psutil
import boto3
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
load_dotenv(override=True)
# =========================
# 🔧 CONFIG
# =========================
PROMPT_TEXT = "Same person as rockstar playing guitar on concert stage, preserve face identity, stadium lights, cheering crowd, smoke effects, cinematic"

# Firebase (only Firestore now)
cred = credentials.Certificate(os.environ.get("json_file_name").strip())
initialize_app(
    cred
)

db = firestore.client()
doc_ref = db.collection(os.environ.get("server_key").strip())

# fal.ai setup - set FAL_KEY environment variable
# The fal_client automatically uses FAL_KEY from environment

# AWS S3 setup
s3_client = boto3.client("s3")
S3_BUCKET = os.environ.get("S3_BUCKET_NAME")

def extract_first_frame(video_path, output_image="first_frame.jpg"):
    """
    Extract the first frame from a video for use with PixVerse image-to-video.
    """
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-vf", "select=eq(n\\,0)",
        "-vframes", "1",
        "-q:v", "2",
        output_image
    ]
    subprocess.run(cmd, check=True)
    print(f"[INFO] Extracted first frame -> {output_image}")
    return output_image


def correct_video(input_file, output_file="corrected.mp4"):
    """
    Normalize video for WhatsApp and Runway API
    """
    cmd = [
        "ffmpeg", "-y",  # overwrite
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
    print(f"[INFO] Corrected video saved -> {output_file}")
    return output_file


def make_whatsapp_ready(input_file, output_file):
    """
    Process a video with FFmpeg so it's safe for WhatsApp upload.
    """
    cmd = [
        "ffmpeg", "-y",          # overwrite without asking
        "-i", input_file,        # input file
        "-vf", "scale=720:1280,setsar=1:1,fps=30",  # force portrait, aspect, fps
        "-c:v", "libx264",       # H.264 encoder
        "-preset", "veryfast",   # fast encode
        "-profile:v", "main",    # WhatsApp safe
        "-level", "3.1",         # WhatsApp safe
        "-pix_fmt", "yuv420p",   # compatible pixel format
        "-b:v", "1500k",         # reasonable video bitrate
        "-c:a", "aac",           # audio codec
        "-b:a", "96k",           # audio bitrate
        "-ar", "44100",          # audio sample rate
        "-movflags", "+faststart", # streaming optimization
        output_file
    ]
    subprocess.run(cmd, check=True)
    print(f"[INFO] Video processed for WhatsApp: {output_file}")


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
            print(f"Failed to delete {file_path}. Reason: {e}")

def download_runway_output(video_url, local_path):
    with requests.get(video_url, stream=True) as r:
        r.raise_for_status()
        with open(local_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)

def upload_to_s3(local_file, s3_key):
    """Upload file to S3 and return public URL"""
    try:
        # Determine content type based on file extension
        if local_file.lower().endswith(('.jpg', '.jpeg')):
            content_type = "image/jpeg"
        elif local_file.lower().endswith('.png'):
            content_type = "image/png"
        else:
            content_type = "video/mp4"
        
        s3_client.upload_file(local_file, S3_BUCKET, s3_key, ExtraArgs={"ACL": "public-read","ContentType": content_type})
        region = boto3.session.Session().region_name
        return f"https://{S3_BUCKET}.s3.{region}.amazonaws.com/{s3_key}"
    except Exception as e:
        print("❌ S3 upload failed:", e)
        return None

def attach_and_send_email(recipient, subject, body, attachment_path, attachment_name=None):
    try:
        smtp_server = os.environ.get("SMTP_SERVER", "smtp.gmail.com")
        smtp_port = int(os.environ.get("SMTP_PORT", 587))
        smtp_user = os.environ.get("SMTP_USER")
        smtp_pass = os.environ.get("SMTP_PASS")

        if not smtp_user or not smtp_pass:
            print("⚠️ SMTP credentials not set, skipping email send.")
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

        with smtplib.SMTP(smtp_server, smtp_port) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.sendmail(smtp_user, recipient, msg.as_string())

        print(f"📧 Email with attachment sent to {recipient}")
        return True

    except Exception as e:
        print("❌ Failed to send email:", e)
        return False

def kill(proc_pid):
    try:
        process = psutil.Process(proc_pid)
        for proc in process.children(recursive=True):
            proc.kill()
        process.kill()
    except Exception as e:
        print("kill() error:", e)

def sendVideoOnWhatsApp(phoneNumber,url):
        print("sending msg")
        username = "user"+str(uuid.uuid4())
        username = username.split('-')[0]
        print(phoneNumber)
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

        x = requests.post("https://backend.aisensy.com/campaign/t1/api/v2", json = data)
        print(x.text) 
# =========================
# 🔧 SNAPSHOT LISTENER
# =========================

def reverse_and_stitch(input_video, output_video="stitched.mp4"):
    """
    Reverse a video and then stitch forward + reversed into one video.
    Produces stitched.mp4 by default.
    """
    reversed_video = "reversed_temp.mp4"
    concat_list = "concat_list.txt"

    try:
        # Step 1: Reverse video (both video & audio)
        subprocess.run([
            "ffmpeg", "-y",
            "-i", input_video,
            "-vf", "reverse",
            "-af", "areverse",
            reversed_video
        ], check=True)

        # Step 2: Create concat list
        with open(concat_list, "w") as f:
            f.write(f"file '{os.path.abspath(input_video)}'\n")
            f.write(f"file '{os.path.abspath(reversed_video)}'\n")

        # Step 3: Concatenate forward + reversed
        subprocess.run([
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", concat_list,
            "-c", "copy",
            output_video
        ], check=True)

        print(f"✅ Stitched video saved as {output_video}")

    except subprocess.CalledProcessError as e:
        print("❌ FFmpeg failed:", e)

    finally:
        # Cleanup temp files
        if os.path.exists(reversed_video):
            os.remove(reversed_video)
        if os.path.exists(concat_list):
            os.remove(concat_list)
def post_process(input_video, first_img, second_img, third_img, audio_file, output_video):
    """
    Overlay three PNGs (left, right, top-center) and replace/add audio track.
    Produces iPhone-compatible MP4 (H.264 + AAC + yuv420p).
    """
    try:
        cmd = [
            "ffmpeg", "-y",
            "-i", input_video,        # base video
            "-i", first_img,          # overlay left
            "-i", second_img,         # overlay right
            "-i", third_img,          # overlay top-center
            "-i", audio_file,         # audio track
            "-filter_complex",
            "[1:v]scale=200:-1[left];"                 # scale left image
            "[2:v]scale=200:-1[right];"                # scale right image
            "[3:v]scale=200:-1[top];"                  # scale top image
            "[0:v][left]overlay=20:20[tmp1];"          # overlay left
            "[tmp1][right]overlay=W-w-20:20[tmp2];"    # overlay right
            "[tmp2][top]overlay=(W-w)/2:20[v]",        # overlay top-center
            "-map", "[v]",
            "-map", "4:a",                             # audio track
            "-c:v", "libx264",
            "-profile:v", "high",
            "-pix_fmt", "yuv420p",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            "-shortest",
            output_video
        ]
        print("🔧 Running FFmpeg:\n", " ".join(cmd))
        subprocess.run(cmd, check=True)
        print(f"✅ iPhone-compatible video saved at {output_video}")
    except subprocess.CalledProcessError as e:
        print("❌ FFmpeg failed:", e)


def download_from_s3(url, local_file="input.mp4"):
    """Download file from S3 or any public URL"""
    r = requests.get(url, stream=True)
    if r.status_code == 200:
        with open(local_file, "wb") as f:
            for chunk in r.iter_content(1024*1024):
                f.write(chunk)
        print(f"[INFO] Downloaded file -> {local_file}")
        return local_file
    else:
        raise Exception(f"Failed to download, status {r.status_code}")


def extract_s3_key_from_url(url):
    """Extract S3 key from full S3 URL"""
    # URL format: https://bucket.s3.region.amazonaws.com/key/path/file.jpg
    from urllib.parse import urlparse
    parsed = urlparse(url)
    return parsed.path.lstrip('/')


def download_from_s3_boto(s3_url, local_file="input_image.jpg"):
    """Download file from S3 using boto3 (with AWS credentials)"""
    try:
        s3_key = extract_s3_key_from_url(s3_url)
        print(f"[INFO] Downloading S3 key: {s3_key}")
        s3_client.download_file(S3_BUCKET, s3_key, local_file)
        print(f"[INFO] Downloaded from S3 -> {local_file}")
        return local_file
    except Exception as e:
        print(f"❌ S3 boto download failed: {e}")
        # Fallback to public URL download
        print("[INFO] Trying public URL download...")
        return download_from_s3(s3_url, local_file)

running = False
starting = True
docs = []
callback_done = threading.Event()
processedFiles = []

def sortDocs(doc):
    return doc._data["timestamp"]

def on_snapshot(doc_snapshot, changes, read_time):
    global docs, running

    for change in changes:
        if change.type.name == "ADDED":
            print(f"📥 New doc detected: {change.document.id}")
            docs.append(change.document)

    if not running and len(docs) > 0:
        running = True
        docs.sort(key=sortDocs)
        main_task()

doc_ref.on_snapshot(on_snapshot)

# =========================
# 🔧 MAIN TASK
# =========================
def main_task():
    global running

    if len(docs) > 0:
        doc = docs.pop(0)
        filename = ""

        print("Processing Firestore doc:", doc.id)

        if doc.id not in processedFiles:
            try:
                original_filename = doc._data["filename"]
                # Convert .jpg/.png filename to .mp4 for output video
                filename = original_filename.rsplit('.', 1)[0] + ".mp4"
            except Exception:
                print("No fileName found in doc, deleting...")
                doc.reference.delete()
                return
            input_url = doc._data.get("photoUrl")  # S3 image URL
            name = doc._data.get("userName") or ""
            whatsapp = doc._data.get("phone") or ""
            email_addr = doc._data.get("email") or ""
            
            if not input_url:
                print("No photoUrl found in doc, deleting...")
                doc.reference.delete()
                return

            try:
                # Download image locally using boto3 (handles private S3 buckets)
                local_image = "input_image.jpg"
                print(f"📥 Downloading image from: {input_url}")
                download_from_s3_boto(input_url, local_image)
                
                # Re-upload to S3 with public-read ACL so fal.ai can access it
                public_s3_key = f"public_images/{original_filename}"
                public_image_url = upload_to_s3(local_image, public_s3_key)
                if not public_image_url:
                    raise Exception("Failed to upload image to public S3 location")
                print(f"📤 Re-uploaded image with public access: {public_image_url}")
                
                # fal.ai PixVerse v5.5 image-to-video processing
                input_params = {
                    "prompt": PROMPT_TEXT,
                    "image_url": public_image_url,
                    "resolution": "720p",
                    "duration": "5",
                    "negative_prompt": "different face, changed identity, blurry, distorted, morphing face",
                    "aspect_ratio": "9:16",  # Portrait mode
                }
                
                print("🚀 Starting fal.ai PixVerse v5.5 processing...")
                result = fal_client.subscribe(
                    "fal-ai/pixverse/v5.5/image-to-video",
                    arguments=input_params,
                    with_logs=True
                )

                print("🔎 fal.ai PixVerse result:", result)

                # Ensure we got a video output
                if not result or "video" not in result:
                    raise Exception(f"No output video found in PixVerse response: {result}")

                # PixVerse returns video URL in result["video"]["url"]
                pixverse_output_url = result["video"]["url"]
                print("✅ PixVerse generated video URL:", pixverse_output_url)

                # Download output video locally
                os.makedirs("downloads", exist_ok=True)
                local_outfile = f"downloads/{filename}"
                download_runway_output(pixverse_output_url, local_outfile)
                print(f"📥 Video downloaded locally to {local_outfile}")

                # Reverse and stitch (forward + reversed video)
                reverse_and_stitch(local_outfile, "stitched.mp4")
                
                # Make WhatsApp compatible
                final_video = "./downloads/final_out.mp4"
                make_whatsapp_ready("stitched.mp4", final_video)
                
                # Upload to S3
                s3_key = "output_videos/" + filename
                output_url = upload_to_s3(final_video, s3_key)
                print(output_url)
                if not output_url:
                    raise Exception("Failed to upload to S3")

                print("📤 Uploaded processed video to:", output_url)

                # Add entry to Firestore output collection
                ts = time.time()
                file_info = {
                    "filename": filename,
                    "timestamp": ts,
                    "url": output_url,
                    "name": name,
                    "whatsapp": whatsapp,
                    "email": email_addr,
                }

                processedFiles.append(doc.id)
                db.collection(os.environ.get("output_server")).add(file_info)

                # Send email with attachment
                if len(email_addr)>0:
                    email_body = f"Hi {name or 'there'},\n\nThank you! Your Rockstar Concert video is ready.\n\nEnjoy!"
                    attach_and_send_email(
                        recipient=email_addr,
                        subject="Your AI Rockstar Video",
                        body=email_body,
                        attachment_path=final_video,
                        attachment_name=filename,  # Now ends with .mp4
                    )
                    
                elif len(whatsapp)>0:
                    sendVideoOnWhatsApp(whatsapp,output_url)

                # Delete original doc
                doc.reference.delete()

                # Cleanup
                clear_folder("downloads")
                print("✅ Processing completed for", filename)

            except Exception as e:
                print("❌ Error during processing:", e)
                try:
                    doc.reference.delete()
                except Exception:
                    pass
                running = False
                return

            main_task()

    else:
        print("📭 No documents left, waiting...")
        running = False


if __name__ == "__main__":
    print("🚀 Listener started, waiting for Firestore updates...")
    try:
        while True:
            time.sleep(60)  # keep alive
    except KeyboardInterrupt:
        print("👋 Shutting down gracefully...")
