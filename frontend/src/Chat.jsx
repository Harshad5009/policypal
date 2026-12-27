import { useEffect, useRef, useState } from "react";
import { api } from "./api.js";
import Citations from "./Citations.jsx";

const LABELS = { answered: "Found in your policy", not_found: "Not found", unverified: "Unverified: check with your insurer" };
const VOICES = { en: "en-IN", hi: "hi-IN", mr: "mr-IN" };
const Speech = window.SpeechRecognition || window.webkitSpeechRecognition;

export default function Chat({ policyId, lang, onOpen, onError }) {
  const [log, setLog] = useState([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef(null);
  useEffect(() => { end.current?.scrollIntoView({ block: "nearest" }); }, [log, busy]);

  async function ask(e) {
    e.preventDefault();
    const text = question.trim();
    setBusy(true); setQuestion("");
    setLog((l) => [...l, { me: text }]);
    try {
      const r = await api("/chat", { json: { policy_id: policyId, question: text, lang } });
      setLog((l) => [...l, r]);
      if (r.citations[0]) onOpen(r.citations[0]);
    } catch (x) { onError(x.message); }
    setBusy(false);
  }

  async function rate(message, rating) {
    try {
      await api(`/messages/${message.message_id}/rating`, { json: { rating } });
      setLog((l) => l.map((m) => (m === message ? { ...m, rating } : m)));
    } catch (x) { onError(x.message); }
  }

  function speak(text) {
    speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = VOICES[lang];
    speechSynthesis.speak(utterance);
  }

  function listen() {
    const rec = new Speech();
    rec.lang = VOICES[lang];
    rec.onresult = (e) => setQuestion(e.results[0][0].transcript);
    rec.onerror = () => onError("Could not hear you.");
    rec.start();
  }

  return (
    <>
      <div className="pane" aria-live="polite">
        {log.map((m, i) => m.me ? <div key={i} className="msg me">{m.me}</div> : (
          <div key={i} className="msg">
            <div className={`tag ${m.status}`}>{LABELS[m.status]}</div>
            <div>{m.answer}</div>
            <Citations items={m.citations} onOpen={onOpen} />
            <div className="rate">
              <button type="button" className={m.rating === 1 ? "on" : ""} onClick={() => rate(m, 1)}>Helpful</button>
              <button type="button" className={m.rating === -1 ? "on" : ""} onClick={() => rate(m, -1)}>Wrong</button>
              <button type="button" onClick={() => speak(m.answer)}>Read aloud</button>
            </div>
          </div>
        ))}
        {busy && <div className="msg">Reading your policy…</div>}
        <div ref={end} />
      </div>
      <form className="line" onSubmit={ask}>
        <input id="question" value={question} onChange={(e) => setQuestion(e.target.value)}
          placeholder="Is cataract surgery covered?" minLength={2} maxLength={500} required />
        {Speech && <button type="button" className="ghost" onClick={listen}>Mic</button>}
        <button id="send" disabled={busy}>Ask</button>
      </form>
    </>
  );
}
