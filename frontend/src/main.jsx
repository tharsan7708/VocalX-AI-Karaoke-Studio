import React, { useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { AudioLines, Upload, Music2, Mic2, Download, LoaderCircle, Sparkles, ShieldCheck } from "lucide-react";
import "./style.css";

function App() {
  const inputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [tracks, setTracks] = useState([]);
  const [dragging, setDragging] = useState(false);

  const chooseFile = (picked) => {
    if (!picked) return;
    setFile(picked);
    setTracks([]);
    setError("");
  };

  async function separate() {
    if (!file || busy) return;
    setBusy(true); setError(""); setTracks([]);
    const body = new FormData();
    body.append("file", file);
    try {
      const response = await fetch("/api/separate", { method: "POST", body });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Separation failed.");
      setTracks(data.tracks);
    } catch (e) {
      setError(e.message || "Could not connect to the local VocalX backend. Start the app using start_vocalx.bat.");
    } finally { setBusy(false); }
  }

  return <main className="shell">
    <nav className="nav">
      <div className="brand"><div className="brand-icon"><AudioLines size={22}/></div><span>Vocal<span className="accent">X</span></span></div>
      <div className="local"><span className="dot"/> LOCAL STUDIO</div>
    </nav>
    <section className="hero">
      <div className="eyebrow"><Sparkles size={14}/> AI-POWERED AUDIO SEPARATION</div>
      <h1>Your music.<br/><span>Two clean layers.</span></h1>
      <p className="sub">Separate vocals and instrumentals from your favourite tracks. Create your own karaoke experience, right on your computer.</p>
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
      <button className="separate" disabled={!file || busy} onClick={separate}>
        {busy ? <><LoaderCircle className="spin" size={18}/> Separating audio…</> : <><Sparkles size={18}/> Separate vocals & instrumental</>}
      </button>
      {busy && <p className="processing">AI separation can take a few minutes depending on your track and computer.</p>}
      {error && <div className="error">{error}</div>}
    </section>

    {tracks.length > 0 && <section className="results">
      <div className="section-heading"><div><span className="step">02</span><h2>Your separated tracks</h2></div><span className="done">SEPARATION COMPLETE</span></div>
      <div className="track-grid">{tracks.map((track, i) => <article className="track" key={track.id}>
        <div className={`track-icon ${i === 0 ? "violet" : "blue"}`}>{i === 0 ? <Mic2/> : <Music2/>}</div>
        <div className="track-info"><h3>{track.name}</h3><p>WAV audio · Ready to play</p></div>
        <audio controls preload="none" src={track.url}/>
        <a className="download" href={track.download}><Download size={17}/> Download WAV</a>
      </article>)}</div>
    </section>}

    <footer><div><ShieldCheck size={16}/> Your audio stays on this computer.</div><span>VOCALX · AI KARAOKE STUDIO</span></footer>
  </main>;
}

createRoot(document.getElementById("root")).render(<App />);
