# server/config.py
from __future__ import annotations
import os
from typing import List
from dotenv import load_dotenv

load_dotenv()  # load .env once, here

class Config:
    # Core app
    API_KEY: str
    APP_BASE_URL: str

    # LinkedIn OAuth
    LINKEDIN_CLIENT_ID: str
    LINKEDIN_CLIENT_SECRET: str
    LINKEDIN_REDIRECT_URI: str
    LINKEDIN_SCOPES: List[str]
    USE_PKCE: bool

    def __init__(self) -> None:
        # Helper to pull and sanitize
        def _get(name: str, default: str | None = None, required: bool = False) -> str:
            val = (os.getenv(name) or (default if default is not None else "")).strip()
            if required and not val:
                raise RuntimeError(f"Missing required env var: {name}")
            return val

        self.API_KEY = _get("API_KEY", required=True)
        self.APP_BASE_URL = _get("APP_BASE_URL", "http://localhost:8000")

        self.LINKEDIN_CLIENT_ID = _get("LINKEDIN_CLIENT_ID", required=True)
        self.LINKEDIN_CLIENT_SECRET = _get("LINKEDIN_CLIENT_SECRET", required=True)
        self.LINKEDIN_REDIRECT_URI = _get("LINKEDIN_REDIRECT_URI", required=True)

        scopes_raw = _get("LINKEDIN_SCOPES", "openid profile email")
        self.LINKEDIN_SCOPES = [s for s in scopes_raw.split() if s]

        self.USE_PKCE = _get("USE_PKCE", "true").lower() in {"1", "true", "yes", "y"}

    def debug_summary(self) -> str:
        # Do NOT print secrets, just lengths/booleans
        return (
            f"cfg: client_id_len={len(self.LINKEDIN_CLIENT_ID)} "
            f"secret_len={len(self.LINKEDIN_CLIENT_SECRET)} "
            f"redirect={self.LINKEDIN_REDIRECT_URI} "
            f"scopes={self.LINKEDIN_SCOPES} "
            f"use_pkce={self.USE_PKCE} "
            f"app_base={self.APP_BASE_URL}"
        )

# Singleton-style access
cfg = Config()
