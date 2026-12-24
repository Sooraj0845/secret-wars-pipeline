# Secret Wars — Automated Anime / 3D YouTube Pipeline

Zero-investment, end-to-end automated pipeline that turns JSON episode manifests into narrated **Anime / 3D-style** videos (Shorts `9:16` or Landscape `16:9`) with burned-in captions and auto-uploads them to YouTube via **GitHub Actions**.

## Stack
- **Voiceover:** `edge-tts` (primary, zero model download, fast on CPU) + optional `kokoro-onnx` fallback
- **Animation / Video:** **FFmpeg** (`zoompan` + Pillow procedural anime backdrop, default) or **HyperFrames** (`heygen-com/hyperframes` HTML-to-MP4 motion renderer)
- **Auto Captions:** `edge-tts` synchronized SRT (default) or **OpenAI Whisper** (`--caption-engine whisper`)
- **Publishing:** **YouTube Data API v3** inside GitHub Actions (resumable upload, defaults to `private`)

## Directory Layout
```text
├── .github/workflows/pipeline.yml   # GitHub Actions CI/CD workflow
├── assets/backgrounds/              # Optional custom anime/3D images or video loops
├── episodes/ep01.json               # Secret Wars episode manifest
├── output/                          # Generated MP3, SRT, MP4 (gitignored)
├── scripts/
│   ├── generate_voice.py            # edge-tts / kokoro-onnx + Whisper SRT
│   ├── render_video.py              # FFmpeg / HyperFrames video renderer
│   ├── get_refresh_token.py         # One-time local OAuth helper
│   ├── upload_youtube.py            # YouTube Data API v3 uploader
│   └── run_pipeline.py              # End-to-end CLI orchestrator
├── requirements.txt
└── .gitignore
```

## Quick Local Test (no upload)
```bash
pip install -r requirements.txt
python scripts/run_pipeline.py --episode ep01 --skip-upload
```
Optional flags:
- `--renderer hyperframes` (requires Node.js 22+ and internet for `npx hyperframes`)
- `--caption-engine whisper` (requires `pip install openai-whisper`)

## 3 Manual Steps to Go Live
1. **Generate YouTube OAuth Refresh Token:**
   In Google Cloud Console, enable **YouTube Data API v3**, create an **OAuth 2.0 Desktop App** client, download the JSON as `client_secret.json` in the repo root, and run:
   ```bash
   python scripts/get_refresh_token.py
   ```
   Copy the printed `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, and `YOUTUBE_REFRESH_TOKEN`.
2. **Add GitHub Repository Secrets:**
   Push this repo to GitHub, then open **Settings → Secrets and variables → Actions → New repository secret** and add:
   - `YOUTUBE_CLIENT_ID`
   - `YOUTUBE_CLIENT_SECRET`
   - `YOUTUBE_REFRESH_TOKEN`
3. **Trigger the Workflow:**
   Open the **Actions** tab → **Secret Wars YouTube Pipeline** → **Run workflow**. Choose `episode` (default `ep01`), `renderer` (`ffmpeg` or `hyperframes`), `caption_engine` (`edge` or `whisper`), and `skip_upload` (`true` for dry run, `false` to upload as `private`).
