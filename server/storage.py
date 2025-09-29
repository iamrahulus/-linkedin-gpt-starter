# server/storage.py
from typing import Dict, Optional

# ⚠️ In-memory store for demo. Replace with a DB or secrets manager in production.
_tokens: Dict[str, dict] = {}

def save_linkedin_tokens(user_id: str, tokens: dict) -> None:
    _tokens[user_id] = tokens

def get_linkedin_tokens(user_id: str) -> Optional[dict]:
    return _tokens.get(user_id)