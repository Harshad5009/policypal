"""Checks your key, models, database and OCR before you run the app."""
import shutil

from app import config, db, llm


def check(name, action):
    try:
        print(f"OK    {name}: {action()}")
        return True
    except Exception as exc:
        print(f"FAIL  {name}: {exc}")
        return False


def main():
    ok = check("database", lambda: db.init() or ("PostgreSQL" if db.is_postgres() else "SQLite"))
    if not llm.online():
        print("WARN  GEMINI_API_KEY is empty: the app will run in offline mode")
    else:
        ok &= check(f"embedding model {config.EMBED_MODEL}",
                    lambda: f"{len(llm.embed(['test'])[0])} dimensions")
        ok &= check(f"chat model {config.CHAT_MODEL}",
                    lambda: llm.generate_json("Reply in JSON.", 'Return {"ok": true}'))
    print("OK    OCR: Tesseract found" if shutil.which("tesseract")
          else "WARN  Tesseract not installed: scanned PDFs will not work (Docker includes it)")
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
