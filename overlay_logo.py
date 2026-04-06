"""
Video Logo Overlay Script
Places the Breitling logo in the top right corner of a video using FFmpeg.

Usage:
    python overlay_logo.py <input_video_path> [output_video_path]
    
Example:
    python overlay_logo.py input.mp4
    python overlay_logo.py input.mp4 output.mp4
"""

import sys
import os
import subprocess
from pathlib import Path


def overlay_logo(input_video_path, output_video_path=None, logo_path=None, logo_scale=0.15, margin=20):
    """
    Overlay a logo image on the top right corner of a video using FFmpeg.
    
    Args:
        input_video_path (str): Path to the input video file
        output_video_path (str, optional): Path for the output video. If None, generates automatically
        logo_path (str, optional): Path to the logo image. If None, uses default Breitling logo
        logo_scale (float): Scale factor for the logo relative to video width (default: 0.15 = 15%)
        margin (int): Margin from the top-right corner in pixels (default: 20)
    """
    
    # Set default logo path if not provided
    if logo_path is None:
        script_dir = Path(__file__).parent
        logo_path = script_dir / "RGB_Breitling.png"
    
    # Check if input video exists
    if not os.path.exists(input_video_path):
        print(f"Error: Input video file not found: {input_video_path}")
        sys.exit(1)
    
    # Check if logo exists
    if not os.path.exists(logo_path):
        print(f"Error: Logo file not found: {logo_path}")
        sys.exit(1)
    
    # Generate output path if not provided
    if output_video_path is None:
        input_path = Path(input_video_path)
        output_video_path = input_path.parent / f"{input_path.stem}_with_logo{input_path.suffix}"
    
    print(f"Processing video: {input_video_path}")
    print(f"Using logo: {logo_path}")
    print(f"Output will be saved to: {output_video_path}")
    
    try:
        # FFmpeg command to overlay logo on a 720x150 black banner at bottom center
        # 1. Create 720x150 black background.
        # 2. Scale logo to fit inside 720x150 (max size, keep aspect ratio).
        # 3. Overlay logo on black background (centered).
        # 4. Overlay the resulting banner at the bottom center of the video.
        
        filter_complex = (
            f"color=s=720x150:c=black[bg];"
            f"[1:v]scale=720:150:force_original_aspect_ratio=decrease[logo_scaled];"
            f"[bg][logo_scaled]overlay=(W-w)/2:(H-h)/2[footer];"
            f"[0:v][footer]overlay=(W-w)/2:H-h"
        )
        
        cmd = [
            "ffmpeg", "-y",  # overwrite output file if exists
            "-i", str(input_video_path),  # input video
            "-i", str(logo_path),  # input logo image
            "-filter_complex", filter_complex,  # overlay filter
            "-c:a", "copy",  # copy audio without re-encoding
            "-c:v", "libx264",  # video codec
            "-preset", "fast",  # encoding preset
            "-crf", "18",  # quality (lower = better, 18 is high quality)
            str(output_video_path)
        ]
        
        print("\nRunning FFmpeg...")
        print(f"Command: {' '.join(cmd)}\n")
        
        # Run FFmpeg command
        result = subprocess.run(cmd, check=True, capture_output=False, text=True)
        
        print(f"\n✓ Success! Video saved to: {output_video_path}")
        
    except subprocess.CalledProcessError as e:
        print(f"\n✗ FFmpeg error: Command failed with exit code {e.returncode}")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ Error processing video: {str(e)}")
        sys.exit(1)


def main():
    """Main function to parse arguments and run the overlay."""
    
    if len(sys.argv) < 2:
        print("Error: No input video provided")
        print("\nUsage:")
        print("  python overlay_logo.py <input_video_path> [output_video_path]")
        print("\nExamples:")
        print("  python overlay_logo.py video.mp4")
        print("  python overlay_logo.py video.mp4 output.mp4")
        print("  python overlay_logo.py \"path/to/my video.mp4\"")
        sys.exit(1)
    
    input_video = sys.argv[1]
    output_video = sys.argv[2] if len(sys.argv) > 2 else None
    
    overlay_logo(input_video, output_video)


if __name__ == "__main__":
    main()
