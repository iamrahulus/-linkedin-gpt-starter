# server/main.py
import os
from fastapi import FastAPI, Request, HTTPException, Depends
from fastapi.responses import RedirectResponse, JSONResponse
from dotenv import load_dotenv
from typing import Optional
from security import require_api_key
from storage import save_linkedin_tokens, get_linkedin_tokens
from linkedin import oauth, get_me, create_text_post

load_dotenv()
APP = FastAPI(title="LinkedIn GPT Starter")
APP_BASE_URL = os.getenv("APP_BASE_URL", "http://localhost:8000")

@APP.get("/")
async def root():
    return {
        "status": "ok",
        "connectLinkedIn": f"{APP_BASE_URL}/linkedin/connect?user_id=demo"
    }

@APP.get("/linkedin/connect")
async def linkedin_connect(user_id: str):
    # Start OAuth and send the user to LinkedIn consent page
    url = oauth.auth_url(user_id)
    return RedirectResponse(url)

@APP.get("/linkedin/callback")
async def linkedin_callback(code: Optional[str] = None, state: Optional[str] = None):
    if not code or not state:
        raise HTTPException(status_code=400, detail="Missing code/state")
    try:
        access_token, refresh_token = await oauth.exchange_code(code, state)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Token exchange failed: {e}")
    # In this demo, we don’t have a persisted user binding from state → user_id.
    # For simplicity, we’ll store under a single demo user. In production, resolve state→user.
    user_id = "demo"
    save_linkedin_tokens(user_id, {
        "access_token": access_token,
        "refresh_token": refresh_token,
    })
    return JSONResponse({"status": "linked", "user_id": user_id})

@APP.get("/me")
async def me(_: None = Depends(require_api_key)):
    tokens = get_linkedin_tokens("demo")
    if not tokens or not tokens.get("access_token"):
        raise HTTPException(status_code=409, detail="LinkedIn not connected. Open /linkedin/connect to link.")
    profile = await get_me(tokens["access_token"])
    return profile

@APP.post("/share")
async def share(body: dict, _: None = Depends(require_api_key)):
    tokens = get_linkedin_tokens("demo")
    if not tokens or not tokens.get("access_token"):
        raise HTTPException(status_code=409, detail="LinkedIn not connected. Open /linkedin/connect to link.")
    text = body.get("text")
    if not text:
        raise HTTPException(status_code=400, detail="Missing 'text'")
    # You need the author URN. We can fetch /me and build it.
    me = await get_me(tokens["access_token"])
    author_urn = me.get("id")
    if not author_urn:
        raise HTTPException(status_code=400, detail="Could not determine user id/URN from LinkedIn")
    author_urn = f"urn:li:person:{author_urn}"
    result = await create_text_post(tokens["access_token"], author_urn, text)
    return {"status": "posted", "result": result}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(APP, host="0.0.0.0", port=8000)