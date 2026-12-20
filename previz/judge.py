"""Ask a local vision model (Ollama) yes/no questions about one or two images.

Same approach as imgbench's judge: structured output with the observation
before the answer, temperature 0, and "no" when the model can't confirm.
"""
import base64
import io
import json
import os
import urllib.request

from PIL import Image

OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
if not OLLAMA.startswith("http"):
    OLLAMA = "http://" + OLLAMA
MODEL = "qwen3-vl:8b"
SYSTEM = ("You check AI-generated images and video frames for continuity errors. Look carefully and "
          "answer strictly. If you can't confirm that the statement holds, answer no.")
SCHEMA = {"type": "object", "properties": {
    "observation": {"type": "string"}, "answer": {"type": "string", "enum": ["yes", "no"]}},
    "required": ["observation", "answer"]}


def b64(img, max_side=896):
    im = (img if isinstance(img, Image.Image) else Image.open(img)).convert("RGB")
    im.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode()


def ask(images, question, model=MODEL):
    body = {"model": model, "stream": False, "format": SCHEMA, "options": {"temperature": 0, "num_ctx": 8192},
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "images": [b64(i) for i in images], "content": question}]}
    req = urllib.request.Request(OLLAMA + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        msg = json.loads(r.read())["message"]["content"]
    try:
        out = json.loads(msg)
    except ValueError:
        out = {"observation": msg[:300], "answer": "no"}
    return {"question": question, "answer": out.get("answer", "no"), "observation": out.get("observation", "")}
