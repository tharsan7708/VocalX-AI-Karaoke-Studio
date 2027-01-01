import React, { useEffect, useRef, useState } from "react";
import { ArrowLeft, Youtube, Download, LoaderCircle, Music2, Video, Link2 } from "lucide-react";

export default function YouTubeConverter({ onBack }) {
  const [url, setUrl] = useState("");
  const [format, setFormat] = useState("mp3");
  const [job, setJob] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pollRef = useRef(null);

  useEffect(() => () => clearInterval(pollRef.current), []);

  async function convert() {
    if (!url.trim() || busy) return;
    setError(""); setBusy(true); setJob({ percent: 1, message: "Starting conversion…" });
    try {
      const response = await fetch("/api/youtube/convert", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: url.trim(), format })
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Could not start conversion.");
      const id = data.job_id;
      pollRef.current = setInterval(async () => {
        try {
          const res = await fetch(`/api/youtube/status/${id}`);
          const current = await res.json();
          if (!res.ok) throw new Error(current.error || "Could not read conversion status.");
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
    <nav className="nav">
      <button className="back-button" onClick={onBack}><ArrowLeft size={16}/> All tools</button>
      <div className="local"><span className="dot"/> LOCAL STUDIO</div>
    </nav>
    <section className="hero tool-hero">
      <div className="eyebrow"><Youtube size={14}/> VIDEO & AUDIO UTILITY</div>
      <h1>YouTube<br/><span>Converter.</span></h1>
      <p className="sub">Convert a video you own or have permission to use into an MP3 audio file or MP4 video.</p>
    </section>
    <section className="workspace">
      <div className="section-heading"><div><span className="step">01</span><h2>Paste YouTube link</h2></div></div>
      <label className="url-field"><Link2 size={18}/><input value={url} onChange={e => setUrl(e.target.value)} placeholder="https://www.youtube.com/watch?v=..." disabled={busy}/></label>
      <div className="section-heading format-heading"><div><span className="step">02</span><h2>Choose output format</h2></div></div>
      <div className="format-cards">
        <button className={format === "mp3" ? "format-card selected" : "format-card"} onClick={() => setFormat("mp3")} disabled={busy}>
          <Music2 size={24}/><strong>MP3 Audio</strong><small>Audio only · 320 kbps</small>
        </button>
        <button className={format === "mp4" ? "format-card selected" : "format-card"} onClick={() => setFormat("mp4")} disabled={busy}>
          <Video size={24}/><strong>MP4 Video</strong><small>Video with audio · Best available</small>
        </button>
      </div>
      <button className="separate" disabled={!url.trim() || busy} onClick={convert}>
        {busy ? <><LoaderCircle className="spin" size={18}/> Converting…</> : <>Convert to {format.toUpperCase()}</>}
      </button>
      {job && <div className="progress-panel">
        <div className="progress-top"><div><span className="live-dot"/> LIVE CONVERSION</div><strong>{job.percent || 0}%</strong></div>
        <div className="progress-track"><div className="progress-fill" style={{width:`${Math.max(2,job.percent || 0)}%`}}/></div>
        <h3>{job.message}</h3>
        {job.status === "complete" && <a className="download youtube-download" href={job.download}><Download size={17}/> Download {format.toUpperCase()}</a>}
      </div>}
      {error && <div className="error">{error}</div>}
      <p className="legal-note">Use this feature only for videos you own or are authorized to download. Availability depends on the source video and its access restrictions.</p>
    </section>
    <footer><div> <span className="dot"/> Processed locally on your computer.</div><span>VOCALX · YOUTUBE CONVERTER</span></footer>
  </main>;
}
