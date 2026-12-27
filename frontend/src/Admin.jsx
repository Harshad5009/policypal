import { useEffect, useState } from "react";
import { api } from "./api.js";

export default function Admin({ onError }) {
  const [stats, setStats] = useState(null);
  useEffect(() => { api("/admin/stats").then(setStats).catch((x) => onError(x.message)); }, []);
  if (!stats) return <p>Loading…</p>;
  const evaluation = stats.evaluation;
  return (
    <div className="pane result">
      <h3>Usage</h3>
      <ul>
        <li>Users: {stats.users}</li><li>Policies: {stats.policies}</li><li>Questions: {stats.questions}</li>
        <li>Average latency: {stats.avg_latency_ms} ms</li><li>Marked wrong: {stats.thumbs_down}</li>
      </ul>
      <h3>Latest evaluation</h3>
      {!evaluation ? <p>Run: python -m eval.run_eval</p> : (
        <>
          <p>{evaluation.questions} questions, embeddings: {evaluation.mode}</p>
          <table>
            <thead><tr><th>Search</th><th>Recall@3</th><th>MRR</th></tr></thead>
            <tbody>{Object.entries(evaluation.retrieval).map(([mode, r]) => (
              <tr key={mode}><td>{mode}</td><td>{Math.round(r.recall_at_3 * 100)}%</td><td>{r.mrr}</td></tr>
            ))}</tbody>
          </table>
          {evaluation.answers && <ul>{Object.entries(evaluation.answers).map(([k, v]) => <li key={k}>{k.replaceAll("_", " ")}: {v}</li>)}</ul>}
        </>
      )}
    </div>
  );
}
