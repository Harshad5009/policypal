import { useState } from "react";
import { api } from "./api.js";
import Citations from "./Citations.jsx";

function List({ title, items }) {
  if (!items.length) return null;
  return (<><h3>{title}</h3><ul>{items.map((x, i) => <li key={i}>{x}</li>)}</ul></>);
}

export default function Claim({ policyId, onOpen, onError }) {
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    const form = Object.fromEntries(new FormData(e.target));
    setBusy(true);
    try {
      setResult(await api("/claims/checklist", {
        json: { ...form, policy_id: policyId, discharge_date: form.discharge_date || null },
      }));
    } catch (x) { onError(x.message); }
    setBusy(false);
  }

  const wait = result?.waiting_period;
  return (
    <div className="pane">
      <form className="form" onSubmit={submit}>
        <label>What happened?<input name="description" required minLength={3} maxLength={500} placeholder="Cataract surgery for my left eye" /></label>
        <div className="row">
          <label>Policy start<input name="policy_start" type="date" required /></label>
          <label>Treatment date<input name="treatment_date" type="date" required /></label>
          <label>Discharge date<input name="discharge_date" type="date" /></label>
        </div>
        <button disabled={busy}>{busy ? "Checking…" : "Build checklist"}</button>
      </form>
      {result && (
        <div className="result">
          <List title="Warnings" items={result.warnings} />
          <List title="Waiting period" items={wait ? [`${wait.months} months, ends ${wait.ends}: ${wait.completed ? "completed" : "NOT completed"}`] : []} />
          <List title="Submit your claim by" items={result.deadline ? [`${result.deadline.date} (${result.deadline.days} days after discharge)`] : []} />
          <List title="Documents to collect" items={result.documents} />
          <List title="Still needed" items={result.missing_details} />
          <h3>Sources</h3>
          <Citations items={result.citations} onOpen={onOpen} />
        </div>
      )}
    </div>
  );
}
