import subprocess
import os
from pathlib import Path

def add_audio_to_video(video_path, audio_path, output_path, replace_audio=True):
    """
    Add audio to a video file using ffmpeg.
    
    Args:
        video_path: Path to the input video file
        audio_path: Path to the audio file to add
        output_path: Path for the output video file
        replace_audio: If True, replaces existing audio. If False, mixes with existing audio.
    """
    video_path = Path(video_path)
    audio_path = Path(audio_path)
    output_path = Path(output_path)
    
    # Check if input files exist
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")
    
    print(f"Adding audio to video...")
    print(f"Video: {video_path.name}")
    print(f"Audio: {audio_path.name}")
    print(f"Output: {output_path.name}")
    
    # Build ffmpeg command
    if replace_audio:
        # Replace existing audio with new audio
        # -map 0:v takes video from first input (video file)
        # -map 1:a takes audio from second input (audio file)
        # -c:v copy copies video without re-encoding
        # -c:a aac encodes audio to AAC format
        # -shortest makes output duration match the shortest input
        cmd = [
            'ffmpeg',
            '-i', str(video_path),
            '-i', str(audio_path),
            '-map', '0:v',  # Video from first input
            '-map', '1:a',  # Audio from second input
            '-c:v', 'copy',  # Copy video codec (no re-encoding)
            '-c:a', 'aac',   # Encode audio as AAC
            '-shortest',     # Match shortest duration
            '-y',            # Overwrite output file if exists
            str(output_path)
        ]
    else:
        # Mix new audio with existing audio
        cmd = [
            'ffmpeg',
            '-i', str(video_path),
            '-i', str(audio_path),
            '-filter_complex', '[0:a][1:a]amix=inputs=2:duration=first',
            '-c:v', 'copy',
            '-c:a', 'aac',
            '-y',
            str(output_path)
        ]
    
    try:
        # Run ffmpeg command
        result = subprocess.run(
            cmd,
            check=True,
            capture_output=True,
            text=True
        )
        print(f"\n[SUCCESS] Output saved to: {output_path.name}")
        print(f"File size: {output_path.stat().st_size / (1024*1024):.2f} MB")
        return True
        
    except subprocess.CalledProcessError as e:
        print(f"\n[ERROR] Error occurred while processing video:")
        print(f"Error: {e.stderr}")
        return False
    except FileNotFoundError:
        print("\n[ERROR] ffmpeg is not installed or not in PATH")
        print("Please install ffmpeg from: https://ffmpeg.org/download.html")
        return False

if __name__ == "__main__":
    # Define file paths
    video_file = "sorav-jain-business-influencer-in-india.mp4"
    audio_file = "sportsmusic.mp3"
    
    # Create output filename
    video_name = Path(video_file).stem
    output_file = f"{video_name}_with_audio.mp4"
    
    print("=" * 60)
    print("Video Audio Merger")
    print("=" * 60)
    
    # Add audio to video (replace existing audio)
    success = add_audio_to_video(
        video_path=video_file,
        audio_path=audio_file,
        output_path=output_file,
        replace_audio=True  # Set to False if you want to mix with existing audio
    )
    
    if success:
        print("\n" + "=" * 60)
        print(f"Video processing complete!")
        print(f"Output file: {output_file}")
        print("=" * 60)
    else:
        print("\nVideo processing failed. Please check the error messages above.")
