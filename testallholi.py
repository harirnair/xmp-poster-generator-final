import base64
import requests
import os

API_URL = "http://localhost:8000/generate-holi"
OUTPUT_FOLDER = "caricature_output"

# Ensure output folder exists
os.makedirs(OUTPUT_FOLDER, exist_ok=True)

# Image paths
MALE_IMAGE_PATH = r"C:\Users\harir\Pictures\Screenshots 1\Screenshot 2026-03-02 124956.png"
FEMALE_IMAGE_PATH = r"C:\Users\harir\Downloads\539253d0e10465879c660b242669ae08.jpg"

# Caricature Templates from main.py
MALE_TEMPLATES = [
    "male_scientist", "male_astronaut", "male_superhero", "male_doctor",
    "male_chef", "male_pilot", "male_athlete", "male_firefighter"
]
FEMALE_TEMPLATES = [
    "female_scientist", "female_astronaut", "female_superhero", "female_doctor",
    "female_chef", "female_pilot", "female_athlete", "female_firefighter"
]

def encode_image(image_path):
    if not os.path.exists(image_path):
        print(f"❌ File not found: {image_path}")
        return None
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")

def run_templates(image_path, templates, gender_label):
    print(f"\n🚀 Running {gender_label} templates...")
    image_b64 = encode_image(image_path)
    if not image_b64:
        return []

    results = []
    for template_id in templates:
        print(f"📤 Sending to {template_id} ...")
        payload = {
            "image_b64": image_b64,
            "filename": os.path.basename(image_path),
            "template_id": template_id
        }
        try:
            response = requests.post(API_URL, json=payload, timeout=300)
            if response.status_code == 200:
                data = response.json()
                url = data.get("url")
                print(f"✅ Success ({template_id})! URL: {url}")
                
                # Download and save the image one by one
                try:
                    img_response = requests.get(url, timeout=30)
                    if img_response.status_code == 200:
                        save_path = os.path.join(OUTPUT_FOLDER, f"{template_id}.png")
                        with open(save_path, "wb") as f:
                            f.write(img_response.content)
                        print(f"💾 Saved to {save_path}")
                    else:
                        print(f"⚠️ Failed to download image from {url}")
                except Exception as save_err:
                    print(f"❌ Error saving image: {save_err}")

                results.append((template_id, url))
            else:
                print(f"❌ Error {response.status_code} for {template_id}: {response.text}")
                results.append((template_id, f"Error: {response.status_code}"))
        except Exception as e:
            print(f"❌ Exception for {template_id}: {e}")
            results.append((template_id, f"Exception: {e}"))
    
    return results

def main():
    print("🎨 Starting Caricature AI Photobooth Batch Test")
    
    all_results = []
    
    # Run Male Templates
    male_results = run_templates(MALE_IMAGE_PATH, MALE_TEMPLATES, "Male")
    if male_results:
        all_results.extend(male_results)
        
    # Run Female Templates
    female_results = run_templates(FEMALE_IMAGE_PATH, FEMALE_TEMPLATES, "Female")
    if female_results:
        all_results.extend(female_results)
        
    print("\n" + "="*80)
    print(f"📊 FINAL RESULTS ({len(all_results)} TOTAL)")
    print("="*80)
    for i, (tid, res) in enumerate(all_results, 1):
        print(f"{i:02d}. {tid:<20}: {res}")
    print("="*80)

if __name__ == "__main__":
    main()
