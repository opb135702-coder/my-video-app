import os
import re
import asyncio
import subprocess
import threading
import requests
import flet as ft
import edge_tts
import imageio_ffmpeg

OUTPUT_AUDIO = "voiceover.mp3"
OUTPUT_VIDEO = "riz_studio_final.mp4"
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

def fetch_free_images(query, limit=6):
    os.makedirs(TEMP_DIR, exist_ok=True)
    for old in os.listdir(TEMP_DIR):
        try:
            os.remove(os.path.join(TEMP_DIR, old))
        except Exception:
            pass

    headers = {"User-Agent": "LuminaRizStudio/1.0 (DesktopApp)"}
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
    return " ".join(filtered[:4]) if filtered else "nature mountains landscape"

def main(page: ft.Page):
    page.title = "Lumina / RizMedia Style Studio (Zero API)"
    page.theme_mode = ft.ThemeMode.DARK
    page.bgcolor = "#0F1117"
    page.padding = 20
    page.window.width = 1200
    page.window.height = 800

    status_text = ft.Text("Ready! Paste your script below and click Generate Video.", color="#94A3B8", size=14)
    progress_ring = ft.ProgressRing(visible=False, width=20, height=20, stroke_width=2)

    topic_input = ft.TextField(
        label="Visual Search Topic (e.g. Taj Mahal, Space, Alexander, Nature)",
        hint_text="Type main topic for real photos (English words give best results)...",
        border_color="#2D3748",
        bgcolor="#161B26",
    )

    script_input = ft.TextField(
        label="Full Video Script (10 seconds to 15 minutes)",
        multiline=True,
        min_lines=10,
        max_lines=15,
        hint_text="Paste your full script here—video length automatically matches your script...",
        border_color="#2D3748",
        bgcolor="#161B26",
    )

    voice_dropdown = ft.Dropdown(
        label="Realistic Neural Voice (100% Free)",
        options=[ft.dropdown.Option(k) for k in VOICES.keys()],
        value="Andrew (Male - Realistic Documentary)",
        border_color="#2D3748",
        bgcolor="#161B26",
    )

    aspect_dropdown = ft.Dropdown(
        label="Aspect Ratio",
        options=[
            ft.dropdown.Option("16:9 (YouTube / Documentary)"),
            ft.dropdown.Option("9:16 (Shorts / Reels)"),
        ],
        value="16:9 (YouTube / Documentary)",
        border_color="#2D3748",
        bgcolor="#161B26",
    )

    async def generate_voice(text, voice_id):
        communicate = edge_tts.Communicate(text, voice_id)
        await communicate.save(OUTPUT_AUDIO)

    def build_video_pipeline():
        try:
            script = (script_input.value or "").strip()
            if not script:
                status_text.value = "Please paste or type a script first."
                progress_ring.visible = False
                page.update()
                return

            status_text.value = "Step 1/3: Generating realistic human voiceover..."
            page.update()
            asyncio.run(generate_voice(script, VOICES[voice_dropdown.value]))

            query = (topic_input.value or "").strip() or extract_keywords(script)
            status_text.value = f"Step 2/3: Downloading real visuals for '{query}'..."
            page.update()
            image_paths = fetch_free_images(query, limit=8)

            status_text.value = "Step 3/3: Rendering smooth-zoom MP4 video (matching exact audio length)..."
            page.update()

            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
            is_vertical = "9:16" in (aspect_dropdown.value or "")
            w, h = (720, 1280) if is_vertical else (1280, 720)

            if image_paths:
                list_file = os.path.join(TEMP_DIR, "slides.txt")
                with open(list_file, "w", encoding="utf-8") as f:
                    for _ in range(40):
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
            abs_out = os.path.abspath(OUTPUT_VIDEO)
            status_text.value = f"Done! Saved at: {abs_out}"
            os.startfile(abs_out)
        except Exception as ex:
            status_text.value = f"Error: {str(ex)}"
        finally:
            progress_ring.visible = False
            page.update()

    def on_generate(e):
        progress_ring.visible = True
        status_text.value = "Starting 1-Tap AI Video Automation..."
        page.update()
        threading.Thread(target=build_video_pipeline, daemon=True).start()

    sidebar = ft.Container(
        expand=True,
        bgcolor="#161B26",
        border_radius=12,
        padding=24,
        content=ft.Column(
            controls=[
                ft.Text("1-Tap AI Video Studio (RizMedia Style)", size=24, weight=ft.FontWeight.BOLD, color="#38BDF8"),
                ft.Text("Real Visuals + Realistic Neural Voice • 100% Free (Zero API Keys)", size=13, color="#94A3B8"),
                ft.Divider(color="#2D3748"),
                topic_input,
                script_input,
                ft.Row([ft.Expanded(voice_dropdown), ft.Expanded(aspect_dropdown)], spacing=12),
                ft.ElevatedButton(
                    "Generate Video (Auto Length + Auto Play)",
                    icon=ft.Icons.AUTO_AWESOME,
                    on_click=on_generate,
                    bgcolor="#0284C7",
                    color="#FFFFFF",
                    height=48,
                ),
                ft.Row([progress_ring, ft.Expanded(status_text)]),
            ],
            spacing=14,
            scroll=ft.ScrollMode.AUTO,
        ),
    )

    page.add(sidebar)

ft.run(main)