import os
import subprocess
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import httpx
from dotenv import load_dotenv
import xml.etree.ElementTree as ET
from urllib.parse import quote_plus
from duckduckgo_search import DDGS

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
    tools: list | None = None
    tool_choice: str | dict | None = None

APP_ALIASES = {
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "notepad": "notepad.exe",
    "paint": "mspaint.exe",
    "wordpad": "write.exe",
    "command prompt": "cmd.exe",
    "cmd": "cmd.exe",
    "powershell": "powershell.exe",
    "file explorer": "explorer.exe",
    "explorer": "explorer.exe",
    "chrome": "chrome.exe",
    "google chrome": "chrome.exe",
    "edge": "msedge.exe",
    "microsoft edge": "msedge.exe",
    "brave": "brave.exe",
    "firefox": "firefox.exe",
    "vs code": "code",
    "visual studio code": "code",
    "excel": "excel.exe",
    "word": "winword.exe",
    "powerpoint": "powerpnt.exe",
    "outlook": "outlook.exe",
    "settings": "ms-settings:",
    "camera": "microsoft.windows.camera:",
    "microsoft store": "ms-windows-store:",
    "store": "ms-windows-store:",
    "whatsapp": "whatsapp:",
    "spotify": "spotify:",
}

CAPTURE_COMMANDS = ("dir", "tasklist", "systeminfo", "ipconfig", "ver", "ping", "whoami", "hostname")

def normalize_windows_app_command(command: str) -> str:
    normalized = command.strip().strip('"').strip("'")
    lowered = normalized.lower()

    for prefix in ("open ", "launch ", "start ", "run "):
        if lowered.startswith(prefix):
            normalized = normalized[len(prefix):].strip()
            lowered = normalized.lower()
            break

    return APP_ALIASES.get(lowered, normalized)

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
    Executes simple diagnostics or launches local desktop apps.
    Provides local computer control integration for JARVIS.
    """
    command = payload.command.strip()
    if not command:
        raise HTTPException(status_code=400, detail="Null directive issued.")

    normalized_command = normalize_windows_app_command(command)
    command_name = normalized_command.split()[0].lower()

    try:
        if command_name not in CAPTURE_COMMANDS:
            subprocess.Popen(
                ["cmd", "/c", "start", "", normalized_command],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                shell=False
            )
            return {
                "status": "success",
                "stdout": f"Launched {normalized_command}.",
                "stderr": "",
                "exit_code": 0
            }

        result = subprocess.run(
            normalized_command,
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
    if payload.tools is not None:
        body["tools"] = payload.tools
    if payload.tool_choice is not None:
        body["tool_choice"] = payload.tool_choice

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

@app.get("/api/v1/weather")
async def get_weather(location: str):
    """
    Fetches current weather and today's forecast from Open-Meteo.
    Uses Open-Meteo geocoding first so users can type normal city names.
    """
    cleaned_location = location.strip()
    if not cleaned_location:
        raise HTTPException(status_code=400, detail="Location is required.")

    async with httpx.AsyncClient() as client:
        try:
            geo_response = await client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": cleaned_location, "count": 1, "language": "en", "format": "json"},
                timeout=10.0
            )
            geo_response.raise_for_status()
            geo_data = geo_response.json()
            results = geo_data.get("results") or []
            if results:
                place = results[0]
                latitude = place["latitude"]
                longitude = place["longitude"]
                display_name = ", ".join(
                    part for part in [
                        place.get("name"),
                        place.get("admin1"),
                        place.get("country")
                    ] if part
                )
            else:
                osm_response = await client.get(
                    "https://nominatim.openstreetmap.org/search",
                    params={
                        "q": cleaned_location,
                        "format": "jsonv2",
                        "limit": 1
                    },
                    headers={"User-Agent": "JarvisAIWeatherAssistant/1.0"},
                    timeout=15.0
                )
                osm_response.raise_for_status()
                osm_results = osm_response.json()
                if not osm_results:
                    return {"status": "error", "error": f"Could not find location: {cleaned_location}"}

                place = osm_results[0]
                latitude = float(place["lat"])
                longitude = float(place["lon"])
                display_name = place.get("display_name", cleaned_location)

            weather_response = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": latitude,
                    "longitude": longitude,
                    "current": "temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,rain,weather_code,cloud_cover,pressure_msl,wind_speed_10m,wind_direction_10m",
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,sunrise,sunset",
                    "timezone": "auto",
                    "forecast_days": 1
                },
                timeout=10.0
            )
            weather_response.raise_for_status()
            weather_data = weather_response.json()

            return {
                "status": "success",
                "location": display_name,
                "coordinates": {"latitude": latitude, "longitude": longitude},
                "current": weather_data.get("current", {}),
                "current_units": weather_data.get("current_units", {}),
                "daily": weather_data.get("daily", {}),
                "daily_units": weather_data.get("daily_units", {}),
                "source": "Open-Meteo"
            }
        except httpx.HTTPError as e:
            raise HTTPException(status_code=502, detail=f"Weather provider error: {str(e)}")

@app.get("/api/v1/news")
async def get_news(topic: str = "", country: str = ""):
    """
    Fetches latest news from Google News RSS, with NewsAPI/NewsData fallback.
    """
    c_lower = country.lower()
    country_code = "US"
    language = "en"
    if "india" in c_lower or c_lower == "in":
        country_code = "IN"

    items = []
    async with httpx.AsyncClient() as client:
        try:
            if topic:
                rss_url = (
                    "https://news.google.com/rss/search"
                    f"?q={quote_plus(topic)}&hl={language}-{country_code}&gl={country_code}&ceid={country_code}:{language}"
                )
            else:
                rss_url = f"https://news.google.com/rss?hl={language}-{country_code}&gl={country_code}&ceid={country_code}:{language}"

            response = await client.get(rss_url, timeout=10.0)
            response.raise_for_status()
            root = ET.fromstring(response.text)
            for article in root.findall("./channel/item")[:8]:
                title = article.findtext("title", default="Untitled")
                source_node = article.find("source")
                items.append({
                    "title": title,
                    "link": article.findtext("link", default=""),
                    "source": source_node.text if source_node is not None else "Google News",
                    "pubDate": article.findtext("pubDate", default=""),
                })
            if items:
                return {"status": "success", "provider": "Google News RSS", "news": items}
        except Exception as e:
            print(f"Google News RSS Error: {e}")

    newsapi_key = os.getenv("NEWSAPI_API_KEY")
    newsdata_key = os.getenv("NEWSDATA_API_KEY", "pub_3c3ad5d81c574e54ad782c4b426d33c4")

    if not newsapi_key and not newsdata_key:
        return {"status": "error", "error": "No news API keys found in backend environment. Please configure NEWSAPI_API_KEY or NEWSDATA_API_KEY."}

    country_code = country_code.lower()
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

@app.get("/api/v1/search")
async def search_web(query: str, max_results: int = 6):
    """
    Performs a real-time web search using DuckDuckGo and returns
    the top results with titles, snippets, and URLs.
    """
    if not query or not query.strip():
        raise HTTPException(status_code=400, detail="Search query is required.")

    try:
        results = []
        with DDGS() as ddgs:
            for r in ddgs.text(query.strip(), max_results=max_results):
                results.append({
                    "title": r.get("title", ""),
                    "snippet": r.get("body", ""),
                    "url": r.get("href", "")
                })

        if not results:
            return {"status": "error", "error": "No results found for your query."}

        return {
            "status": "success",
            "query": query.strip(),
            "results": results
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Search error: {str(e)}")
