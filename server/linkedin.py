# server/linkedin.py
import os
import base64
import hashlib
import secrets
import httpx
from urllib.parse import urlencode
from typing import Optional
from config import cfg

LINKEDIN_AUTH_URL = "https://www.linkedin.com/oauth/v2/authorization"
LINKEDIN_TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
LINKEDIN_ME_URL = "https://api.linkedin.com/v2/me"
LINKEDIN_UGC_POSTS_URL = "https://api.linkedin.com/v2/ugcPosts"

#CLIENT_ID = os.getenv("LINKEDIN_CLIENT_ID")
#CLIENT_SECRET = os.getenv("LINKEDIN_CLIENT_SECRET")
#REDIRECT_URI = os.getenv("LINKEDIN_REDIRECT_URI")
#SCOPES = os.getenv("LINKEDIN_SCOPES", "r_liteprofile").split()

# Simple PKCE helpers
def _pkce_pair():
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
    print("DEBUG: code_verifier for state=", verifier)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge

def _get_settings():
    client_id = os.getenv("LINKEDIN_CLIENT_ID")
    client_secret = os.getenv("LINKEDIN_CLIENT_SECRET")
    redirect_uri = os.getenv("LINKEDIN_REDIRECT_URI")
    scopes = os.getenv("LINKEDIN_SCOPES", "r_liteprofile").split()
    if not client_id or not client_secret or not redirect_uri:
        raise RuntimeError("Missing LinkedIn env vars: LINKEDIN_CLIENT_ID/SECRET/REDIRECT_URI")
    return client_id, client_secret, redirect_uri, scopes

class LinkedInOAuth:
    def __init__(self):
        self.state_store = {}
        self.verifier_store = {}

    def auth_url(self, user_id: str, redirect_uri: str) -> str:
        #CLIENT_ID, _, REDIRECT_URI, SCOPES = _get_settings()
        
        #verifier, challenge = _pkce_pair()
        state = secrets.token_urlsafe(16)
        #self.state_store[state] = user_id
        #self.verifier_store[state] = verifier
        
        #print("AUTHZ redirect_uri =", REDIRECT_URI)  # from env
        #print("AUTHZ URL =", auth_url)

        params = {
            "response_type": "code",
            "client_id": cfg.LINKEDIN_CLIENT_ID,
            "redirect_uri": redirect_uri,
            "scope": " ".join(cfg.LINKEDIN_SCOPES),
            "state": state,
        }

        if cfg.USE_PKCE:
            verifier, challenge = _pkce_pair()
            self.verifier_store[state] = verifier
            params.update({
                "code_challenge": challenge,
                "code_challenge_method": "S256",
            })
        url = f"{LINKEDIN_AUTH_URL}?{urlencode(params)}"
        print("AUTHZ redirect_uri =", redirect_uri)
        print("AUTHZ URL =", url)
        return url
        
    
    async def exchange_code_oidc(self, code: str, redirect_uri: str, *, code_verifier: Optional[str] = None):
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "client_id": cfg.LINKEDIN_CLIENT_ID,
            "client_secret": cfg.LINKEDIN_CLIENT_SECRET,
        }
        if cfg.USE_PKCE:
            if not code_verifier:
                raise RuntimeError("PKCE is enabled but no code_verifier provided")
            form["code_verifier"] = code_verifier
        
        print("TOKEN redirect_uri =", redirect_uri)
        print("TOKEN sending code_verifier? =", bool(form.get("code_verifier")))

        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.post(
                LINKEDIN_TOKEN_URL,
                data=form,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            if r.status_code != 200:
                raise RuntimeError(f"Token error {r.status_code}: {r.text}")
            return r.json()

    async def exchange_code(self, code: str, state: str) -> tuple[str, str]:
        # Retrieve verifier and (optionally) user_id bound to state
        CLIENT_ID, CLIENT_SECRET, REDIRECT_URI, _ = _get_settings()
        verifier = self.verifier_store.get(state)
        if not verifier:
            raise ValueError("Invalid or expired state")
        async with httpx.AsyncClient(timeout=20) as client:
            data = {
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": REDIRECT_URI,
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET,
                "code_verifier": verifier,
            }
            r = await client.post(
                LINKEDIN_TOKEN_URL,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"}
            )
            #r.raise_for_status()
            if r.status_code != 200:
                raise RuntimeError(f"Token error {r.status_code}: {r.text}")
            payload = r.json()
            access_token = payload.get("access_token")
            refresh_token = payload.get("refresh_token")  # may be absent depending on app config
            return access_token, refresh_token

oauth = LinkedInOAuth()

async def get_me(access_token: str) -> dict:
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.get(
            LINKEDIN_ME_URL,
            headers={"Authorization": f"Bearer {access_token}"}
        )
        r.raise_for_status()
        return r.json()

async def create_text_post(access_token: str, author_urn: str, text: str) -> dict:
    # Uses UGC Posts API. Requires w_member_social scope.
    payload = {
        "author": author_urn,  # e.g., "urn:li:person:xxxxxxxx"
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {"text": text},
                "shareMediaCategory": "NONE"
            }
        },
        "visibility": {
            "com.linkedin.ugc.MemberNetworkVisibility": "CONNECTIONS"
        }
    }
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.post(
            LINKEDIN_UGC_POSTS_URL,
            json=payload,
            headers={
                "Authorization": f"Bearer {access_token}",
                "X-Restli-Protocol-Version": "2.0.0",
                "Content-Type": "application/json"
            }
        )
        r.raise_for_status()
        return r.json() if r.content else {"status": "ok"}
