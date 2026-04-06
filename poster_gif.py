import os
import requests
from PIL import Image, ImageOps, ImageDraw

def create_futuristic_gif(before_path_or_url, after_url, output_path="warrior_transition.gif"):
    """
    Creates a cinematic transition GIF: 
    Input (Motion) -> Fade to Black -> Output (Fade In + Motion) 
    Optimized for size (<2MB).
    """
    print(f"🎬 Creating cinematic transition GIF...")
    
    # 1. Load Images
    if before_path_or_url.startswith("http"):
        img1 = Image.open(requests.get(before_path_or_url, stream=True).raw).convert("RGB")
    else:
        img1 = Image.open(before_path_or_url).convert("RGB")
        
    img2 = Image.open(requests.get(after_url, stream=True).raw).convert("RGB")
    
    # 2. SIZE OPTIMIZATION: Extra small resolution for <2MB
    target_width = 280
    w_after, h_after = img2.size
    aspect_ratio = h_after / w_after
    target_height = int(target_width * aspect_ratio)
    
    img2 = img2.resize((target_width, target_height), Image.Resampling.LANCZOS)
    img1 = ImageOps.fit(img1, (target_width, target_height), Image.Resampling.LANCZOS)
    
    black_frame = Image.new("RGB", (target_width, target_height), (0, 0, 0))
    frames = []

    def get_zoomed(image, factor):
        zw = int(target_width / factor)
        zh = int(target_height / factor)
        left = (target_width - zw) // 2
        top = (target_height - zh) // 2
        zoomed = image.crop((left, top, left + zw, top + zh))
        return zoomed.resize((target_width, target_height), Image.Resampling.LANCZOS)

    # Stage 1: Input Image with Zoom (0.8s = 8 frames)
    for i in range(8):
        factor = 1.0 + (i / 7.0) * 0.05
        frames.append(get_zoomed(img1, factor))
        
    # Stage 2: Fade Input to Black (0.4s = 4 frames)
    last_input = frames[-1]
    for i in range(1, 5):
        alpha = i / 4.0
        frames.append(Image.blend(last_input, black_frame, alpha))
        
    # Stage 3: Black Buffer (0.2s = 2 frames)
    for _ in range(2):
        frames.append(black_frame)
        
    # Stage 4: Fade Black to Output (0.4s = 4 frames)
    # We'll start the zoom from 1.0 simultaneously
    for i in range(1, 6):
        alpha = i / 5.0
        factor = 1.0 + (i / 5.0) * 0.02 # Start small zoom during fade
        warrior_frame = get_zoomed(img2, factor)
        frames.append(Image.blend(black_frame, warrior_frame, alpha))
        
    # Stage 5: Output Image with Zoom (0.8s = 8 frames)
    for i in range(8):
        factor = 1.02 + (i / 7.0) * 0.05 # Continue zoom
        frames.append(get_zoomed(img2, factor))

    # Save GIF with high compression and optimized palette
    print(f"💾 Saving GIF to: {output_path}")
    # Convert to P mode with 64 colors for maximum compression
    optimized_frames = []
    for f in frames:
        optimized_frames.append(f.convert("P", palette=Image.Palette.ADAPTIVE, colors=64))

    optimized_frames[0].save(
        output_path, 
        save_all=True, 
        append_images=optimized_frames[1:], 
        duration=100, 
        loop=0,
        optimize=True
    )
    
    file_size = os.path.getsize(output_path) / (1024 * 1024)
    print(f"✅ GIF created successfully! Size: {file_size:.2f} MB")
    return os.path.abspath(output_path)

if __name__ == "__main__":
    # Previous run test values
    BEFORE = r"C:\Users\harir\Downloads\WhatsApp Image 2026-04-02 at 3.53.09 PM.jpeg"
    AFTER = "https://v3b.fal.media/files/b/0a952433/pfD6snsaMZ8-4VVp0Zdkk_rIdH7Tg3.png"
    create_futuristic_gif(BEFORE, AFTER)
