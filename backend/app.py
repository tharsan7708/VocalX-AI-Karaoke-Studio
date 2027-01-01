from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from uuid import uuid4
import re
import shutil
import subprocess
import sys
from yt_dlp import YoutubeDL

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

def process_audio(job_id, source, target, model, source_name):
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
        total_passes = 4 if model == "mdx_q" else 1
        completed_passes = 0
        output_tail = ""
        process = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=0
        )
        current_line = ""
        while True:
            char = process.stdout.read(1)
            if char == "":
                break
            if char in "\\r\\n":
                output_tail = (output_tail + current_line + "\\n")[-6000:]
                match = re.search(r"(\\d{1,3})%", current_line)
                if match:
                    pass_percent = min(100, int(match.group(1)))
                    if pass_percent >= 100:
                        completed_passes = min(total_passes, completed_passes + 1)
                    fraction = (completed_passes if pass_percent >= 100 else completed_passes + pass_percent / 100) / total_passes
                    overall = min(88, 15 + int(fraction * 73))
                    update_job(job_id, stage="separating", percent=overall,
                               message=f"Extracting vocals and instrumental… {overall}%")
                current_line = ""
            else:
                current_line += char
                if len(current_line) > 12000:
                    current_line = current_line[-6000:]
        if current_line:
            output_tail = (output_tail + current_line)[-6000:]
        return_code = process.wait()
        if return_code != 0:
            message = (output_tail or "Demucs could not process this audio.")[-3000:]
            update_job(job_id, status="error", stage="error", message=message, error=message)
            shutil.rmtree(target, ignore_errors=True)
            return

        update_job(job_id, stage="exporting", message="Creating and saving your audio tracks…", percent=92)
        candidates = list(target.glob(f"{model}/*"))
        if not candidates:
            raise RuntimeError("Separation finished but output files were not found.")
        stem_dir = candidates[0]
        vocals_raw = stem_dir / "vocals.wav"
        instrumental_raw = stem_dir / "no_vocals.wav"
        if not vocals_raw.exists() or not instrumental_raw.exists():
            raise RuntimeError("Demucs did not create both expected audio tracks.")

        words = Path(source_name).stem.replace("_", " ").split()
        prefix = secure_filename("_".join(words[:4])) or "VocalX_Track"
        vocals = stem_dir / f"{prefix}_Vocals.wav"
        instrumental = stem_dir / f"{prefix}_Instrumental.wav"
        vocals_raw.replace(vocals)
        instrumental_raw.replace(instrumental)

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        vocals_mp3 = stem_dir / f"{prefix}_Vocals.mp3"
        instrumental_mp3 = stem_dir / f"{prefix}_Instrumental.mp3"
        mp3_tracks = [(vocals, vocals_mp3), (instrumental, instrumental_mp3)]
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
                    "url": f"/api/audio/{job_id}/{vocals_mp3.name}",
                    "download": f"/api/download/{job_id}/{vocals_mp3.name}",
                    "wav_url": f"/api/audio/{job_id}/{vocals.name}",
                    "wav_download": f"/api/download/{job_id}/{vocals.name}"
                },
                {
                    "id": "instrumental",
                    "name": "Instrumental",
                    "url": f"/api/audio/{job_id}/{instrumental_mp3.name}",
                    "download": f"/api/download/{job_id}/{instrumental_mp3.name}",
                    "wav_url": f"/api/audio/{job_id}/{instrumental.name}",
                    "wav_download": f"/api/download/{job_id}/{instrumental.name}"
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
    executor.submit(process_audio, job_id, source, target, model, original_name)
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
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,180}[.](?:wav|mp3)", filename):
        abort(404)
    path = job_path(job_id) / ("mdx_q" if (job_id in jobs and jobs[job_id].get("model") == "mdx_q") else "htdemucs")
    matches = list(path.glob(f"*/{filename}"))
    if not matches:
        abort(404)
    mimetype = "audio/mpeg" if filename.endswith(".mp3") else "audio/wav"
    return send_file(matches[0], mimetype=mimetype, conditional=True)

@app.get("/api/download/<job_id>/<filename>")
def download(job_id, filename):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,180}[.](?:wav|mp3)", filename):
        abort(404)
    path = job_path(job_id) / ("mdx_q" if (job_id in jobs and jobs[job_id].get("model") == "mdx_q") else "htdemucs")
    matches = list(path.glob(f"*/{filename}"))
    if not matches:
        abort(404)
    return send_file(matches[0], as_attachment=True, download_name=filename)

@app.errorhandler(413)
def too_large(_):
    return jsonify({"error": "File is larger than the 200 MB limit."}), 413


YOUTUBE_OUTPUTS = OUTPUTS / "youtube"
YOUTUBE_OUTPUTS.mkdir(exist_ok=True)

def process_youtube(job_id, url, output_format):
    folder = YOUTUBE_OUTPUTS / job_id
    folder.mkdir(parents=True, exist_ok=True)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

    def progress_hook(data):
        state = data.get("status")
        if state == "downloading":
            total = data.get("total_bytes") or data.get("total_bytes_estimate")
            downloaded = data.get("downloaded_bytes", 0)
            pct = min(95, int(downloaded * 95 / total)) if total else 5
            update_job(job_id, stage="downloading", percent=pct,
                       message=f"Downloading media… {pct}%")
        elif state == "finished":
            update_job(job_id, stage="processing", percent=96,
                       message="Finalizing your file…")

    options = {
        "outtmpl": str(folder / "%(title).150B.%(ext)s"),
        "ffmpeg_location": ffmpeg,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [progress_hook],
        "restrictfilenames": True,
    }
    if output_format == "mp3":
        options.update({
            "format": "bestaudio/best",
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "320",
            }],
        })
    else:
        options.update({
            "format": "bestvideo*+bestaudio/best",
            "merge_output_format": "mp4",
        })
    try:
        update_job(job_id, stage="downloading", percent=2,
                   message="Connecting to the video source…")
        with YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=True)
            title = info.get("title", "VocalX_download")
        matches = list(folder.glob("*.mp3" if output_format == "mp3" else "*.mp4"))
        if not matches:
            raise RuntimeError("The converter did not produce the requested file. The video may not provide a compatible format.")
        output = matches[0]
        update_job(job_id, status="complete", stage="complete", percent=100,
                   message="Your file is ready!",
                   file_name=output.name, title=title,
                   download=f"/api/youtube/download/{job_id}")
    except Exception as exc:
        update_job(job_id, status="error", stage="error",
                   message=str(exc)[-1800:], error=str(exc)[-1800:])

@app.post("/api/youtube/convert")
def youtube_convert():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    output_format = (data.get("format") or "mp3").lower()
    from urllib.parse import urlparse
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or host not in {
        "youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be", "www.youtu.be"
    }:
        return jsonify({"error": "Enter a valid YouTube video URL."}), 400
    if output_format not in {"mp3", "mp4"}:
        return jsonify({"error": "Choose MP3 or MP4."}), 400
    job_id = uuid4().hex
    with jobs_lock:
        jobs[job_id] = {"status": "processing", "stage": "preparing",
                        "percent": 1, "message": "Preparing your YouTube link…",
                        "format": output_format}
    executor.submit(process_youtube, job_id, url, output_format)
    return jsonify({"job_id": job_id, "status": "processing"}), 202

@app.get("/api/youtube/status/<job_id>")
def youtube_status(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job or "format" not in job:
            abort(404)
        return jsonify(job)

@app.get("/api/youtube/download/<job_id>")
def youtube_download(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job or job.get("status") != "complete" or "file_name" not in job:
            abort(404)
        filename = job["file_name"]
    folder = (YOUTUBE_OUTPUTS / job_id).resolve()
    if folder.parent != YOUTUBE_OUTPUTS.resolve():
        abort(404)
    path = (folder / filename).resolve()
    if path.parent != folder or not path.is_file():
        abort(404)
    return send_file(path, as_attachment=True, download_name=filename)



CUTTER_OUTPUTS = OUTPUTS / "cutters"
CUTTER_OUTPUTS.mkdir(exist_ok=True)

def process_cut(job_id, source, output, start, end, media_type):
    try:
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        duration = end - start
        update_job(job_id, stage="cutting", percent=10, message="Preparing your selected section…")
        command = [ffmpeg, "-y", "-ss", str(start), "-i", str(source), "-t", str(duration)]
        if media_type == "mp3":
            command += ["-vn", "-codec:a", "libmp3lame", "-b:a", "320k"]
        else:
            command += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
        command += [str(output)]
        update_job(job_id, percent=25, message="Cutting and encoding your selected section…")
        result = subprocess.run(command, capture_output=True, text=True, timeout=60 * 60)
        if result.returncode != 0 or not output.is_file():
            detail = (result.stderr or result.stdout or "FFmpeg could not cut this file.")[-1800:]
            raise RuntimeError(detail)
        update_job(job_id, status="complete", stage="complete", percent=100,
                   message="Your trimmed file is ready!", file_name=output.name,
                   download=f"/api/cut/download/{job_id}")
    except subprocess.TimeoutExpired:
        update_job(job_id, status="error", stage="error",
                   message="Cutting took too long. Try a shorter section.", error="Processing timed out.")
    except Exception as exc:
        update_job(job_id, status="error", stage="error", message=str(exc)[-1800:], error=str(exc)[-1800:])
    finally:
        source.unlink(missing_ok=True)

@app.post("/api/cut")
def create_cut():
    uploaded = request.files.get("file")
    media_type = (request.form.get("media_type") or "").lower()
    if not uploaded or not uploaded.filename:
        return jsonify({"error": "Choose a file first."}), 400
    if media_type not in {"mp3", "mp4"}:
        return jsonify({"error": "Choose MP3 Cutter or MP4 Cutter."}), 400
    suffix = Path(secure_filename(uploaded.filename)).suffix.lower()
    if suffix != "." + media_type:
        return jsonify({"error": f"Please upload a .{media_type} file."}), 400
    try:
        start = float(request.form.get("start", "0"))
        end = float(request.form.get("end", "0"))
    except ValueError:
        return jsonify({"error": "Enter valid start and end times in seconds."}), 400
    if start < 0 or end <= start or end > 24 * 60 * 60:
        return jsonify({"error": "End time must be greater than start time (maximum 24 hours)."}), 400
    job_id = uuid4().hex
    folder = CUTTER_OUTPUTS / job_id
    folder.mkdir(parents=True, exist_ok=True)
    source = folder / f"source{suffix}"
    output = folder / f"VocalX_Cut.{media_type}"
    uploaded.save(source)
    with jobs_lock:
        jobs[job_id] = {"status": "processing", "stage": "preparing", "percent": 2,
                        "message": "Upload received. Preparing your cut…", "format": media_type}
    executor.submit(process_cut, job_id, source, output, start, end, media_type)
    return jsonify({"job_id": job_id, "status": "processing"}), 202

@app.get("/api/cut/status/<job_id>")
def cut_status(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job or job.get("format") not in {"mp3", "mp4"}:
            abort(404)
        return jsonify(job)

@app.get("/api/cut/download/<job_id>")
def cut_download(job_id):
    with jobs_lock:
        job = jobs.get(job_id)
        if not job or job.get("status") != "complete" or "file_name" not in job:
            abort(404)
        filename = job["file_name"]
    folder = (CUTTER_OUTPUTS / job_id).resolve()
    if folder.parent != CUTTER_OUTPUTS.resolve():
        abort(404)
    path = (folder / filename).resolve()
    if path.parent != folder or not path.is_file():
        abort(404)
    return send_file(path, as_attachment=True, download_name=filename)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
