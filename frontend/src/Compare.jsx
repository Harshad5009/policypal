import { useState } from "react";
import { api } from "./api.js";
import Citations from "./Citations.jsx";

export default function Compare({ policies, lang, onOpen, onError }) {
  const [result, setResult] = useState([]);
  const [busy, setBusy] = useState(false);
  if (policies.length < 2) return <p>Upload two policies to compare them.</p>;

  async function submit(e) {
    e.preventDefault();
    const form = new FormData(e.target);
    const policy_ids = [Number(form.get("a")), Number(form.get("b"))];
    if (policy_ids[0] === policy_ids[1]) return onError("Choose two different policies.");
    setBusy(true);
    try {
      setResult(await api("/compare", { json: { policy_ids, question: form.get("question"), lang } }));
    } catch (x) { onError(x.message); }
    setBusy(false);
  }

  return (
    <div className="pane">
      <form className="form" onSubmit={submit}>
        <div className="row">
          {["a", "b"].map((name, i) => (
            <select key={name} name={name} defaultValue={policies[i].id}>
              {policies.map((p) => <option key={p.id} value={p.id}>{p.filename}</option>)}
            </select>
          ))}
        </div>
        <input name="question" required minLength={2} maxLength={500} placeholder="What is the waiting period for cataract?" />
        <button disabled={busy}>{busy ? "Comparing…" : "Compare"}</button>
      </form>
      <div className="columns">
        {result.map((r) => (
          <div key={r.policy_id} className="msg">
            <strong>{r.filename}</strong>
            <div>{r.answer}</div>
            <Citations items={r.citations} onOpen={(c) => onOpen(c, r.policy_id)} />
          </div>
        ))}
      </div>
    </div>
  );
}
