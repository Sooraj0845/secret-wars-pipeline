#!/usr/bin/env python3
"""Render narrated anime/3D-style MP4 video with burned-in SRT captions.

Supports two rendering engines:
- ffmpeg (default): Pillow procedural anime/3D background (or custom assets/backgrounds/*)
  + FFmpeg zoompan camera motion + burned-in SRT captions.
- hyperframes: Generates an HTML/CSS animated composition (hyperframes CLI) and muxes
  audio + burned-in SRT captions via FFmpeg.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT_DIR = Path(__file__).resolve().parent.parent
EPISODES_DIR = ROOT_DIR / "episodes"
BACKGROUNDS_DIR = ROOT_DIR / "assets" / "backgrounds"
OUTPUT_DIR = ROOT_DIR / "output"

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv"}


def load_episode(episode_id: str) -> dict[str, Any]:
    path = EPISODES_DIR / f"{episode_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"Episode manifest not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def get_resolution(aspect_ratio: str) -> tuple[int, int]:
    if aspect_ratio == "16:9":
        return 1920, 1080
    return 1080, 1920


def probe_duration(media_path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(media_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip())


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return (0, 230, 118)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def generate_procedural_anime_bg(
    out_path: Path,
    width: int,
    height: int,
    title: str = "SECRET WARS",
    subtitle: str = "BATTLEWORLD",
    accent_hex: str = "#00e676",
) -> Path:
    """Create a sleek dark high-contrast anime/3D-style cinematic backdrop."""
    accent = hex_to_rgb(accent_hex)
    base = Image.new("RGB", (width, height), (7, 9, 18))
    draw = ImageDraw.Draw(base)

    # Vertical cinematic gradient (deep obsidian -> indigo -> dark charcoal)
    for y in range(height):
        t = y / max(1, height - 1)
        r = int(8 + 20 * (t**1.6))
        g = int(10 + 14 * t + accent[1] * 0.08 * math.sin(t * math.pi))
        b = int(20 + 38 * math.sin(t * math.pi * 0.9))
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # Radiant energy orb / eclipse glow (cel-shaded anime vibe)
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    cx, cy = width // 2, int(height * 0.36)
    max_r = int(min(width, height) * 0.38)
    for step in range(8, 0, -1):
        rad = int(max_r * (step / 8))
        alpha = int(18 + (9 - step) * 14)
        gdraw.ellipse(
            [cx - rad, cy - rad, cx + rad, cy + rad],
            fill=(accent[0], accent[1], accent[2], alpha),
        )
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(12, width // 28)))
    base = Image.alpha_composite(base.convert("RGBA"), glow).convert("RGB")
    draw = ImageDraw.Draw(base)

    # Sharp eclipse ring
    ring_r = int(min(width, height) * 0.22)
    draw.ellipse(
        [cx - ring_r, cy - ring_r, cx + ring_r, cy + ring_r],
        fill=(10, 12, 22),
        outline=accent,
        width=max(4, width // 180),
    )

    # Diagonal shonen speed lines
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    for i in range(28):
        angle = (i / 28.0) * 2 * math.pi
        r_in = ring_r * 1.15
        r_out = max(width, height) * 0.95
        x1 = cx + math.cos(angle) * r_in
        y1 = cy + math.sin(angle) * r_in
        x2 = cx + math.cos(angle) * r_out
        y2 = cy + math.sin(angle) * r_out
        alpha = 40 if i % 2 == 0 else 18
        odraw.line([(x1, y1), (x2, y2)], fill=(accent[0], accent[1], accent[2], alpha), width=2)
    base = Image.alpha_composite(base.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(base)

    # Minimal jagged citadel silhouette along the horizon
    horizon_y = int(height * 0.62)
    pts = [
        (0, height),
        (0, horizon_y + 60),
        (int(width * 0.18), horizon_y + 20),
        (int(width * 0.30), horizon_y - 30),
        (int(width * 0.42), horizon_y - 10),
        (int(width * 0.50), horizon_y - 150),
        (int(width * 0.58), horizon_y - 10),
        (int(width * 0.70), horizon_y - 45),
        (int(width * 0.82), horizon_y + 25),
        (width, horizon_y + 70),
        (width, height),
    ]
    draw.polygon(pts, fill=(6, 7, 14))

    # Crisp title overlay safely above caption area
    title_font = load_font(max(36, width // 15))
    sub_font = load_font(max(20, width // 30))

    tb = draw.textbbox((0, 0), title.upper(), font=title_font)
    tw = tb[2] - tb[0]
    tx = (width - tw) // 2
    ty = int(height * 0.68)
    draw.text((tx + 3, ty + 3), title.upper(), font=title_font, fill=(0, 0, 0))
    draw.text((tx, ty), title.upper(), font=title_font, fill=(245, 248, 255))

    sb = draw.textbbox((0, 0), subtitle.upper(), font=sub_font)
    sw = sb[2] - sb[0]
    sx = (width - sw) // 2
    sy = ty + int(height * 0.055)
    draw.text((sx, sy), subtitle.upper(), font=sub_font, fill=accent)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    base.save(out_path, format="PNG")
    return out_path


def find_background_asset(episode: dict[str, Any]) -> Path | None:
    for scene in episode.get("scenes", []):
        bg_name = scene.get("background_file")
        if bg_name:
            candidate = BACKGROUNDS_DIR / bg_name
            if candidate.exists():
                return candidate
    if BACKGROUNDS_DIR.exists():
        for item in sorted(BACKGROUNDS_DIR.iterdir()):
            if item.is_file() and item.suffix.lower() in (IMAGE_EXTS | VIDEO_EXTS):
                return item
    return None


def escape_srt_filter_path(srt_path: Path) -> str:
    """Escape SRT path safely for FFmpeg subtitles filter on Linux/macOS/Windows."""
    raw = str(srt_path.resolve()).replace("\\", "/")
    raw = raw.replace(":", "\\:")
    raw = raw.replace("'", "\\'")
    return raw


def build_hyperframes_html(
    episode: dict[str, Any],
    timings: list[dict[str, Any]],
    width: int,
    height: int,
    total_duration: float,
    out_html: Path,
) -> Path:
    """Generate a self-contained HyperFrames HTML animation composition."""
    fps = int(episode.get("fps", 30))
    scenes_html = []
    for i, sc in enumerate(timings):
        accent = sc.get("accent_color", "#00e676")
        title_card = sc.get("title_card", f"SCENE {i+1}")
        start = sc.get("start", 0.0)
        dur = max(0.5, sc.get("duration", 3.0))
        scenes_html.append(
            f"""
    <section class="scene" data-start="{start:.3f}" data-duration="{dur:.3f}"
      style="--accent: {accent};">
      <div class="orb"></div>
      <div class="speedlines"></div>
      <div class="title-wrap">
        <div class="kicker">SECRET WARS</div>
        <h1>{title_card}</h1>
      </div>
    </section>"""
        )

    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>{episode.get('title', 'Secret Wars')}</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {width}px; height: {height}px; overflow: hidden;
      background: #070912; font-family: system-ui, -apple-system, sans-serif; color: #f5f8ff;
    }}
    .stage {{
      position: relative; width: {width}px; height: {height}px; overflow: hidden;
      background: radial-gradient(circle at 50% 35%, #162038 0%, #070912 72%);
    }}
    .scene {{
      position: absolute; inset: 0; display: flex; flex-direction: column;
      align-items: center; justify-content: center;
      animation: pulseBg 6s ease-in-out infinite alternate;
    }}
    .orb {{
      position: absolute; top: 24%; width: {int(min(width, height) * 0.44)}px;
      height: {int(min(width, height) * 0.44)}px; border-radius: 50%;
      background: radial-gradient(circle, #0a0c16 55%, var(--accent) 100%);
      box-shadow: 0 0 90px var(--accent);
      animation: breathe 4s ease-in-out infinite alternate;
    }}
    .speedlines {{
      position: absolute; inset: -15%;
      background: repeating-conic-gradient(
        from 0deg, transparent 0deg 10deg, var(--accent) 10.2deg 10.6deg, transparent 10.8deg 20deg
      );
      opacity: 0.14;
      animation: spinSlow 24s linear infinite;
    }}
    .title-wrap {{
      position: relative; z-index: 2; margin-top: 34%;
      text-align: center; padding: 0 48px;
    }}
    .kicker {{
      font-size: {max(20, width // 36)}px; letter-spacing: 0.35em;
      color: var(--accent); font-weight: 700; margin-bottom: 14px;
    }}
    h1 {{
      font-size: {max(44, width // 14)}px; line-height: 1.08;
      text-transform: uppercase; letter-spacing: 0.04em;
      text-shadow: 0 6px 28px rgba(0,0,0,0.85);
    }}
    @keyframes breathe {{
      from {{ transform: scale(0.95); opacity: 0.85; }}
      to {{ transform: scale(1.06); opacity: 1; }}
    }}
    @keyframes spinSlow {{
      from {{ transform: rotate(0deg); }}
      to {{ transform: rotate(360deg); }}
    }}
    @keyframes pulseBg {{
      from {{ filter: contrast(1.04) brightness(0.96); }}
      to {{ filter: contrast(1.12) brightness(1.05); }}
    }}
  </style>
</head>
<body>
  <div class="stage" data-composition="true" data-duration="{total_duration:.3f}" data-fps="{fps}">
    {''.join(scenes_html)}
  </div>
</body>
</html>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(html, encoding="utf-8")
    return out_html


def render_with_hyperframes(
    episode: dict[str, Any],
    mp3_path: Path,
    srt_path: Path,
    out_mp4: Path,
    width: int,
    height: int,
    duration: float,
) -> bool:
    """Attempt to render via HyperFrames CLI, then mux audio + SRT with FFmpeg."""
    if shutil.which("npx") is None:
        print("[render_video] npx not found; falling back to FFmpeg renderer.")
        return False

    ep_id = episode["id"]
    timings_path = OUTPUT_DIR / f"{ep_id}_timings.json"
    timings = json.loads(timings_path.read_text(encoding="utf-8")) if timings_path.exists() else []
    hf_dir = OUTPUT_DIR / f"{ep_id}_hyperframes"
    html_path = build_hyperframes_html(episode, timings, width, height, duration, hf_dir / "index.html")
    raw_video = OUTPUT_DIR / f"{ep_id}_hf_raw.mp4"

    print(f"[render_video] Rendering HyperFrames composition: {html_path}")
    try:
        subprocess.run(
            ["npx", "--yes", "hyperframes", "render", "--output", str(raw_video)],
            cwd=str(hf_dir),
            check=True,
        )
    except Exception as exc:
        print(f"[render_video] HyperFrames render failed ({exc}); falling back to FFmpeg renderer.")
        return False

    sub_filter = ""
    if srt_path.exists() and srt_path.stat().st_size > 0:
        escaped_srt = escape_srt_filter_path(srt_path)
        sub_filter = (
            f"subtitles='{escaped_srt}':force_style="
            "'FontSize=16,Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
            "BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV=120'"
        )

    cmd = ["ffmpeg", "-y", "-i", str(raw_video), "-i", str(mp3_path)]
    if sub_filter:
        cmd += ["-vf", sub_filter]
    cmd += [
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "fast", "-crf", "22",
        "-c:a", "aac", "-b:a", "192k", "-shortest", str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    raw_video.unlink(missing_ok=True)
    return True


def render_with_ffmpeg(
    episode: dict[str, Any],
    mp3_path: Path,
    srt_path: Path,
    out_mp4: Path,
    width: int,
    height: int,
    duration: float,
) -> None:
    """Render MP4 using FFmpeg zoompan + Pillow fallback backdrop + burned-in SRT."""
    fps = int(episode.get("fps", 30))
    total_frames = max(1, int(math.ceil(duration * fps)))
    bg_asset = find_background_asset(episode)

    if bg_asset is None:
        first_scene = (episode.get("scenes") or [{}])[0]
        bg_asset = generate_procedural_anime_bg(
            OUTPUT_DIR / f"{episode['id']}_bg.png",
            width=width,
            height=height,
            title="SECRET WARS",
            subtitle=first_scene.get("title_card", "BATTLEWORLD RISES"),
            accent_hex=first_scene.get("accent_color", "#00e676"),
        )
        print(f"[render_video] Generated procedural anime backdrop: {bg_asset}")
    else:
        print(f"[render_video] Using background asset: {bg_asset}")

    filters: list[str] = []
    if bg_asset.suffix.lower() in IMAGE_EXTS:
        # Scale slightly up and apply smooth Ken Burns zoompan
        filters.append(f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase")
        filters.append(f"crop={width * 2}:{height * 2}")
        filters.append(
            f"zoompan=z='min(zoom+0.0005,1.12)':d={total_frames}:"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={width}x{height}:fps={fps}"
        )
        input_args = ["-loop", "1", "-i", str(bg_asset)]
    else:
        filters.append(f"scale={width}:{height}:force_original_aspect_ratio=increase")
        filters.append(f"crop={width}:{height}")
        filters.append(f"fps={fps}")
        input_args = ["-stream_loop", "-1", "-i", str(bg_asset)]

    if srt_path.exists() and srt_path.stat().st_size > 0:
        escaped_srt = escape_srt_filter_path(srt_path)
        margin_v = 130 if height > width else 55
        font_size = 18 if height > width else 20
        filters.append(
            f"subtitles='{escaped_srt}':force_style="
            f"'FontSize={font_size},Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
            f"BorderStyle=1,Outline=2,Shadow=1,Alignment=2,MarginV={margin_v}'"
        )

    vf = ",".join(filters)
    cmd = [
        "ffmpeg", "-y",
        *input_args,
        "-i", str(mp3_path),
        "-vf", vf,
        "-t", f"{duration:.3f}",
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "fast",
        "-crf", "22",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        str(out_mp4),
    ]
    print(f"[render_video] Running FFmpeg -> {out_mp4}")
    subprocess.run(cmd, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Render narrated MP4 with captions.")
    parser.add_argument("--episode", default="ep01", help="Episode ID inside episodes/")
    parser.add_argument(
        "--renderer",
        choices=["ffmpeg", "hyperframes"],
        default=None,
        help="Override renderer (default: manifest setting or 'ffmpeg').",
    )
    args = parser.parse_args()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    episode = load_episode(args.episode)
    ep_id = episode["id"]
    renderer = args.renderer or episode.get("renderer", "ffmpeg")
    width, height = get_resolution(episode.get("aspect_ratio", "9:16"))

    mp3_path = OUTPUT_DIR / f"{ep_id}.mp3"
    srt_path = OUTPUT_DIR / f"{ep_id}.srt"
    out_mp4 = OUTPUT_DIR / f"{ep_id}.mp4"

    if not mp3_path.exists():
        raise FileNotFoundError(f"Voiceover missing: {mp3_path}. Run generate_voice.py first.")

    duration = probe_duration(mp3_path)
    print(f"[render_video] Episode={ep_id} | {width}x{height} | Duration={duration:.2f}s | Renderer={renderer}")

    used_hf = False
    if renderer == "hyperframes":
        used_hf = render_with_hyperframes(episode, mp3_path, srt_path, out_mp4, width, height, duration)

    if not used_hf:
        render_with_ffmpeg(episode, mp3_path, srt_path, out_mp4, width, height, duration)

    print(f"[render_video] Done: {out_mp4}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
