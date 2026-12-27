"""One place for all AI calls.

With GEMINI_API_KEY set, Gemini is used. Without it the app runs in OFFLINE DEMO mode:
word-hashing embeddings and extractive answers, so you can develop and test for free.
"""
import hashlib
import json
import logging
import os
import re
import time

import numpy as np

from . import config

DIM = 768
_client = None

STOPWORDS = set("a an and are as at be by can do does for from how i if in is it my of on or "
                "the this to what when which will with me we you your any there".split())


def online() -> bool:
    return bool(config.GEMINI_API_KEY)


def embedder_name() -> str:
    return config.EMBED_MODEL if online() else "offline-hash"


def _gemini():
    global _client
    if _client is None:
        from google import genai
        _client = genai.Client(api_key=config.GEMINI_API_KEY, http_options={"timeout": 60000})
    return _client


BUSY = {429, 500, 502, 503, 504}  # temporary errors worth retrying


def _retry(models: list[str], call):
    """Try each model up to 3 times, waiting longer each time Google says it is busy."""
    from google.genai import errors
    last = None
    for model in models:
        for attempt in range(3):
            try:
                return call(model)
            except errors.APIError as exc:
                last = exc
                logging.getLogger("policypal").warning("%s failed with %s", model, exc.code)
                if exc.code == 404:
                    break  # unknown model: try the next one
                if exc.code not in BUSY:
                    raise
                if attempt < 2:
                    time.sleep(2 ** (attempt + 1))
    raise last


def words(text: str) -> list[str]:
    found = re.findall(r"[a-z0-9]+", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in found if w not in STOPWORDS]


def _hash_embed(text: str) -> np.ndarray:
    vec = np.zeros(DIM, dtype=np.float32)
    for word in words(text):
        vec[int(hashlib.md5(word.encode()).hexdigest(), 16) % DIM] += 1.0
    return vec


def embed(texts: list[str], task: str = "RETRIEVAL_DOCUMENT") -> np.ndarray:
    """Return one unit-length vector per text."""
    if online():
        from google.genai import types
        rows = []
        for start in range(0, len(texts), 50):
            # no backup model here: vectors from different embedding models cannot be mixed
            result = _retry([config.EMBED_MODEL], lambda model: _gemini().models.embed_content(
                model=model,
                contents=texts[start:start + 50],
                config=types.EmbedContentConfig(task_type=task, output_dimensionality=DIM),
            ))
            rows.extend(e.values for e in result.embeddings)
        matrix = np.array(rows, dtype=np.float32)
    else:
        matrix = np.stack([_hash_embed(t) for t in texts])
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.where(norms == 0, 1, norms)


def generate_json(system: str, prompt: str) -> dict:
    from google.genai import types
    models = list(dict.fromkeys([config.CHAT_MODEL, os.getenv("FALLBACK_MODEL", "gemini-3.5-flash-lite")]))
    response = _retry(models, lambda model: _gemini().models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system, temperature=0.1, response_mime_type="application/json"),
    ))
    usage = response.usage_metadata
    if usage:
        logging.getLogger("policypal").info("tokens=%s", usage.total_token_count)
    data = json.loads(response.text)
    if not isinstance(data, dict):
        raise ValueError("The model did not return a JSON object.")
    return data
