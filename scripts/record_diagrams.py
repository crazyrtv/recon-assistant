"""Record the animated diagrams to GIF and MP4 (frame by frame, deterministic).

Usage:  .venv/bin/python scripts/record_diagrams.py            # both, full
        .venv/bin/python scripts/record_diagrams.py --preview  # a few PNG frames to check layout
Needs the app running on 127.0.0.1:8000 and Google Chrome installed.
"""
import io, sys
from pathlib import Path
import imageio.v2 as imageio
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = [ROOT / "frontend" / "public" / "media", ROOT / "frontend" / "dist" / "media"]  # docs link to frontend/public/media - one copy
for o in OUT:
    o.mkdir(parents=True, exist_ok=True)
preview = "--preview" in sys.argv

with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    # Render the 1280x720 vector scene at 1.5x pixel density -> crisp 1920x1080 frames.
    page = browser.new_page(viewport={"width": 1280, "height": 720}, device_scale_factor=1.5)
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    for key, name in (("flow", "user-flow"), ("plain", "architecture-plain"), ("aws", "aws-architecture")):
        if only and key not in only:
            continue
        page.goto(f"http://127.0.0.1:8000/?capture={key}")
        page.wait_for_function("window.__setT !== undefined")
        dur = page.evaluate("window.__duration")

        def frame(t):
            page.evaluate(f"window.__setT({t})")
            page.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
            return Image.open(io.BytesIO(page.screenshot(clip={"x": 0, "y": 0, "width": 1280, "height": 720}))).convert("RGB")

        if preview:
            for t in [x + 2.5 for x in range(0, int(dur), 4)]:
                frame(t).save(f"/tmp/shots/{name}_{t}.png")
            continue
        fps_mp4, fps_gif = 30, 10
        n = int(dur * fps_mp4)
        frames, gif = [], []
        for i in range(n):
            im = frame(i / fps_mp4)
            frames.append(im)
            if i % round(fps_mp4 / fps_gif) == 0:
                gif.append(im.resize((1280, 720), Image.LANCZOS))
        for o in OUT:
            w = imageio.get_writer(o / f"{name}.mp4", fps=fps_mp4, codec="libx264", quality=9, pixelformat="yuv420p", macro_block_size=8,
                                   ffmpeg_params=["-preset", "slow", "-tune", "animation", "-movflags", "+faststart"])
            for im in frames:
                w.append_data(__import__("numpy").asarray(im))
            w.close()
            pal = [g.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) for g in gif]
            pal[0].save(o / f"{name}.gif", save_all=True, append_images=pal[1:], duration=int(1000 / fps_gif), loop=0, optimize=True)
        print(name, f"{dur}s", len(frames), "mp4 frames,", len(gif), "gif frames")
    browser.close()
