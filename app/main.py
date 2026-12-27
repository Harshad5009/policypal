"""HTTP API and static web app."""
import json
import logging
import time
import uuid
from collections import defaultdict, deque
from datetime import date
from typing import Literal
from pathlib import Path

import pymupdf
from fastapi import BackgroundTasks, Depends, FastAPI, File, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import agent, auth, config, db, ingest, llm, rag

log = logging.getLogger("policypal")
db.init()
app = FastAPI(title="PolicyPal", version="1.0")
STATIC = config.ROOT / "static"
_hits: dict[str, deque] = defaultdict(deque)


def rate_limit(key: str, limit: int, seconds: int = 60) -> None:
    now, hits = time.time(), _hits[key]
    while hits and now - hits[0] > seconds:
        hits.popleft()
    if len(hits) >= limit:
        raise HTTPException(429, "Too many requests. Please wait a minute.")
    hits.append(now)


class Credentials(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=120)
    password: str = Field(min_length=8, max_length=72)


class Question(BaseModel):
    policy_id: int
    question: str = Field(min_length=2, max_length=500)
    lang: Literal["en", "hi", "mr"] = "en"


class Compare(BaseModel):
    policy_ids: list[int] = Field(min_length=2, max_length=2)
    question: str = Field(min_length=2, max_length=500)
    lang: Literal["en", "hi", "mr"] = "en"


class Claim(BaseModel):
    policy_id: int
    description: str = Field(min_length=3, max_length=500)
    policy_start: date
    treatment_date: date
    discharge_date: date | None = None


class Rating(BaseModel):
    rating: int = Field(ge=-1, le=1)


def owned_policy(policy_id: int, user: dict) -> dict:
    """Every policy request goes through here, so users cannot reach each other's files."""
    with db.connect() as con:
        row = con.execute("SELECT * FROM policies WHERE id=? AND user_id=?",
                          (policy_id, user["id"])).fetchone()
    if row is None:
        raise HTTPException(404, "Policy not found.")
    if row["status"] != "ready":
        raise HTTPException(409, "This policy is not ready yet.")
    if row["embedder"] != llm.embedder_name():
        raise HTTPException(409, "The AI mode changed since this upload. Delete and upload it again.")
    return dict(row)


def ai(call):
    """Turn model or network failures into a clear message instead of a crash."""
    try:
        return call()
    except HTTPException:
        raise
    except Exception:
        log.exception("AI call failed")
        raise HTTPException(502, "The AI service failed. Check your API key, model name and limits.")


@app.get("/api/health")
def health():
    return {"ok": True, "mode": "gemini" if llm.online() else "offline"}


@app.post("/api/auth/register")
def register(body: Credentials):
    email = body.email.lower()
    rate_limit(f"register:{email}", 5)
    with db.connect() as con:
        if con.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise HTTPException(409, "This email is already registered.")
        user_id = con.execute("INSERT INTO users(email, password_hash) VALUES (?,?) RETURNING id",
                              (email, auth.hash_password(body.password))).fetchone()["id"]
    return {"token": auth.make_token(user_id)}


@app.post("/api/auth/login")
def login(body: Credentials):
    email = body.email.lower()
    rate_limit(f"login:{email}", 10)
    with db.connect() as con:
        row = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if row is None or not auth.check_password(body.password, row["password_hash"]):
        raise HTTPException(401, "Wrong email or password.")
    return {"token": auth.make_token(row["id"])}


@app.get("/api/me")
def me(user=Depends(auth.current_user)):
    return user


@app.post("/api/policies", status_code=202)
def upload(tasks: BackgroundTasks, file: UploadFile = File(...), user=Depends(auth.current_user)):
    rate_limit(f"upload:{user['id']}", 5)
    data = file.file.read(config.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(413, f"File is larger than {config.MAX_UPLOAD_MB} MB.")
    if not data.startswith(b"%PDF"):
        raise HTTPException(400, "Please upload a PDF file.")
    path = config.UPLOAD_DIR / f"{uuid.uuid4().hex}.pdf"  # never trust the uploaded name as a path
    path.write_bytes(data)
    name = Path(file.filename or "policy.pdf").name[:120]
    policy_id = ingest.create(user["id"], name, str(path))
    tasks.add_task(process_upload, policy_id, str(path))
    return {"id": policy_id, "status": "processing"}


def process_upload(policy_id: int, path: str) -> None:
    try:
        ingest.process(policy_id, path)
    except Exception as exc:
        log.exception("Processing failed")
        message = str(exc) if isinstance(exc, ingest.IngestError) else \
            "Processing failed. Check your API key, model name and limits."
        with db.connect() as con:
            con.execute("UPDATE policies SET status='failed', error=? WHERE id=?", (message, policy_id))
        Path(path).unlink(missing_ok=True)


@app.get("/api/policies")
def policies(user=Depends(auth.current_user)):
    with db.connect() as con:
        rows = con.execute("SELECT id, filename, pages, status, error FROM policies WHERE user_id=? ORDER BY id DESC",
                           (user["id"],)).fetchall()
    return [dict(r) for r in rows]


@app.delete("/api/policies/{policy_id}", status_code=204)
def delete_policy(policy_id: int, user=Depends(auth.current_user)):
    with db.connect() as con:
        row = con.execute("SELECT path FROM policies WHERE id=? AND user_id=?",
                          (policy_id, user["id"])).fetchone()
        if row is None:
            raise HTTPException(404, "Policy not found.")
        con.execute("DELETE FROM chunks WHERE policy_id=?", (policy_id,))
        con.execute("DELETE FROM policies WHERE id=?", (policy_id,))
    Path(row["path"]).unlink(missing_ok=True)


@app.get("/api/policies/{policy_id}/pages/{number}")
def page_image(policy_id: int, number: int, quote: str = "", user=Depends(auth.current_user)):
    """Render one page as an image and highlight the cited words."""
    policy = owned_policy(policy_id, user)
    if not 1 <= number <= policy["pages"]:
        raise HTTPException(404, "No such page.")
    with pymupdf.open(policy["path"]) as doc:
        page = doc[number - 1]
        words = quote[:600].split()
        # search in short pieces so a quote that wraps across lines still highlights
        for i in range(0, len(words), 5):
            for rect in page.search_for(" ".join(words[i:i + 5])):
                page.add_highlight_annot(rect)
        png = page.get_pixmap(dpi=110).tobytes("png")
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, no-store"})


@app.post("/api/chat")
def chat(body: Question, user=Depends(auth.current_user)):
    rate_limit(f"chat:{user['id']}", 20)
    owned_policy(body.policy_id, user)
    with db.connect() as con:
        history = [dict(r) for r in con.execute(
            "SELECT role, content FROM messages WHERE policy_id=? ORDER BY id DESC LIMIT 6",
            (body.policy_id,)).fetchall()][::-1]
    started = time.time()
    result = ai(lambda: rag.answer(body.policy_id, body.question, history, body.lang))
    latency = int((time.time() - started) * 1000)
    with db.connect() as con:
        con.execute("INSERT INTO messages(policy_id, role, content) VALUES (?, 'user', ?)",
                    (body.policy_id, body.question))
        message_id = con.execute(
            "INSERT INTO messages(policy_id, role, content, latency_ms) "
            "VALUES (?, 'assistant', ?, ?) RETURNING id",
            (body.policy_id, result["answer"], latency)).fetchone()["id"]
    log.info(json.dumps({"event": "chat", "status": result["status"], "ms": latency}))
    return {**result, "message_id": message_id, "latency_ms": latency}


@app.post("/api/compare")
def compare(body: Compare, user=Depends(auth.current_user)):
    """Ask the same question of two policies, side by side."""
    rate_limit(f"chat:{user['id']}", 20)
    names = [owned_policy(i, user)["filename"] for i in body.policy_ids]
    return [{"policy_id": i, "filename": n,
             **ai(lambda i=i: rag.answer(i, body.question, [], body.lang))}
            for i, n in zip(body.policy_ids, names)]


@app.post("/api/messages/{message_id}/rating", status_code=204)
def rate(message_id: int, body: Rating, user=Depends(auth.current_user)):
    with db.connect() as con:
        con.execute("UPDATE messages SET rating=? WHERE id=? AND policy_id IN "
                    "(SELECT id FROM policies WHERE user_id=?)", (body.rating, message_id, user["id"]))


@app.post("/api/claims/checklist")
def claim(body: Claim, user=Depends(auth.current_user)):
    rate_limit(f"claim:{user['id']}", 10)
    owned_policy(body.policy_id, user)
    return ai(lambda: agent.checklist(**body.model_dump()))


@app.get("/api/admin/stats")
def stats(user=Depends(auth.current_user)):
    if not user["is_admin"]:
        raise HTTPException(403, "Admins only.")
    with db.connect() as con:
        def one(sql):
            return int(con.execute(sql).fetchone()["n"])
        data = {"users": one("SELECT COUNT(*) AS n FROM users"),
                "policies": one("SELECT COUNT(*) AS n FROM policies"),
                "questions": one("SELECT COUNT(*) AS n FROM messages WHERE role='user'"),
                "avg_latency_ms": one("SELECT COALESCE(ROUND(AVG(latency_ms)),0) AS n FROM messages"),
                "thumbs_down": one("SELECT COUNT(*) AS n FROM messages WHERE rating=-1")}
    results = config.DATA_DIR / "eval_results.json"
    data["evaluation"] = json.loads(results.read_text()) if results.exists() else None
    return data


app.mount("/assets", StaticFiles(directory=STATIC / "assets", check_dir=False), name="assets")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")
