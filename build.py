import asyncio, json, os, re, subprocess, sys, textwrap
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
    api = "https://commons.wikimedia.org/w/api.php"
    params = {"action":"query","generator":"search","gsrsearch":query+" filetype:bitmap",
              "gsrnamespace":6,"gsrlimit":12,"prop":"imageinfo",
              "iiprop":"url|extmetadata","iiurlwidth":1800,"format":"json"}
    try:
        r = requests.get(api, params=params, timeout=35, headers={"User-Agent":"DocumentaryBuilder/1.0 (educational project)"})
        r.raise_for_status()
        pages = r.json().get("query",{}).get("pages",{})
        candidates = sorted(pages.values(), key=lambda p: (p.get("title","").lower().endswith((".svg",".djvu")), p.get("title","")))
        for page in candidates:
            info = (page.get("imageinfo") or [{}])[0]
            url = info.get("thumburl") or info.get("url")
            if not url or not re.search(r"\.(jpg|jpeg|png|webp)(\?|$)", url, re.I):
                continue
            dest = ASSETS / f"scene_{index:02d}" / "image.jpg"
            dest.parent.mkdir(parents=True, exist_ok=True)
            img = requests.get(url, timeout=45, headers={"User-Agent":"DocumentaryBuilder/1.0"})
            img.raise_for_status()
            if len(img.content) < 12000: continue
            dest.write_bytes(img.content)
            meta = info.get("extmetadata",{})
            clean = lambda k: re.sub("<[^>]+>", "", meta.get(k,{}).get("value","")).strip()
            return dest, {"file":page.get("title",""),"artist":clean("Artist"),"license":clean("LicenseShortName"),"source":info.get("descriptionurl","")}
    except Exception as e:
        print(f"Image search warning for scene {index}: {e}")
    return None, {}

async def make_audio(text, dest):
    communicate = edge_tts.Communicate(text, VOICE, rate="+4%")
    await communicate.save(str(dest))

def escape_filter(path):
    return str(path.resolve()).replace("\\","/").replace(":","\\:").replace("'","\\'").replace("[","\\[").replace("]","\\]")

def main():
    scenes = data.get("scenes", [])
    if not scenes: raise SystemExit("No scenes found in episode JSON")
    attribution = []
    clips = []
    for i, scene in enumerate(scenes, 1):
        print(f"[{i}/{len(scenes)}] Narration and visuals")
        audio = ASSETS / f"scene_{i:02d}.mp3"
        asyncio.run(make_audio(scene["text"], audio))
        image_path, meta = commons_image(scene.get("visual_query", data.get("title","Coca-Cola history")), i)
        if image_path is None:
            # A clean branded chapter card is used only when Commons has no suitable image.
            from PIL import Image, ImageDraw, ImageFont
            image_path = ASSETS / f"scene_{i:02d}_fallback.jpg"
            im = Image.new("RGB",(W,H),(22,18,18)); d=ImageDraw.Draw(im)
            try: font=ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",48)
            except: font=ImageFont.load_default()
            title = scene.get("visual_query", data.get("title","Coca-Cola history"))
            d.text((70,300), textwrap.fill(title,34), fill=(245,235,225), font=font)
            im.save(image_path, quality=92)
        else:
            attribution.append(f"Scene {i}: {meta.get('file','')} | Creator: {meta.get('artist','not stated')} | Licence: {meta.get('license','check source')} | {meta.get('source','')}")
        probe = subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(audio)], text=True).strip()
        duration = max(3.0, float(probe) + 0.5)
        clip = OUT / f"scene_{i:02d}.mp4"
        # Gentle alternating push/pan; no captions or on-screen text.
        zoom = "min(zoom+0.00035,1.08)"
        vf = f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,crop={W*2}:{H*2},zoompan=z='{zoom}':d=1:s={W}x{H}:fps={FPS},format=yuv420p"
        run(["ffmpeg","-y","-loop","1","-i",str(image_path),"-i",str(audio),"-t",f"{duration:.2f}",
             "-vf",vf,"-r",str(FPS),"-c:v","libx264","-preset","veryfast","-crf","22",
             "-c:a","aac","-b:a","160k","-af","apad","-shortest",str(clip)])
        clips.append(clip)
    concat = OUT / "concat.txt"
    concat.write_text("\n".join("file '"+p.name+"'" for p in clips)+"\n", encoding="utf-8")
    final = OUT / f"{EPISODE}_documentary.mp4"
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),"-c","copy","-movflags","+faststart",str(final)])
    (OUT / "image_attributions.txt").write_text("\n".join(attribution) or "No Commons images were downloaded. Review visuals before publishing.", encoding="utf-8")
    print(f"VIDEO_READY={final}")
    print(f"Duration target from narration: {len(scenes)} scenes")

if __name__ == "__main__":
    main()
