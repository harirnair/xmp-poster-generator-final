import base64
import requests
import os

# ==========================================
# TEST SETTINGS
# ==========================================
# Path to the person taking the selfie (Input 1)
PERSON_IMAGE_PATH = r"C:\Users\harir\Downloads\WhatsApp Image 2026-04-02 at 3.53.09 PM (1).jpeg"

# Path to the celebrity/second person (Input 2)
# If this is provided, the AI uses this face.
CELEB_IMAGE_PATH = r"C:\Users\harir\Downloads\falguni2.jpeg" 

# Local API URL (running via uvicorn)
API_URL = "http://127.0.0.1:5000/generate-celeb-selfie"
# ==========================================

def get_b64(path):
    """Helper to convert local image file to base64."""
    if not os.path.exists(path):
        print(f"⚠️ Warning: File not found at {path}")
        return None
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")

def run_test():
    person_b64 = get_b64(PERSON_IMAGE_PATH)
    celeb_b64 = get_b64(CELEB_IMAGE_PATH)

    if not person_b64:
        print("❌ Error: PERSON_IMAGE_PATH does not exist. Please update the path in this script.")
        return

    # Payload for the API
    payload = {
        "image_b64": person_b64,
        "celeb_image_b64": celeb_b64,
        "celebrity_name": "the person from image 2", # Fallback name
        "template_id": "two_person_selfie",
        "filename": os.path.basename(PERSON_IMAGE_PATH),
        "celeb_filename": os.path.basename(CELEB_IMAGE_PATH) if CELEB_IMAGE_PATH else "celeb.png"
    }

    print(f"🚀 Sending request to {API_URL}...")
    print(f"📸 Image 1: {PERSON_IMAGE_PATH}")
    print(f"📸 Image 2: {CELEB_IMAGE_PATH if CELEB_IMAGE_PATH else 'None (Name based)'}")
    
    try:
        response = requests.post(API_URL, json=payload, timeout=600)
        
        if response.status_code == 200:
            data = response.json()
            generated_url = data.get("url")
            print("-" * 50)
            print(f"✅ Success! Selfie generated.")
            print(f"🔗 URL: {generated_url}")
            print("-" * 50)
        else:
            print(f"❌ API Error {response.status_code}: {response.text}")
            
    except requests.exceptions.ConnectionError:
        print("❌ Connection Error: Is the FastAPI server running on port 5000?")
        print("💡 Run: uvicorn main_celebselfie:app --port 5000")
    except Exception as e:
        print(f"❌ An error occurred: {e}")

if __name__ == "__main__":
    run_test()
