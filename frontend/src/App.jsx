import { useCallback, useEffect, useState } from "react";
import { api, getToken, signOut } from "./api.js";
import Admin from "./Admin.jsx";
import Chat from "./Chat.jsx";
import Claim from "./Claim.jsx";
import Compare from "./Compare.jsx";
import Login from "./Login.jsx";

export default function App() {
  const [me, setMe] = useState(null);
  const [mode, setMode] = useState("");
  const [policies, setPolicies] = useState([]);
  const [chosen, setChosen] = useState(null);
  const [tab, setTab] = useState("Ask");
  const [lang, setLang] = useState("en");
  const [page, setPage] = useState("");
  const [toast, setToast] = useState("");

  const ready = policies.filter((p) => p.status === "ready");
  const policyId = ready.some((p) => p.id === chosen) ? chosen : ready[0]?.id ?? null;
  const processing = policies.some((p) => p.status === "processing");
  const load = useCallback(() => api("/policies").then(setPolicies).catch((x) => setToast(x.message)), []);

  useEffect(() => {
    api("/health").then((h) => setMode(h.mode)).catch((x) => setToast(x.message));
    if (getToken()) api("/me").then(setMe).then(load).catch((x) => setToast(x.message));
  }, [load]);
  useEffect(() => {
    if (!processing) return;
    const timer = setInterval(load, 1500);
    return () => clearInterval(timer);
  }, [processing, load]);
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(""), 4000);
    return () => clearTimeout(timer);
  }, [toast]);
  useEffect(() => { setPage(""); }, [policyId]);

  async function openPage(cite, id = policyId) {
    try {
      const blob = await api(`/policies/${id}/pages/${cite.page}?quote=${encodeURIComponent(cite.quote)}`);
      setPage((old) => { if (old) URL.revokeObjectURL(old); return URL.createObjectURL(blob); });
    } catch (x) { setToast(x.message); }
  }

  async function upload(e) {
    const file = e.target.files[0];
    e.target.value = "";
    if (!file) return;
    const body = new FormData();
    body.append("file", file);
    try {
      const created = await api("/policies", { method: "POST", body });
      setChosen(created.id);
      await load();
    } catch (x) { setToast(x.message); }
  }

  async function remove(e, policy) {
    e.stopPropagation();
    if (!confirm(`Delete ${policy.filename}?`)) return;
    await api(`/policies/${policy.id}`, { method: "DELETE" }).catch((x) => setToast(x.message));
    load();
  }

  const tabs = ["Ask", "Claim checklist", "Compare", ...(me?.is_admin ? ["Admin"] : [])];
  const props = { policyId, lang, onOpen: openPage, onError: setToast };

  return (
    <>
      <header>
        <div className="logo">POLICY<em>PAL</em></div>
        {mode === "offline" && <div id="mode">Offline mode: add GEMINI_API_KEY for AI answers</div>}
        {me && <>
          <select aria-label="Answer language" value={lang} onChange={(e) => setLang(e.target.value)}>
            <option value="en">English</option><option value="hi">हिन्दी</option><option value="mr">मराठी</option>
          </select>
          <button id="logout" className="ghost" onClick={signOut}>Log out</button>
        </>}
      </header>

      {!me ? (!getToken() && <Login onError={setToast} />) : (
        <main>
          <aside className="card">
            <h2>Policies</h2>
            <label className="upload">Upload PDF<input id="file" type="file" accept="application/pdf" hidden onChange={upload} /></label>
            <ul id="policies">
              {policies.map((p) => (
                <li key={p.id} className={p.id === policyId ? "on" : ""} title={p.error || p.filename}
                  onClick={() => p.status === "ready" && setChosen(p.id)}>
                  <span>{p.filename}</span>
                  {p.status !== "ready" && <span className={`status ${p.status}`}>{p.status}</span>}
                  <button title="Delete policy" onClick={(e) => remove(e, p)}>✕</button>
                </li>
              ))}
            </ul>
          </aside>

          <section className="card work">
            <nav>{tabs.map((t) => <button key={t} className={t === tab ? "on" : ""} onClick={() => setTab(t)}>{t}</button>)}</nav>
            {tab === "Admin" ? <Admin onError={setToast} />
              : !policyId ? <p>Upload a policy to begin.</p>
              : tab === "Ask" ? <Chat key={policyId} {...props} />
              : tab === "Claim checklist" ? <Claim key={policyId} {...props} />
              : <Compare policies={ready} {...props} />}
          </section>

          <section className="card viewer">
            <h2>Source page</h2>
            {page ? <img id="page" src={page} alt="Cited policy page" /> : <p id="hint">Click a page reference to see the highlighted text.</p>}
          </section>
        </main>
      )}
      {toast && <div id="toast" role="alert" style={{ display: "block" }}>{toast}</div>}
    </>
  );
}
