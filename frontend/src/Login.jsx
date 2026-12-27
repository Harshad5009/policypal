import { api, setToken } from "./api.js";

export default function Login({ onError }) {
  async function submit(e) {
    e.preventDefault();
    const action = e.nativeEvent.submitter.value;
    const { email, password } = Object.fromEntries(new FormData(e.target));
    try {
      const data = await api(`/auth/${action}`, { json: { email, password } });
      setToken(data.token);
      location.reload();
    } catch (x) { onError(x.message); }
  }
  return (
    <section id="auth">
      <div className="hero">
        <h1>Know what your policy covers <em>before you claim</em></h1>
        <p>Upload your policy, ask in plain words, and check every answer on the page it came from.</p>
      </div>
      <form id="authForm" className="card" onSubmit={submit}>
        <label>Email<input name="email" type="email" required autoComplete="email" /></label>
        <label>Password (8+ characters)<input name="password" type="password" minLength={8} required autoComplete="current-password" /></label>
        <button value="login">Log in</button>
        <button value="register" className="ghost">Create account</button>
      </form>
    </section>
  );
}
