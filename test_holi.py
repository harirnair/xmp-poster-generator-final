import base64
import requests

IMAGE_PATH = r"C:\Users\harir\Downloads\WhatsApp Image 2026-03-04 at 10.21.39 AM.jpeg"
API_URL = "http://localhost:8000/generate-holi"

with open(IMAGE_PATH, "rb") as f:
    image_b64 = base64.b64encode(f.read()).decode("utf-8")
payload = {
    "image_b64": image_b64,
    "filename": "image.png",
    "template_id": "female_water_2"
}

print("📤 Sending image to /generate-holi ...")
response = requests.post(API_URL, json=payload, timeout=300)

if response.status_code == 200:
    data = response.json()
    print(f"✅ Success! Generated image URL:\n{data['url']}")
else:
    print(f"❌ Error {response.status_code}: {response.text}")
