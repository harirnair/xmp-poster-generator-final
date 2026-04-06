import base64
import io
import os
import requests
import time
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from rembg import remove
from PIL import Image
import uvicorn
from colorama import init, Fore, Style

# Initialize colorama
init(autoreset=True)

app = FastAPI(title="Background Removal API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ensure input directory exists
INPUT_DIR = "temprembginput"
os.makedirs(INPUT_DIR, exist_ok=True)

class ImageRequest(BaseModel):
    url: str = None
    image_b64: str = None

class ImageResponse(BaseModel):
    image_b64: str

def log_info(message, color=Fore.WHITE):
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
    print(f"{Fore.LIGHTBLACK_EX}[{timestamp}]{Style.RESET_ALL} {color}{message}{Style.RESET_ALL}")

def process_image(img_data: bytes) -> str:
    log_info("  - Removing background using rembg...", Fore.CYAN)
    start_time = time.time()
    
    # Open image from bytes
    input_image = Image.open(io.BytesIO(img_data))
    
    # Remove background
    output_image = remove(input_image)
    
    # Convert back to base64
    buffered = io.BytesIO()
    output_image.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
    
    duration = time.time() - start_time
    log_info(f"  - Background removal completed in {duration:.2f}s", Fore.BLUE)
    return img_str

@app.post("/remove-bg", response_model=ImageResponse)
async def remove_background(request: ImageRequest, raw_request: Request):
    client_host = raw_request.client.host
    log_info(f"Incoming Request from {client_host}", Fore.YELLOW + Style.BRIGHT)
    
    if not request.url and not request.image_b64:
        log_info("  - Error: No input provided", Fore.RED)
        raise HTTPException(status_code=400, detail="Either 'url' or 'image_b64' must be provided.")
    
    try:
        if request.url:
            log_info(f"  - Fetching image from URL: {request.url[:50]}...", Fore.CYAN)
            response = requests.get(request.url)
            response.raise_for_status()
            img_data = response.content
        else:
            log_info("  - Processing base64 image data...", Fore.CYAN)
            # Handle base64 input (check for data:image/png;base64,... prefix)
            b64_str = request.image_b64
            if "," in b64_str:
                b64_str = b64_str.split(",")[1]
            img_data = base64.b64decode(b64_str)
        
        # Save input image to folder
        filename = f"input_{int(time.time() * 1000)}.png"
        filepath = os.path.join(INPUT_DIR, filename)
        with open(filepath, "wb") as f:
            f.write(img_data)
        log_info(f"  - Saved input image to: {filepath}", Fore.BLUE)
        
        result_b64 = process_image(img_data)
        
        log_info("Request Processed Successfully!", Fore.GREEN + Style.BRIGHT)
        return ImageResponse(image_b64=result_b64)
    
    except requests.RequestException as e:
        log_info(f"  - Network Error: {str(e)}", Fore.RED)
        raise HTTPException(status_code=400, detail=f"Failed to fetch image from URL: {str(e)}")
    except Exception as e:
        log_info(f"  - Processing Error: {str(e)}", Fore.RED)
        raise HTTPException(status_code=500, detail=f"Error processing image: {str(e)}")

if __name__ == "__main__":
    log_info("Starting Background Removal API on http://0.0.0.0:8000", Fore.MAGENTA + Style.BRIGHT)
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="warning")
