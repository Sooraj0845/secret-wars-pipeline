# Anime / 3D Backgrounds

Drop custom images (`.png`, `.jpg`, `.jpeg`, `.webp`) or short video loops (`.mp4`, `.mov`, `.webm`) in this folder.

## How scenes match files
In `episodes/<id>.json`, each scene can specify:
```json
"background_file": "doom_throne.png"
```
If the file is missing—or if the folder is empty—`scripts/render_video.py` automatically generates a high-contrast dark cinematic anime/3D placeholder frame sized to `1080x1920` (9:16 Shorts) or `1920x1080` (16:9 landscape) and animates it with FFmpeg `zoompan` (or HyperFrames HTML animation).

## Recommended specs
- **Shorts (9:16):** `1080x1920` PNG/JPG/MP4
- **Landscape (16:9):** `1920x1080` PNG/JPG/MP4
- **Safe zone:** Keep focal subjects slightly above the lower third so burned-in captions stay legible.
