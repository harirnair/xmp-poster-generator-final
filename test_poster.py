import base64
import requests
import os

# ==========================================
# TEST SETTINGS for Futuristic Warrior Poster
# ==========================================
# Path to the person (Input 1)
PERSON_IMAGE_PATH = r"C:\Users\harir\Downloads\WhatsApp Image 2026-04-02 at 3.53.08 PM.jpeg"

# Path to the background (Input 2)
BG_IMAGE_PATH = r"C:\Users\harir\Downloads\WhatsApp Image 2026-04-06 at 1.27.14 PM.jpeg"

# Local API URL (running via uvicorn)
API_URL = "http://127.0.0.1:5001/generate-poster"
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
    bg_b64 = get_b64(BG_IMAGE_PATH)

    if not person_b64:
        print("❌ Error: PERSON_IMAGE_PATH does not exist. Please check your Downloads folder.")
        # Try checking for (1) variant if the original doesn't exist
        fallback = PERSON_IMAGE_PATH.replace(".jpeg", " (1).jpeg")
        person_b64 = get_b64(fallback)
        if person_b64:
             print(f"Found fallback at: {fallback}")
        else:
            return

    if not bg_b64:
        print("❌ Error: BG_IMAGE_PATH does not exist. Please check your Downloads folder.")
        return

    # Payload for the API
    payload = {
        "image_b64": person_b64,
        "bg_image_b64": bg_b64,
        "filename": os.path.basename(PERSON_IMAGE_PATH),
        "bg_filename": os.path.basename(BG_IMAGE_PATH)
    }

    print(f"🚀 Sending request to {API_URL}...")
    print(f"📸 Image 1: {PERSON_IMAGE_PATH}")
    print(f"📸 Background: {BG_IMAGE_PATH}")
    
    try:
        # Long timeout for image generation
        response = requests.post(API_URL, json=payload, timeout=600)
        
        if response.status_code == 200:
            data = response.json()
            generated_url = data.get("url")
            print("-" * 50)
            print(f"✅ Success! Futuristic Warrior Poster generated.")
            print(f"🔗 URL: {generated_url}")
            print("-" * 50)
            
            # --- NEW: Generate Transition GIF ---
            try:
                from poster_gif import create_futuristic_gif
                gif_path = create_futuristic_gif(PERSON_IMAGE_PATH, generated_url)
                print(f"🎉 GIF generated at: {gif_path}")
            except Exception as e:
                print(f"⚠️ Could not generate GIF: {e}")
            # -----------------------------------

        else:
            print(f"❌ API Error {response.status_code}: {response.text}")
            
    except requests.exceptions.ConnectionError:
        print("❌ Connection Error: Is the FastAPI server running on port 5001?")
        print("💡 Run: uvicorn main_poster:app --port 5001")
    except Exception as e:
        print(f"❌ An error occurred: {e}")

if __name__ == "__main__":
    run_test()
