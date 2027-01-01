import React, { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { AudioLines, Upload, Music2, Mic2, Download, LoaderCircle, Sparkles, ShieldCheck, Zap, CheckCircle2, AudioWaveform } from "lucide-react";
import "./style.css";

const steps = [
  { id: "preparing", title: "Preparing audio", detail: "Uploading and checking your track" },
  { id: "loading", title: "Loading AI model", detail: "Warming up the vocal separation engine" },
  { id: "separating", title: "Extracting vocals", detail: "Separating voice from the instrumental" },
  { id: "exporting", title: "Creating your tracks", detail: "Saving vocals and karaoke audio" }
];

function App() {
  const inputRef = useRef(null);
  const pollRef = useRef(null);
  const [file, setFile] = useState(null);
  const [quality, setQuality] = useState("fast");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");
  const [tracks, setTracks] = useState([]);
  const [dragging, setDragging] = useState(false);

  useEffect(() => () => clearInterval(pollRef.current), []);

  const chooseFile = (picked) => {
    if (!picked) return;
    clearInterval(pollRef.current);
    setFile(picked);
    setTracks([]);
    setStatus(null);
    setError("");
    setBusy(false);
  };

  async function separate() {
    if (!file || busy) return;
    setBusy(true); setError(""); setTracks([]);
    setStatus({ stage: "preparing", message: "Uploading your audio…", percent: 2 });
    const body = new FormData();
    body.append("file", file);
    body.append("quality", quality);
    try {
      const response = await fetch("/api/separate", { method: "POST", body });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Could not start separation.");
      const jobId = data.job_id;
      pollRef.current = setInterval(async () => {
        try {
          const statusResponse = await fetch(`/api/status/${jobId}`);
          const current = await statusResponse.json();
          if (!statusResponse.ok) throw new Error(current.error || "Could not read processing status.");
          setStatus(current);
          if (current.status === "complete") {
            clearInterval(pollRef.current);
            setTracks(current.tracks || []);
            setBusy(false);
          } else if (current.status === "error") {
            clearInterval(pollRef.current);
            setError(current.error || current.message || "Separation failed.");
            setBusy(false);
          }
        } catch (pollError) {
          clearInterval(pollRef.current);
          setError(pollError.message || "Lost connection to the local processing service.");
          setBusy(false);
        }
      }, 1200);
    } catch (e) {
      setError(e.message || "Could not connect to the local VocalX backend. Start the app using start_vocalx.bat.");
      setBusy(false);
    }
  }

  const activeIndex = Math.max(0, steps.findIndex(step => step.id === status?.stage));
  const percent = status?.percent ?? 0;

  return <main className="shell">
    <nav className="nav">
      <div className="brand"><div className="brand-icon"><AudioLines size={22}/></div><span>Vocal<span className="accent">X</span></span></div>
      <div className="local"><span className="dot"/> LOCAL STUDIO</div>
    </nav>
    <section className="hero">
      <div className="eyebrow"><Sparkles size={14}/> AI-POWERED AUDIO SEPARATION</div>
      <h1>Your music.<br/><span>Two clean layers.</span></h1>
      <p className="sub">Remove vocals, create karaoke tracks and isolate the voice from your favourite music — privately on your computer.</p>
    </section>

    <section className="workspace">
      <div className="section-heading"><div><span className="step">01</span><h2>Choose your audio</h2></div><span className="formats">MP3 · WAV · FLAC · M4A · AAC · OGG</span></div>
      <div className={`dropzone ${dragging ? "dragging" : ""} ${file ? "has-file" : ""}`}
        onDragOver={e => {e.preventDefault();setDragging(true);}}
        onDragLeave={() => setDragging(false)}
        onDrop={e => {e.preventDefault();setDragging(false);chooseFile(e.dataTransfer.files?.[0]);}}>
        <input ref={inputRef} type="file" accept=".mp3,.wav,.flac,.m4a,.aac,.ogg,audio/*" hidden onChange={e => chooseFile(e.target.files?.[0])}/>
        <div className="upload-icon"><Upload size={25}/></div>
        {file ? <><h3>{file.name}</h3><p>{(file.size / 1024 / 1024).toFixed(1)} MB · Ready to separate</p></> : <><h3>Drop your track here</h3><p>or browse files from your computer</p></>}
        <button className="browse" onClick={() => inputRef.current?.click()}>{file ? "Choose another file" : "Browse audio"}</button>
      </div>

      <div className="quality-row">
        <div><span className="quality-title">Processing mode</span><span className="quality-sub">Choose the balance you need</span></div>
        <div className="quality-options">
          <button className={quality === "fast" ? "quality active" : "quality"} onClick={() => setQuality("fast")} disabled={busy}><Zap size={15}/> Fast</button>
          <button className={quality === "quality" ? "quality active" : "quality"} onClick={() => setQuality("quality")} disabled={busy}><AudioWaveform size={15}/> High quality</button>
        </div>
      </div>

      <button className="separate" disabled={!file || busy} onClick={separate}>
        {busy ? <><LoaderCircle className="spin" size={18}/> Processing your track…</> : <><Sparkles size={18}/> Remove vocals & create karaoke</>}
      </button>

      {busy && <div className="progress-panel">
        <div className="progress-top"><div><span className="live-dot"/> LIVE PROCESSING</div><strong>{status?.stage === "separating" ? "AI WORKING" : `${percent}%`}</strong></div>
        <div className="progress-track"><div className={`progress-fill ${status?.stage === "separating" ? "indeterminate" : ""}`} style={{width: status?.stage === "separating" ? "42%" : `${Math.max(5, percent)}%`}}/></div>
        <h3>{status?.message || "Preparing your audio…"}</h3>
        <p className="progress-note">Keep VocalX open while your computer processes the song.</p>
        <div className="steps">{steps.map((step, index) => {
          const done = status?.stage === "complete" || index < activeIndex;
          const active = step.id === status?.stage;
          return <div className={`progress-step ${done ? "done" : ""} ${active ? "active" : ""}`} key={step.id}>
            <span className="step-icon">{done ? <CheckCircle2 size={16}/> : active ? <LoaderCircle className="spin" size={16}/> : <span>{index + 1}</span>}</span>
            <div><strong>{step.title}</strong><small>{step.detail}</small></div>
            {active && <em>In progress</em>}
          </div>;
        })}</div>
      </div>}

      {error && <div className="error">{error}</div>}
    </section>

    {tracks.length > 0 && <section className="results">
      <div className="section-heading"><div><span className="step">02</span><h2>Your separated tracks</h2></div><span className="done">SEPARATION COMPLETE</span></div>
      <div className="track-grid">{tracks.map((track, i) => <article className="track" key={track.id}>
        <div className={`track-icon ${i === 0 ? "violet" : "blue"}`}>{i === 0 ? <Mic2/> : <Music2/>}</div>
        <div className="track-info"><h3>{track.name}</h3><p>MP3 · 320 kbps · Ready to play</p></div>
        <audio controls preload="none" src={track.url}/>
        <a className="download" href={track.download}><Download size={17}/> Download MP3</a>
        <a className="download wav-download" href={track.wav_download}><Download size={17}/> Download WAV (lossless)</a>
      </article>)}</div>
    </section>}

    <footer><div><ShieldCheck size={16}/> Your audio stays on this computer.</div><span>VOCALX · AI KARAOKE STUDIO</span></footer>
  </main>;
}

createRoot(document.getElementById("root")).render(<App />);
