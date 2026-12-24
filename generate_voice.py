#!/usr/bin/env python3
"""Generate narration audio (MP3) and synchronized subtitles (SRT) from an episode JSON.

Primary engine: edge-tts (zero model download, fast on CPU runners).
Optional fallback: kokoro-onnx (requires local model files & kokoro-onnx installed).
Optional caption engine: whisper (uses openai-whisper to transcribe MP3 -> SRT).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
EPISODES_DIR = ROOT_DIR / "episodes"
OUTPUT_DIR = ROOT_DIR / "output"


def load_episode(episode_id: str) -> dict[str, Any]:
    path = EPISODES_DIR / f"{episode_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"Episode manifest not found: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def format_srt_timestamp(seconds: float) -> str:
    ms = int(round(max(0.0, seconds) * 1000))
    hours, rem = divmod(ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, millis = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def write_srt(entries: list[tuple[float, float, str]], out_path: Path) -> None:
    lines: list[str] = []
    for idx, (start, end, text) in enumerate(entries, start=1):
        clean_text = " ".join(text.strip().split())
        if not clean_text:
            continue
        lines.append(str(idx))
        lines.append(f"{format_srt_timestamp(start)} --> {format_srt_timestamp(end)}")
        lines.append(clean_text)
        lines.append("")
    out_path.write_text("\n".join(lines), encoding="utf-8")


async def synthesize_with_edge_tts(
    full_text: str, voice: str, mp3_path: Path, srt_path: Path, rate: str = "+0%"
) -> None:
    import edge_tts

    communicate = edge_tts.Communicate(text=full_text, voice=voice, rate=rate)
    submaker = edge_tts.SubMaker()

    with mp3_path.open("wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                submaker.feed(chunk)

    srt_content = submaker.get_srt() if hasattr(submaker, "get_srt") else ""
    if srt_content.strip():
        srt_path.write_text(srt_content, encoding="utf-8")
    else:
        # Fallback: single estimated block if edge-tts returned no boundary events
        duration = probe_audio_duration(mp3_path)
        write_srt([(0.0, duration, full_text)], srt_path)


def synthesize_with_kokoro_fallback(
    full_text: str, mp3_path: Path, srt_path: Path
) -> None:
    """Optional offline fallback using kokoro-onnx if installed and configured."""
    import soundfile as sf
    from kokoro_onnx import Kokoro

    model_path = os.getenv("KOKORO_MODEL_PATH", "models/kokoro-v1.0.onnx")
    voices_path = os.getenv("KOKORO_VOICES_PATH", "models/voices-v1.0.bin")
    kokoro_voice = os.getenv("KOKORO_VOICE", "am_adam")

    if not Path(model_path).exists() or not Path(voices_path).exists():
        raise FileNotFoundError(
            f"Kokoro model files missing ({model_path}, {voices_path}). "
            "Set KOKORO_MODEL_PATH and KOKORO_VOICES_PATH or use edge-tts."
        )

    kokoro = Kokoro(model_path, voices_path)
    samples, sample_rate = kokoro.create(full_text, voice=kokoro_voice, speed=1.0, lang="en-us")
    wav_path = mp3_path.with_suffix(".wav")
    sf.write(str(wav_path), samples, sample_rate)

    subprocess.run(
        ["ffmpeg", "-y", "-i", str(wav_path), "-c:a", "libmp3lame", "-q:a", "2", str(mp3_path)],
        check=True,
    )
    wav_path.unlink(missing_ok=True)
    duration = probe_audio_duration(mp3_path)
    write_srt([(0.0, duration, full_text)], srt_path)


def probe_audio_duration(audio_path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(audio_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(result.stdout.strip())


def generate_srt_with_whisper(mp3_path: Path, srt_path: Path, model_name: str = "base") -> None:
    """Use OpenAI Whisper to generate auto-captions (SRT) from synthesized audio."""
    import whisper

    model = whisper.load_model(model_name)
    result = model.transcribe(str(mp3_path), word_timestamps=False)
    entries: list[tuple[float, float, str]] = []
    for seg in result.get("segments", []):
        entries.append((float(seg["start"]), float(seg["end"]), str(seg["text"])))
    if not entries:
        raise RuntimeError("Whisper returned zero caption segments.")
    write_srt(entries, srt_path)


def build_scene_timing_manifest(episode: dict[str, Any], total_duration: float, out_path: Path) -> None:
    """Estimate per-scene start/end times proportionally by narration word count."""
    scenes = episode.get("scenes", [])
    counts = [max(1, len(s.get("narration", "").split())) for s in scenes]
    total_words = sum(counts)
    cursor = 0.0
    timings = []
    for scene, count in zip(scenes, counts):
        seg_dur = total_duration * (count / total_words)
        timings.append(
            {
                "id": scene.get("id", f"scene_{len(timings)+1:02d}"),
                "start": round(cursor, 3),
                "duration": round(seg_dur, 3),
                "end": round(cursor + seg_dur, 3),
                "narration": scene.get("narration", ""),
                "visual_prompt": scene.get("visual_prompt", ""),
                "background_file": scene.get("background_file", ""),
                "accent_color": scene.get("accent_color", "#00e676"),
                "title_card": scene.get("title_card", ""),
            }
        )
        cursor += seg_dur
    out_path.write_text(json.dumps(timings, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate MP3 voiceover + SRT captions.")
    parser.add_argument("--episode", default="ep01", help="Episode ID inside episodes/")
    parser.add_argument(
        "--caption-engine",
        choices=["edge", "whisper"],
        default=None,
        help="Override caption engine (default: manifest setting or 'edge').",
    )
    parser.add_argument(
        "--whisper-model",
        default="base",
        help="Whisper model size when --caption-engine whisper is used.",
    )
    parser.add_argument("--rate", default="+0%", help="edge-tts speaking rate, e.g. '+5%%'.")
    args = parser.parse_args()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    episode = load_episode(args.episode)
    ep_id = episode["id"]
    voice = episode.get("voice", "en-US-ChristopherNeural")
    caption_engine = args.caption_engine or episode.get("caption_engine", "edge")

    narrations = [s.get("narration", "").strip() for s in episode.get("scenes", []) if s.get("narration")]
    if not narrations:
        raise ValueError(f"No narration text found in episodes/{args.episode}.json")
    full_text = " ".join(narrations)

    mp3_path = OUTPUT_DIR / f"{ep_id}.mp3"
    srt_path = OUTPUT_DIR / f"{ep_id}.srt"
    timings_path = OUTPUT_DIR / f"{ep_id}_timings.json"

    print(f"[generate_voice] Episode={ep_id} | Voice={voice} | Captions={caption_engine}")
    try:
        asyncio.run(synthesize_with_edge_tts(full_text, voice, mp3_path, srt_path, rate=args.rate))
        print(f"[generate_voice] Generated via edge-tts: {mp3_path}")
    except Exception as exc:
        print(f"[generate_voice] edge-tts failed ({exc}); trying kokoro-onnx fallback...")
        synthesize_with_kokoro_fallback(full_text, mp3_path, srt_path)
        print(f"[generate_voice] Generated via kokoro-onnx: {mp3_path}")

    if caption_engine == "whisper":
        print(f"[generate_voice] Generating auto-captions via Whisper ({args.whisper_model})...")
        generate_srt_with_whisper(mp3_path, srt_path, model_name=args.whisper_model)

    duration = probe_audio_duration(mp3_path)
    build_scene_timing_manifest(episode, duration, timings_path)
    print(f"[generate_voice] Done. Audio duration={duration:.2f}s | SRT={srt_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
