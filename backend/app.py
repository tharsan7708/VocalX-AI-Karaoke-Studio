from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from uuid import uuid4
import shutil
import subprocess
import sys

import imageio_ffmpeg

from flask import Flask, jsonify, request, send_file, abort
from flask_cors import CORS
from werkzeug.utils import secure_filename

BASE = Path(__file__).resolve().parent
UPLOADS = BASE / "uploads"
OUTPUTS = BASE / "outputs"
UPLOADS.mkdir(exist_ok=True)
OUTPUTS.mkdir(exist_ok=True)

ALLOWED = {".mp3", ".wav", ".flac", ".m4a", ".aac", ".ogg"}
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024 * 1024
CORS(app, resources={r"/api/*": {"origins": ["http://127.0.0.1:5173", "http://localhost:5173"]}})

executor = ThreadPoolExecutor(max_workers=1)
jobs = {}
jobs_lock = Lock()

def update_job(job_id, **values):
    with jobs_lock:
        if job_id in jobs:
            jobs[job_id].update(values)

def job_path(job_id):
    if not job_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in job_id):
        abort(404)
    path = (OUTPUTS / job_id).resolve()
    if path.parent != OUTPUTS.resolve():
        abort(404)
    return path

def process_audio(job_id, source, target, model):
    try:
        update_job(job_id, stage="loading", message="Loading the AI separation model…", percent=8)
        command = [
            sys.executable, "-m", "demucs",
            "--device", "cuda",
            "--two-stems=vocals",
            "-n", model,
            "--shifts", "0",
            "--overlap", "0.1",
            "--out", str(target),
            str(source)
        ]
        update_job(
            job_id,
            stage="separating",
            message="Extracting vocals and separating the instrumental…",
            percent=15
        )
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=60 * 60
        )
        if result.returncode != 0:
            message = (result.stderr or result.stdout or "Demucs could not process this audio.")[-3000:]
            update_job(job_id, status="error", stage="error", message=message, error=message)
            shutil.rmtree(target, ignore_errors=True)
            return

        update_job(job_id, stage="exporting", message="Creating and saving your audio tracks…", percent=92)
        candidates = list(target.glob(f"{model}/*"))
        if not candidates:
            raise RuntimeError("Separation finished but output files were not found.")
        stem_dir = candidates[0]
        vocals = stem_dir / "vocals.wav"
        instrumental = stem_dir / "no_vocals.wav"
        if not vocals.exists() or not instrumental.exists():
            raise RuntimeError("Demucs did not create both expected audio tracks.")

        # Keep the lossless WAV stems and create convenient 320 kbps MP3 copies.
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        mp3_tracks = [
            (vocals, stem_dir / "vocals.mp3"),
            (instrumental, stem_dir / "no_vocals.mp3"),
        ]
        for wav_path, mp3_path in mp3_tracks:
            conversion = subprocess.run(
                [
                    ffmpeg, "-y", "-i", str(wav_path),
                    "-codec:a", "libmp3lame", "-b:a", "320k",
                    "-id3v2_version", "3", str(mp3_path)
                ],
                capture_output=True,
                text=True,
                timeout=15 * 60
            )
            if conversion.returncode != 0 or not mp3_path.exists():
                detail = (conversion.stderr or conversion.stdout or "Unknown FFmpeg error.")[-2000:]
                raise RuntimeError(f"MP3 conversion failed: {detail}")

        update_job(
            job_id,
            status="complete",
            stage="complete",
            message="Your vocals and instrumental are ready!",
            percent=100,
            tracks=[
                {
                    "id": "vocals",
                    "name": "Vocals",
                    "url": f"/api/audio/{job_id}/vocals.mp3",
                    "download": f"/api/download/{job_id}/vocals.mp3",
                    "wav_url": f"/api/audio/{job_id}/vocals.wav",
                    "wav_download": f"/api/download/{job_id}/vocals.wav"
                },
                {
                    "id": "instrumental",
                    "name": "Instrumental",
                    "url": f"/api/audio/{job_id}/no_vocals.mp3",
                    "download": f"/api/download/{job_id}/no_vocals.mp3",
                    "wav_url": f"/api/audio/{job_id}/no_vocals.wav",
                    "wav_download": f"/api/download/{job_id}/no_vocals.wav"
                }
            ]
        )
    except subprocess.TimeoutExpired:
        shutil.rmtree(target, ignore_errors=True)
        update_job(job_id, status="error", stage="error", message="Processing took too long. Try a shorter audio file.", error="Processing timed out.")
    except Exception as exc:
        update_job(job_id, status="error", stage="error", message=str(exc), error=str(exc))
        shutil.rmtree(target, ignore_errors=True)
    finally:
        source.unlink(missing_ok=True)

@app.get("/api/health")
def health():
    return jsonify({"ok": True, "service": "VocalX local API"})

@app.post("/api/separate")
def separate():
    uploaded = request.files.get("file")
    if not uploaded or not uploaded.filename:
        return jsonify({"error": "Choose an audio file first."}), 400

    original_name = secure_filename(uploaded.filename)
    suffix = Path(original_name).suffix.lower()
    if suffix not in ALLOWED:
        return jsonify({"error": "Unsupported format. Use MP3, WAV, FLAC, M4A, AAC or OGG."}), 400

    quality = request.form.get("quality", "fast")
    model = "mdx_q" if quality == "fast" else "htdemucs"
    job_id = uuid4().hex
    source = UPLOADS / f"{job_id}{suffix}"
    target = OUTPUTS / job_id
    target.mkdir(parents=True, exist_ok=True)
    uploaded.save(source)

    with jobs_lock:
        jobs[job_id] = {
            "status": "processing",
            "stage": "preparing",
            "message": "Upload received. Preparing your audio…",
            "percent": 3,
            "source_name": original_name,
            "model": model
        }
    executor.submit(process_audio, job_id, source, target, model)
    return jsonify({"job_id": job_id, "status": "processing"}), 202

@app.get("/api/status/<job_id>")
def status(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job:
            abort(404)
        return jsonify(job)

@app.get("/api/audio/<job_id>/<filename>")
def audio(job_id, filename):
    if filename not in {"vocals.wav", "no_vocals.wav", "vocals.mp3", "no_vocals.mp3"}:
        abort(404)
    path = job_path(job_id) / ("mdx_q" if (job_id in jobs and jobs[job_id].get("model") == "mdx_q") else "htdemucs")
    matches = list(path.glob(f"*/{filename}"))
    if not matches:
        abort(404)
    mimetype = "audio/mpeg" if filename.endswith(".mp3") else "audio/wav"
    return send_file(matches[0], mimetype=mimetype, conditional=True)

@app.get("/api/download/<job_id>/<filename>")
def download(job_id, filename):
    if filename not in {"vocals.wav", "no_vocals.wav", "vocals.mp3", "no_vocals.mp3"}:
        abort(404)
    path = job_path(job_id) / ("mdx_q" if (job_id in jobs and jobs[job_id].get("model") == "mdx_q") else "htdemucs")
    matches = list(path.glob(f"*/{filename}"))
    if not matches:
        abort(404)
    return send_file(matches[0], as_attachment=True, download_name=filename)

@app.errorhandler(413)
def too_large(_):
    return jsonify({"error": "File is larger than the 200 MB limit."}), 413

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
