import os
import re
import asyncio
import subprocess
import requests
import streamlit as st
import edge_tts
import imageio_ffmpeg

st.set_page_config(page_title="RizMedia AI Video Studio", layout="wide")
st.title("RizMedia Style AI Video Studio (Web)")
st.caption("Real Visuals • Neural Voice • Auto Video Length • Zero API Keys")

OUTPUT_AUDIO = "voiceover.mp3"
OUTPUT_VIDEO = "riz_studio_web.mp4"
TEMP_DIR = "temp_visuals"

VOICES = {
    "Andrew (Male - Realistic Documentary)": "en-US-AndrewNeural",
    "Ava (Female - Warm Storytelling)": "en-US-AvaNeural",
    "Brian (Male - Deep Narrator)": "en-US-BrianNeural",
    "Emma (Female - Clear)": "en-US-EmmaNeural",
    "Asad (Urdu - Male)": "ur-PK-AsadNeural",
    "Uzma (Urdu - Female)": "ur-PK-UzmaNeural",
    "Madhur (Hindi - Male)": "hi-IN-MadhurNeural",
    "Swara (Hindi - Female)": "hi-IN-SwaraNeural",
}

def fetch_free_images(query, limit=8):
    os.makedirs(TEMP_DIR, exist_ok=True)
    for old in os.listdir(TEMP_DIR):
        try:
            os.remove(os.path.join(TEMP_DIR, old))
        except Exception:
            pass

    headers = {"User-Agent": "RizStudioWeb/2.0 (EducationalApp)"}
    url = "https://wikimedia.org"
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": f"filetype:bitmap {query}",
        "gsrnamespace": 6,
        "gsrlimit": limit,
        "prop": "imageinfo",
        "iiprop": "url",
        "iiurlwidth": 1280,
        "format": "json",
    }
    saved_paths = []
    try:
        resp = requests.get(url, params=params, headers=headers, timeout=15).json()
        pages = resp.get("query", {}).get("pages", {})
        for idx, page in enumerate(pages.values()):
            info = page.get("imageinfo", [{}])[0]
            img_url = info.get("thumburl") or info.get("url")
            if not img_url:
                continue
            img_data = requests.get(img_url, headers=headers, timeout=15).content
            ext = ".png" if img_url.lower().endswith(".png") else ".jpg"
            raw_path = os.path.join(TEMP_DIR, f"scene_{idx}{ext}")
            with open(raw_path, "wb") as f:
                f.write(img_data)
            saved_paths.append(raw_path)
    except Exception:
        pass
    return saved_paths

def extract_keywords(script_text):
    words = re.findall(r"\b[A-Za-z]{4,}\b", script_text)
    stop = {"this", "that", "with", "from", "have", "were", "they", "their", "about", "there", "which"}
    filtered = [w for w in words if w.lower() not in stop]
    return " ".join(filtered[:4]) if filtered else "cinematic landscape mountains"

async def generate_voice(text, voice_id, rate_str):
    communicate = edge_tts.Communicate(text, voice_id, rate=rate_str)
    await communicate.save(OUTPUT_AUDIO)

topic = st.text_input("Visual Topic (English)", placeholder="e.g. Taj Mahal, Ancient Rome, Black Holes")
script = st.text_area("Full Script", height=180, placeholder="Write or paste your full script here...")

col1, col2, col3 = st.columns(3)
with col1:
    voice_choice = st.selectbox("Neural Voice", list(VOICES.keys()))
with col2:
    speed_choice = st.selectbox("Voice Speed", ["-10% (Dramatic Slow)", "+0% (Natural)", "+12% (Fast Shorts)"], index=1)
with col3:
    aspect_choice = st.selectbox("Video Format", ["16:9 (YouTube Long Form)", "9:16 (Shorts / Reels / TikTok)"])

if st.button("Generate Video", type="primary", use_container_width=True):
    if not script.strip():
        st.warning("Please enter a script first!")
    else:
        with st.spinner("Step 1/3: Generating realistic neural voiceover..."):
            rate_val = speed_choice.split(" ")[0]
            asyncio.run(generate_voice(script.strip(), VOICES[voice_choice], rate_val))

        query = topic.strip() or extract_keywords(script)
        with st.spinner(f"Step 2/3: Downloading real visuals for '{query}'..."):
            image_paths = fetch_free_images(query, limit=8)

        with st.spinner("Step 3/3: Rendering smooth-zoom MP4 video..."):
            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
            is_vertical = "9:16" in aspect_choice
            w, h = (720, 1280) if is_vertical else (1280, 720)

            if image_paths:
                list_file = os.path.join(TEMP_DIR, "slides.txt")
                with open(list_file, "w", encoding="utf-8") as f:
                    for _ in range(50):
                        for img in image_paths:
                            abs_img = os.path.abspath(img).replace("\\", "/")
                            f.write(f"file '{abs_img}'\n")
                            f.write("duration 5\n")
                    last_img = os.path.abspath(image_paths[-1]).replace("\\", "/")
                    f.write(f"file '{last_img}'\n")

                vf = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},zoompan=z='min(zoom+0.0008,1.15)':d=120:s={w}x{h}:fps=24"
                cmd = [
                    ffmpeg_exe, "-y",
                    "-f", "concat", "-safe", "0", "-i", list_file,
                    "-i", OUTPUT_AUDIO,
                    "-vf", vf,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest",
                    OUTPUT_VIDEO,
                ]
            else:
                cmd = [
                    ffmpeg_exe, "-y",
                    "-f", "lavfi", "-i", f"color=c=#0f172a:s={w}x{h}:r=24",
                    "-i", OUTPUT_AUDIO,
                    "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest",
                    OUTPUT_VIDEO,
                ]

            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        st.success("Your video is ready!")
        st.video(OUTPUT_VIDEO)
        with open(OUTPUT_VIDEO, "rb") as vf_file:
            st.download_button("Download MP4 Video", vf_file, file_name="riz_studio_video.mp4", mime="video/mp4")
