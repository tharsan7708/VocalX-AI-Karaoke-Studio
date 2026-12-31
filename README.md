# VocalX – AI Karaoke Studio

A private, local-first karaoke tool that separates a song into **Vocals** and **Instrumental** stems using Demucs.

## Requirements
- Windows 10/11
- Python 3.11 (recommended)
- Node.js 20+
- FFmpeg installed and available on PATH

## Setup
1. Install Python 3.11, Node.js and FFmpeg.
2. Open this repository folder in File Explorer.
3. Double-click `start_vocalx.bat`.

The first run creates a Python virtual environment, installs the backend packages and frontend dependencies, then starts the local app. The first separation may download the Demucs model weights; later runs use the cached model.

If automatic setup fails, run these commands from the repository folder:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
cd frontend
npm install
npm run dev
```

In a second terminal, from the repository root:

```powershell
.venv\Scripts\python.exe backend/app.py
```

Open http://127.0.0.1:5173.

## Supported uploads
MP3, WAV, FLAC, M4A, AAC and OGG. Maximum upload size is 200 MB.

## Privacy
The web interface and API bind to localhost. Audio is processed on your computer. Uploaded source files are removed after processing; generated WAV stems remain in `backend/outputs` until you delete them. No cloud account or public deployment is required.

## Output
- `vocals.wav`
- `no_vocals.wav` (instrumental)

VocalX is a local utility, not a hosted service.
