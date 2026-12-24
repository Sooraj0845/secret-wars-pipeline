#!/usr/bin/env python3
"""End-to-end orchestrator: voiceover -> render -> (optional) YouTube upload."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent


def run_step(args: list[str]) -> None:
    print(f"\n>>> Running: {' '.join(args)}")
    subprocess.run(args, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run full Secret Wars video pipeline.")
    parser.add_argument("--episode", default="ep01", help="Episode ID inside episodes/")
    parser.add_argument("--skip-upload", action="store_true", help="Skip YouTube upload step.")
    parser.add_argument(
        "--renderer",
        choices=["ffmpeg", "hyperframes"],
        default=None,
        help="Optional video renderer override (default from episode JSON).",
    )
    parser.add_argument(
        "--caption-engine",
        choices=["edge", "whisper"],
        default=None,
        help="Optional caption engine override (default from episode JSON).",
    )
    args = parser.parse_args()

    py = sys.executable

    voice_cmd = [py, str(SCRIPTS_DIR / "generate_voice.py"), "--episode", args.episode]
    if args.caption_engine:
        voice_cmd += ["--caption-engine", args.caption_engine]
    run_step(voice_cmd)

    render_cmd = [py, str(SCRIPTS_DIR / "render_video.py"), "--episode", args.episode]
    if args.renderer:
        render_cmd += ["--renderer", args.renderer]
    run_step(render_cmd)

    if args.skip_upload:
        print("\n>>> Skipping YouTube upload (--skip-upload set).")
    else:
        run_step([py, str(SCRIPTS_DIR / "upload_youtube.py"), "--episode", args.episode])

    print("\n>>> Pipeline completed successfully.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
