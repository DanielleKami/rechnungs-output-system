"""Einfache Mehrsprachigkeit ueber JSON-Dateien (de.json, en.json, fr.json)."""
import json
from functools import lru_cache
from pathlib import Path

I18N_DIR = Path(__file__).resolve().parent
DEFAULT_LANG = "de"


@lru_cache
def _load(lang: str) -> dict[str, str]:
    file = I18N_DIR / f"{lang}.json"
    if not file.exists():
        file = I18N_DIR / f"{DEFAULT_LANG}.json"
    return json.loads(file.read_text(encoding="utf-8"))


def get_translator(lang: str):
    texts, fallback = _load(lang), _load(DEFAULT_LANG)

    def t(key: str) -> str:
        return texts.get(key) or fallback.get(key) or key
    return t
