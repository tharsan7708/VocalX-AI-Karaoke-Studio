from pathlib import Path
from uuid import uuid4
import shutil
import subprocess
import sys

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

def job_path(job_id):
    if not job_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in job_id):
        abort(404)
    path = (OUTPUTS / job_id).resolve()
    if path.parent != OUTPUTS.resolve():
        abort(404)
    return path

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

    job_id = uuid4().hex
    source = UPLOADS / f"{job_id}{suffix}"
    target = OUTPUTS / job_id
    target.mkdir(parents=True, exist_ok=True)
    uploaded.save(source)

    command = [
        sys.executable, "-m", "demucs",
        "--two-stems=vocals", "-n", "htdemucs",
        "--out", str(target), str(source)
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=60 * 60)
        if result.returncode != 0:
            message = (result.stderr or result.stdout or "Demucs could not process this audio.")[-2500:]
            shutil.rmtree(target, ignore_errors=True)
            return jsonify({"error": message}), 500

        candidates = list(target.glob("htdemucs/*"))
        if not candidates:
            return jsonify({"error": "Separation finished but output files were not found."}), 500
        stem_dir = candidates[0]
        vocals = stem_dir / "vocals.wav"
        instrumental = stem_dir / "no_vocals.wav"
        if not vocals.exists() or not instrumental.exists():
            return jsonify({"error": "Demucs did not create both expected stems."}), 500

        return jsonify({
            "job_id": job_id,
            "source_name": original_name,
            "tracks": [
                {"id": "vocals", "name": "Vocals", "url": f"/api/audio/{job_id}/vocals.wav", "download": f"/api/download/{job_id}/vocals.wav"},
                {"id": "instrumental", "name": "Instrumental", "url": f"/api/audio/{job_id}/no_vocals.wav", "download": f"/api/download/{job_id}/no_vocals.wav"}
            ]
        })
    except subprocess.TimeoutExpired:
        shutil.rmtree(target, ignore_errors=True)
        return jsonify({"error": "Processing took too long. Try a shorter audio file."}), 500
    finally:
        source.unlink(missing_ok=True)

@app.get("/api/audio/<job_id>/<filename>")
def audio(job_id, filename):
    if filename not in {"vocals.wav", "no_vocals.wav"}:
        abort(404)
    path = job_path(job_id) / "htdemucs"
    matches = list(path.glob(f"*/{filename}"))
    if not matches:
        abort(404)
    return send_file(matches[0], mimetype="audio/wav", conditional=True)

@app.get("/api/download/<job_id>/<filename>")
def download(job_id, filename):
    if filename not in {"vocals.wav", "no_vocals.wav"}:
        abort(404)
    path = job_path(job_id) / "htdemucs"
    matches = list(path.glob(f"*/{filename}"))
    if not matches:
        abort(404)
    return send_file(matches[0], as_attachment=True, download_name=filename)

@app.errorhandler(413)
def too_large(_):
    return jsonify({"error": "File is larger than the 200 MB limit."}), 413

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
