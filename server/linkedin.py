# server/linkedin.py
import os
import base64
import hashlib
import secrets
import httpx
from urllib.parse import urlencode

LINKEDIN_AUTH_URL = "https://www.linkedin.com/oauth/v2/authorization"
LINKEDIN_TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
LINKEDIN_ME_URL = "https://api.linkedin.com/v2/me"
LINKEDIN_UGC_POSTS_URL = "https://api.linkedin.com/v2/ugcPosts"

CLIENT_ID = os.getenv("LINKEDIN_CLIENT_ID")
CLIENT_SECRET = os.getenv("LINKEDIN_CLIENT_SECRET")
REDIRECT_URI = os.getenv("LINKEDIN_REDIRECT_URI")
SCOPES = os.getenv("LINKEDIN_SCOPES", "r_liteprofile").split()

# Simple PKCE helpers
def _pkce_pair():
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge

class LinkedInOAuth:
    def __init__(self):
        self.state_store = {}
        self.verifier_store = {}

    def auth_url(self, user_id: str) -> str:
        verifier, challenge = _pkce_pair()
        state = secrets.token_urlsafe(16)
        self.state_store[state] = user_id
        self.verifier_store[state] = verifier
        params = {
            "response_type": "code",
            "client_id": CLIENT_ID,
            "redirect_uri": REDIRECT_URI,
            "scope": " ".join(SCOPES),
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        return f"{LINKEDIN_AUTH_URL}?{urlencode(params)}"

    async def exchange_code(self, code: str, state: str) -> tuple[str, str]:
        # Retrieve verifier and (optionally) user_id bound to state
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
            r.raise_for_status()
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