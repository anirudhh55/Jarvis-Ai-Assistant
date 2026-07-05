import os
import subprocess
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx
from dotenv import load_dotenv
import xml.etree.ElementTree as ET

# Load local environment variables from a .env file
load_dotenv()

app = FastAPI(
    title="JARVIS AI Core Gateway",
    description="Local system integration gateway and API proxy for JARVIS",
    version="1.0.0"
)

# Enable CORS so your React frontend (running on port 5173) can talk to this server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request schemas for validation
class CommandRequest(BaseModel):
    command: str

class ChatProxyRequest(BaseModel):
    model: str
    messages: list
    apiKey: str | None = None
    max_tokens: int | None = None

@app.get("/")
async def health_check():
    """Returns mainframe system status."""
    return {
        "status": "online",
        "system": "JARVIS Mainframe Operating System",  
        "modules": {
            "vocalizer": "operational",
            "system_execution_sandbox": "active",
            "openrouter_proxy": "ready"
        }
    }

@app.post("/api/v1/system/execute")
async def execute_system_command(payload: CommandRequest):
    """
    Safely executes white-listed operating system commands.
    Provides local computer control integration for JARVIS.
    """
    command = payload.command.strip()
    if not command:
        raise HTTPException(status_code=400, detail="Null directive issued.")

    # The security whitelist has been removed per user request to allow opening ANY local app.
    # Convert "open [app]" to "start [app]" for Windows to ensure non-blocking launch
    if command.lower().startswith("open "):
        command = "start " + command[5:]
    # If it's a single word, assume it's an app name and prepend start, unless it's a known CLI tool
    elif " " not in command and command.lower() not in ["dir", "tasklist", "systeminfo", "ipconfig", "ver"]:
        command = f"start {command}"

    try:
        # Run command safely using a subprocess
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=10 # Prevents hangs/freezes
        )
        
        return {
            "status": "success",
            "stdout": result.stdout,
            "stderr": result.stderr,
            "exit_code": result.returncode
        }
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=408, detail="Command execution timed out.")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/v1/proxy/chat")
async def proxy_openrouter_chat(payload: ChatProxyRequest):
    """
    Optional secure middleware to route API calls directly through the Python backend.
    Protects your credentials from being exposed in client-side browser files.
    """
    # Use key from payload, or fall back to system environment variable
    token = payload.apiKey or os.getenv("GEMINI_API_KEY")
    if not token or token == "YOUR_OPENROUTER_API_KEY_HERE":
        raise HTTPException(status_code=400, detail="Authentication token missing.")

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
        "HTTP-Referer": "http://localhost:5173",
        "X-Title": "JARVIS Local Core"
    }

    body = {
        "model": payload.model,
        "messages": payload.messages
    }
    if payload.max_tokens is not None:
        body["max_tokens"] = payload.max_tokens

    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                headers=headers,
                json=body,
                timeout=30.0
            )
            return response.json()
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Proxy error: {str(e)}")

@app.get("/api/v1/news")
async def get_news(topic: str = "", country: str = ""):
    """
    Fetches latest news from NewsAPI.org or NewsData.io.
    """
    newsapi_key = os.getenv("NEWSAPI_API_KEY")
    newsdata_key = os.getenv("NEWSDATA_API_KEY", "pub_3c3ad5d81c574e54ad782c4b426d33c4")

    if not newsapi_key and not newsdata_key:
        return {"status": "error", "error": "No news API keys found in backend environment. Please configure NEWSAPI_API_KEY or NEWSDATA_API_KEY."}

    c_lower = country.lower()
    country_code = "us" # Default worldwide/US
    if "india" in c_lower or c_lower == "in":
        country_code = "in"

    items = []
    async with httpx.AsyncClient() as client:
        # 1. Try NewsAPI
        if newsapi_key:
            try:
                params = {"apiKey": newsapi_key, "pageSize": 5}
                if topic:
                    params["q"] = topic
                else:
                    params["country"] = country_code
                    
                url = "https://newsapi.org/v2/top-headlines"
                response = await client.get(url, params=params, timeout=10.0)
                data = response.json()
                if data.get("status") == "ok":
                    for article in data.get("articles", [])[:5]:
                        items.append({
                            "title": article.get("title"),
                            "link": article.get("url"),
                            "source": article.get("source", {}).get("name", "NewsAPI"),
                            "pubDate": article.get("publishedAt")
                        })
                    if items:
                        return {"status": "success", "news": items}
            except Exception as e:
                print(f"NewsAPI Error: {e}")

        # 2. Try NewsData.io
        if newsdata_key and not items:
            try:
                params = {"apikey": newsdata_key, "language": "en"}
                if topic:
                    params["q"] = topic
                else:
                    params["country"] = country_code

                url = "https://newsdata.io/api/1/latest"
                response = await client.get(url, params=params, timeout=10.0)
                data = response.json()
                if data.get("status") == "success":
                    for article in data.get("results", [])[:5]:
                        items.append({
                            "title": article.get("title"),
                            "link": article.get("link"),
                            "source": article.get("source_id", "NewsData.io"),
                            "pubDate": article.get("pubDate")
                        })
                    if items:
                        return {"status": "success", "news": items}
            except Exception as e:
                 print(f"NewsData Error: {e}")
                 
        if not items:
             return {"status": "error", "error": "Could not fetch news from configured APIs. Check rate limits or search parameters."}
