import asyncio, json, os, re, subprocess, textwrap
from pathlib import Path
import requests
import edge_tts

ROOT = Path(__file__).parent
OUT = ROOT / "output"
ASSETS = OUT / "assets"
OUT.mkdir(exist_ok=True)
ASSETS.mkdir(exist_ok=True)
EPISODE = os.getenv("EPISODE", "cocacola")
DATA_PATH = ROOT / "episodes" / f"{EPISODE}.json"
if not DATA_PATH.exists():
    DATA_PATH = ROOT / "script.json"
data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
VOICE = data.get("voice", "hi-IN-MadhurNeural")
W, H, FPS = 1280, 720, 25

def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

def commons_image(query, index):
    """Try the scene query first, then broader Coca-Cola image searches."""
    api = "https://commons.wikimedia.org/w/api.php"
    searches = [
        query,
        "Coca-Cola bottle",
        "Coca-Cola vintage advertisement"
    ]
    for search in searches:
        params = {
            "action": "query", "generator": "search",
            "gsrsearch": search + " filetype:bitmap",
            "gsrnamespace": 6, "gsrlimit": 15, "prop": "imageinfo",
            "iiprop": "url|extmetadata", "iiurlwidth": 1800, "format": "json"
        }
        try:
            r = requests.get(api, params=params, timeout=35,
                             headers={"User-Agent": "DocumentaryBuilder/1.1 (educational project)"})
            r.raise_for_status()
            pages = r.json().get("query", {}).get("pages", {})
            candidates = sorted(pages.values(), key=lambda p: p.get("index", 999))
            for page in candidates:
                info = (page.get("imageinfo") or [{}])[0]
                url = info.get("thumburl") or info.get("url")
                if not url or not re.search(r"\.(jpg|jpeg|png|webp)(\?|$)", url, re.I):
                    continue
                dest = ASSETS / f"scene_{index:02d}" / "image.jpg"
                dest.parent.mkdir(parents=True, exist_ok=True)
                try:
                    img = requests.get(url, timeout=45,
                                       headers={"User-Agent": "DocumentaryBuilder/1.1"})
                    img.raise_for_status()
                    if len(img.content) < 12000:
                        continue
                    dest.write_bytes(img.content)
                    meta = info.get("extmetadata", {})
                    clean = lambda k: re.sub("<[^>]+>", "", meta.get(k, {}).get("value", "")).strip()
                    return dest, {
                        "file": page.get("title", ""),
                        "artist": clean("Artist"),
                        "license": clean("LicenseShortName"),
                        "source": info.get("descriptionurl", "")
                    }
                except Exception:
                    continue
        except Exception as e:
            print(f"Image search warning for scene {index} ({search}): {e}")
    return None, {}

async def make_audio(text, dest):
    communicate = edge_tts.Communicate(text, VOICE, rate="+4%")
    await communicate.save(str(dest))

def make_stylized_fallback(dest, title):
    """Only used if Wikimedia returns no usable image anywhere; never a plain brown text screen."""
    from PIL import Image, ImageDraw, ImageFont
    im = Image.new("RGB", (W, H))
    px = im.load()
    for y in range(H):
        t = y / H
        c = (int(35 + 35*t), int(8 + 12*t), int(12 + 15*t))
        for x in range(W):
            px[x, y] = c
    d = ImageDraw.Draw(im)
    d.ellipse((760, 80, 1330, 650), fill=(185, 18, 35), outline=(245, 210, 190), width=8)
    d.rounded_rectangle((925, 180, 1080, 570), radius=38, fill=(245, 235, 215), outline=(255,255,255), width=5)
    d.rectangle((970, 130, 1035, 205), fill=(245, 235, 215))
    d.rounded_rectangle((945, 285, 1060, 390), radius=12, fill=(185, 18, 35))
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 44)
    except Exception:
        font = ImageFont.load_default()
    d.text((70, 300), textwrap.fill(title, 30), fill=(255, 245, 235), font=font)
    im.save(dest, quality=94)

def main():
    scenes = data.get("scenes", [])
    if not scenes:
        raise SystemExit("No scenes found in episode JSON")

    # First collect all scene images. This lets a scene reuse a real image
    # found for a later scene instead of falling back to a blank title card.
    image_records = []
    image_pool = []
    for i, scene in enumerate(scenes, 1):
        query = scene.get("visual_query", data.get("title", "Coca-Cola history"))
        image_path, meta = commons_image(query, i)
        image_records.append((image_path, meta))
        if image_path:
            image_pool.append((image_path, meta))

    attribution = []
    clips = []
    for i, scene in enumerate(scenes, 1):
        print(f"[{i}/{len(scenes)}] Narration and visuals")
        audio = ASSETS / f"scene_{i:02d}.mp3"
        asyncio.run(make_audio(scene["text"], audio))

        image_path, meta = image_records[i - 1]
        if image_path is None and image_pool:
            # Cycle through available real images so every scene has a visual.
            image_path, meta = image_pool[(i - 1) % len(image_pool)]
            attribution.append(
                f"Scene {i}: Reused image from Wikimedia Commons — {meta.get('file','')}"
                f" | Creator: {meta.get('artist','not stated')}"
                f" | Licence: {meta.get('license','check source')}"
                f" | {meta.get('source','')}"
            )
        elif image_path is None:
            image_path = ASSETS / f"scene_{i:02d}_illustrated.jpg"
            make_stylized_fallback(image_path, scene.get("visual_query", data.get("title", "Coca-Cola history")))
            attribution.append(f"Scene {i}: Original generated graphic fallback; no Wikimedia image was available.")
        else:
            attribution.append(
                f"Scene {i}: {meta.get('file','')} | Creator: {meta.get('artist','not stated')}"
                f" | Licence: {meta.get('license','check source')} | {meta.get('source','')}"
            )

        probe = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", str(audio)], text=True
        ).strip()
        duration = max(3.0, float(probe) + 0.5)
        clip = OUT / f"scene_{i:02d}.mp4"
        # Use alternating pan/zoom direction to add movement to reused stills.
        zoom = "min(zoom+0.00035,1.08)" if i % 2 else "max(zoom-0.00020,1.0)"
        vf = (
            f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,"
            f"crop={W*2}:{H*2},zoompan=z='{zoom}':d=1:s={W}x{H}:fps={FPS},"
            "format=yuv420p"
        )
        run([
            "ffmpeg", "-y", "-loop", "1", "-i", str(image_path), "-i", str(audio),
            "-t", f"{duration:.2f}", "-vf", vf, "-r", str(FPS),
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
            "-c:a", "aac", "-b:a", "160k", "-af", "apad", "-shortest", str(clip)
        ])
        clips.append(clip)

    concat = OUT / "concat.txt"
    concat.write_text(
        "\n".join("file '" + p.name + "'" for p in clips) + "\n",
        encoding="utf-8"
    )
    final = OUT / f"{EPISODE}_documentary.mp4"
    run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat),
        "-c", "copy", "-movflags", "+faststart", str(final)
    ])
    (OUT / "image_attributions.txt").write_text(
        "\n".join(attribution), encoding="utf-8"
    )
    print(f"VIDEO_READY={final}")
    print(f"Scenes rendered: {len(scenes)}")

if __name__ == "__main__":
    main()
