import React, { useEffect, useRef, useState } from "react";
import { ArrowLeft, Scissors, Download, LoaderCircle, Music2, Video, Play, Pause, RotateCcw } from "lucide-react";

const bars = Array.from({ length: 100 }, (_, i) => 18 + ((i * 37 + i * i * 13) % 72));

function stamp(value) {
  if (!Number.isFinite(value)) return "00:00.0";
  const mins = Math.floor(value / 60);
  const secs = (value % 60).toFixed(1).padStart(4, "0");
  return `${String(mins).padStart(2, "0")}:${secs}`;
}
function parseStamp(value) {
  const parts = value.trim().split(":").map(Number);
  if (!parts.length || parts.some(n => !Number.isFinite(n) || n < 0)) return NaN;
  if (parts.length === 1) return parts[0];
  if (parts.length === 2) return parts[0] * 60 + parts[1];
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
  return NaN;
}

export default function MediaCutter({ mediaType, onBack }) {
  const [file, setFile] = useState(null);
  const [url, setUrl] = useState("");
  const [duration, setDuration] = useState(0);
  const [start, setStart] = useState(0);
  const [end, setEnd] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [job, setJob] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const mediaRef = useRef(null);
  const pollRef = useRef(null);
  const isVideo = mediaType === "mp4";

  useEffect(() => () => { clearInterval(pollRef.current); if (url) URL.revokeObjectURL(url); }, [url]);

  function chooseFile(picked) {
    if (!picked) return;
    if (url) URL.revokeObjectURL(url);
    setFile(picked); setUrl(URL.createObjectURL(picked));
    setDuration(0); setStart(0); setEnd(0); setJob(null); setError(""); setPlaying(false);
  }
  function loaded() {
    const d = mediaRef.current?.duration || 0;
    if (Number.isFinite(d) && d > 0) { setDuration(d); setEnd(d); }
  }
  function resetRange() { setStart(0); setEnd(duration); if (mediaRef.current) mediaRef.current.currentTime = 0; }
  function changeStart(v) { const n = Math.max(0, Math.min(Number(v), end - 0.1)); setStart(n); }
  function changeEnd(v) { const n = Math.min(duration, Math.max(Number(v), start + 0.1)); setEnd(n); }
  function seekToStart() { if (mediaRef.current) { mediaRef.current.currentTime = start; mediaRef.current.play(); setPlaying(true); } }

  async function cut() {
    if (!file || busy) return;
    if (!(end > start)) { setError("Choose a valid trim range."); return; }
    setError(""); setBusy(true); setJob({ percent: 2, message: "Uploading your file…" });
    const body = new FormData();
    body.append("file", file); body.append("media_type", mediaType);
    body.append("start", String(start)); body.append("end", String(end));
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
        } catch (e) { clearInterval(pollRef.current); setBusy(false); setError(e.message); }
      }, 1000);
    } catch (e) { setBusy(false); setError(e.message); }
  }

  const max = Math.max(duration, 1);
  return <main className="shell">
    <nav className="nav"><button className="back-button" onClick={onBack}><ArrowLeft size={16}/> All tools</button><div className="local"><span className="dot"/> LOCAL STUDIO</div></nav>
    <section className="hero tool-hero"><div className="eyebrow"><Scissors size={14}/> PRECISION MEDIA EDITOR</div><h1>{isVideo ? "MP4 Video" : "MP3 Audio"}<br/><span>Cutter.</span></h1><p className="sub">Trim your media visually. Set the exact start and end points, preview the selection, and save the cut.</p></section>
    <section className="workspace cutter-workspace">
      <div className="section-heading"><div><span className="step">01</span><h2>Open {mediaType.toUpperCase()} file</h2></div></div>
      <label className="cutter-file"><input type="file" accept={isVideo ? ".mp4,video/mp4" : ".mp3,audio/mpeg"} disabled={busy} onChange={e => chooseFile(e.target.files?.[0])}/><span className="cutter-file-icon">{isVideo ? <Video/> : <Music2/>}</span><strong>{file ? file.name : "Choose a file from your computer"}</strong><small>{file ? `${(file.size / 1024 / 1024).toFixed(1)} MB · Ready to trim` : (isVideo ? "MP4 video" : "MP3 audio")}</small></label>

      {file && <div className="editor-panel">
        <div className="editor-toolbar"><span><Scissors size={15}/> TRIM</span><button onClick={resetRange} disabled={busy}><RotateCcw size={14}/> Reset</button></div>
        {isVideo ? <video ref={mediaRef} className="cutter-preview" src={url} controls onLoadedMetadata={loaded} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onTimeUpdate={() => {if(mediaRef.current && mediaRef.current.currentTime >= end){mediaRef.current.pause();mediaRef.current.currentTime=start;setPlaying(false);}}}/> : <audio ref={mediaRef} className="cutter-audio" src={url} controls onLoadedMetadata={loaded} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onTimeUpdate={() => {if(mediaRef.current && mediaRef.current.currentTime >= end){mediaRef.current.pause();mediaRef.current.currentTime=start;setPlaying(false);}}}/>}
        <div className="wave-area">
          <div className="wave-name">{file.name}</div>
          <div className="wave-bars">{bars.map((h,i)=><span key={i} style={{height:`${h}%`}}/>)}</div>
          <div className="wave-times"><span>{stamp(start)}</span><span>{stamp(end)}</span></div>
        </div>
        <div className="range-controls">
          <label><span>START <b>{stamp(start)}</b></span><input type="range" min="0" max={max} step="0.1" value={Math.min(start,max)} onChange={e => changeStart(e.target.value)} disabled={!duration || busy}/></label>
          <label><span>END <b>{stamp(end)}</b></span><input type="range" min="0" max={max} step="0.1" value={Math.min(end,max)} onChange={e => changeEnd(e.target.value)} disabled={!duration || busy}/></label>
        </div>
        <div className="editor-actions"><button onClick={seekToStart} disabled={!duration || busy}><Play size={15}/> Preview selection</button><div>Selected: <strong>{stamp(Math.max(0,end-start))}</strong></div></div>
      </div>}
      <button className="separate" disabled={!file || !duration || busy} onClick={cut}>{busy ? <><LoaderCircle className="spin" size={18}/> Cutting your file…</> : <><Scissors size={18}/> Cut {mediaType.toUpperCase()}</>}</button>
      {job && <div className="progress-panel"><div className="progress-top"><div><span className="live-dot"/> LIVE CUTTING</div><strong>{job.percent || 0}%</strong></div><div className="progress-track"><div className="progress-fill" style={{width:`${Math.max(2,job.percent || 0)}%`}}/></div><h3>{job.message}</h3>{job.status === "complete" && <a className="download youtube-download" href={job.download}><Download size={17}/> Download trimmed {mediaType.toUpperCase()}</a>}</div>}
      {error && <div className="error">{error}</div>}
      <p className="legal-note">Use the sliders to select the section. MP3 is exported at 320 kbps; MP4 is re-encoded for a clean, compatible cut.</p>
    </section>
    <footer><div><span className="dot"/> Processed locally on your computer.</div><span>VOCALX · {mediaType.toUpperCase()} CUTTER</span></footer>
  </main>;
}
