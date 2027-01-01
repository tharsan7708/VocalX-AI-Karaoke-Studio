import React, { useEffect, useRef, useState } from "react";
import { ArrowLeft, Scissors, Upload, Download, LoaderCircle, Music2, Video } from "lucide-react";

function toSeconds(value) {
  const parts = value.trim().split(":").map(Number);
  if (!parts.length || parts.some(n => !Number.isFinite(n) || n < 0)) return NaN;
  if (parts.length === 1) return parts[0];
  if (parts.length === 2) return parts[0] * 60 + parts[1];
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
  return NaN;
}

export default function MediaCutter({ mediaType, onBack }) {
  const [file, setFile] = useState(null);
  const [start, setStart] = useState("00:00");
  const [end, setEnd] = useState("00:30");
  const [job, setJob] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pollRef = useRef(null);
  const isVideo = mediaType === "mp4";
  useEffect(() => () => clearInterval(pollRef.current), []);

  async function cut() {
    const from = toSeconds(start), to = toSeconds(end);
    if (!file || busy) return;
    if (!Number.isFinite(from) || !Number.isFinite(to) || to <= from) {
      setError("Enter valid times. End time must be later than start time."); return;
    }
    setError(""); setBusy(true); setJob({ percent: 2, message: "Uploading your file…" });
    const body = new FormData();
    body.append("file", file); body.append("media_type", mediaType);
    body.append("start", String(from)); body.append("end", String(to));
    try {
      const response = await fetch("/api/cut", { method: "POST", body });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Could not start cutting.");
      const id = data.job_id;
      pollRef.current = setInterval(async () => {
        try {
          const res = await fetch(`/api/cut/status/${id}`);
          const current = await res.json();
          if (!res.ok) throw new Error(current.error || "Could not read cutting status.");
          setJob(current);
          if (current.status === "complete" || current.status === "error") {
            clearInterval(pollRef.current); setBusy(false);
            if (current.status === "error") setError(current.error || current.message);
          }
        } catch (e) {
          clearInterval(pollRef.current); setBusy(false); setError(e.message);
        }
      }, 1000);
    } catch (e) { setBusy(false); setError(e.message); }
  }

  return <main className="shell">
    <nav className="nav"><button className="back-button" onClick={onBack}><ArrowLeft size={16}/> All tools</button><div className="local"><span className="dot"/> LOCAL STUDIO</div></nav>
    <section className="hero tool-hero">
      <div className="eyebrow"><Scissors size={14}/> PRECISION MEDIA EDITOR</div>
      <h1>{isVideo ? "MP4 Video" : "MP3 Audio"}<br/><span>Cutter.</span></h1>
      <p className="sub">Select the start and end points to trim a section from your {isVideo ? "video" : "audio"} file. Your original file stays unchanged.</p>
    </section>
    <section className="workspace">
      <div className="section-heading"><div><span className="step">01</span><h2>Choose your {isVideo ? "MP4" : "MP3"} file</h2></div></div>
      <label className="cutter-file"><input type="file" accept={isVideo ? ".mp4,video/mp4" : ".mp3,audio/mpeg"} disabled={busy} onChange={e => {setFile(e.target.files?.[0] || null);setJob(null);setError("");}}/><span className="cutter-file-icon">{isVideo ? <Video/> : <Music2/>}</span><strong>{file ? file.name : "Browse or drop a file here"}</strong><small>{file ? (file.size / 1024 / 1024).toFixed(1) + " MB · Ready to trim" : (isVideo ? "MP4 video files only" : "MP3 audio files only")}</small></label>
      <div className="section-heading format-heading"><div><span className="step">02</span><h2>Set cutting range</h2></div></div>
      <div className="cutter-time-grid">
        <label className="cutter-time"><span>START TIME</span><input value={start} onChange={e => setStart(e.target.value)} placeholder="00:00" disabled={busy}/><small>MM:SS or HH:MM:SS</small></label>
        <label className="cutter-time"><span>END TIME</span><input value={end} onChange={e => setEnd(e.target.value)} placeholder="01:30" disabled={busy}/><small>MM:SS or HH:MM:SS</small></label>
      </div>
      <button className="separate" disabled={!file || busy} onClick={cut}>{busy ? <><LoaderCircle className="spin" size={18}/> Cutting your file…</> : <><Scissors size={18}/> Cut {mediaType.toUpperCase()}</>}</button>
      {job && <div className="progress-panel"><div className="progress-top"><div><span className="live-dot"/> LIVE CUTTING</div><strong>{job.percent || 0}%</strong></div><div className="progress-track"><div className="progress-fill" style={{width:`${Math.max(2,job.percent || 0)}%`}}/></div><h3>{job.message}</h3>{job.status === "complete" && <a className="download youtube-download" href={job.download}><Download size={17}/> Download trimmed {mediaType.toUpperCase()}</a>}</div>}
      {error && <div className="error">{error}</div>}
      <p className="legal-note">Time format: 00:45 means 45 seconds; 01:20 means 1 minute 20 seconds. The selected section is re-encoded for a clean cut.</p>
    </section>
    <footer><div> <span className="dot"/> Processed locally on your computer.</div><span>VOCALX · {mediaType.toUpperCase()} CUTTER</span></footer>
  </main>;
}
