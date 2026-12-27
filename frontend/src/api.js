export const getToken = () => sessionStorage.getItem("token") || "";
export const setToken = (token) => sessionStorage.setItem("token", token);
export function signOut() {
  sessionStorage.removeItem("token");
  location.reload();
}

export async function api(path, options = {}) {
  const headers = getToken() ? { Authorization: `Bearer ${getToken()}` } : {};
  const init = { ...options, headers };
  if (options.json) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(options.json);
    init.method = options.method || "POST";
  }
  const res = await fetch("/api" + path, init);
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    if (res.status === 401 && getToken()) signOut();
    throw new Error(typeof data.detail === "string" ? data.detail : "Please check the form values.");
  }
  if (res.status === 204) return null;
  return res.headers.get("content-type").includes("json") ? res.json() : res.blob();
}
