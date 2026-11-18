
import os
import re
import unicodedata
from pathlib import Path

from flask import Flask, request, jsonify
from flask_cors import CORS


# ============================================================
# VDF Games Support
# Backend: Flask + Render + dokumentace
# ============================================================

app = Flask(__name__)
CORS(app)

app.config["MAX_CONTENT_LENGTH"] = 32 * 1024

BASE_DIR = Path(__file__).resolve().parent
DOCUMENTATION_PATH = BASE_DIR / "doc" / "podpora.md"


# ============================================================
# 1. NAČTENÍ DOKUMENTACE
# ============================================================

def load_documentation():
    try:
        content = DOCUMENTATION_PATH.read_text(encoding="utf-8")
        app.logger.info("Documentation loaded.")
        return content
    except (FileNotFoundError, OSError):
        app.logger.exception("Documentation could not be loaded.")
        return None


DOCUMENTATION = load_documentation()


# ============================================================
# 2. ROZDĚLENÍ DOKUMENTACE NA SEKCE
# ============================================================

def get_sections(documentation):
    sections = []
    current_title = None
    current_lines = []

    for line in documentation.splitlines():

        if line.startswith("## "):

            if current_title:
                sections.append({
                    "title": current_title,
                    "content": "\n".join(current_lines)
                })

            current_title = line[3:].strip()
            current_lines = [line]

        elif current_title:
            current_lines.append(line)

    if current_title:
        sections.append({
            "title": current_title,
            "content": "\n".join(current_lines)
        })

    return sections


SECTIONS = get_sections(DOCUMENTATION) if DOCUMENTATION else []


# ============================================================
# 3. VYHLEDÁVÁNÍ KLÍČOVÝCH SLOV
# ============================================================

STOP_WORDS = {
    "a", "ale", "ano", "asi", "by", "bych", "co", "do",
    "jak", "jako", "je", "jsem", "jsme", "jsou", "mi",
    "mne", "na", "ne", "nebo", "o", "po", "pro", "se",
    "si", "s", "to", "u", "v", "ve", "z", "ze"
}


def tokenize(text):
    text = unicodedata.normalize("NFD", text.lower())

    text = "".join(
        char for char in text
        if unicodedata.category(char) != "Mn"
    )

    words = set(re.findall(r"[a-z0-9]+", text))

    return words - STOP_WORDS


def find_answer(message):

    query_words = tokenize(message)

    if not query_words:
        return None

    results = []

    for section in SECTIONS:

        title_words = tokenize(section["title"])
        content_words = tokenize(section["content"])

        title_matches = query_words & title_words
        content_matches = query_words & content_words

        score = (
            len(title_matches) * 3
            + len(content_matches)
        )

        if score > 0:
            results.append((score, section))

    results.sort(key=lambda item: item[0], reverse=True)

    if not results:
        return None

    best_score, best_section = results[0]

    # Vyžadujeme alespoň jeden odpovídající termín.
    # U delších dotazů je vhodné vyžadovat více shod.
    if len(query_words) >= 4 and best_score < 2:
        return None

    return (
        "Podle dostupné dokumentace:\n\n"
        + best_section["content"]
    )


# ============================================================
# 4. TEST SERVERU
# ============================================================

@app.get("/")
def home():
    return "VDF Support Backend is running"


@app.get("/health")
@app.get("/knowledge-status")
def health():

    return jsonify({
        "status": "ok",
        "documentation": DOCUMENTATION is not None,
        "sections": len(SECTIONS),
        "characters": len(DOCUMENTATION) if DOCUMENTATION else 0
    })


# ============================================================
# 5. CHAT ENDPOINT
# ============================================================

@app.post("/chat")
def chat():

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({
            "error": "Neplatná data požadavku."
        }), 400

    message = data.get("message", "")

    if not isinstance(message, str):
        return jsonify({
            "error": "Dotaz musí být text."
        }), 400

    message = message.strip()

    if not message:
        return jsonify({
            "error": "Dotaz je prázdný."
        }), 400

    if len(message) > 2000:
        return jsonify({
            "error": "Dotaz je příliš dlouhý."
        }), 400

    if not DOCUMENTATION:
        return jsonify({
            "error": "Dokumentace nebyla načtena."
        }), 500

    reply = find_answer(message)

    if reply is None:
        reply = (
            "V dostupné dokumentaci jsem nenašel "
            "konkrétní řešení tohoto problému. "
            "Doporučuji předat dotaz pracovníkovi podpory."
        )

    return jsonify({
        "reply": reply
    })


# ============================================================
# 6. SPUŠTĚNÍ
# ============================================================

if __name__ == "__main__":

    port = int(os.environ.get("PORT", "8000"))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=False
    )
