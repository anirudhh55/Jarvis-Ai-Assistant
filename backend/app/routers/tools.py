import asyncio
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Literal
from urllib.parse import quote_plus, urlsplit
import xml.etree.ElementTree as ET

from ddgs import DDGS
from fastapi import APIRouter, Depends, HTTPException, Query, Request
import httpx
import pycountry

from ..config import settings
from ..deps import get_current_user
from ..http_client import get_http_client, news_cache, search_cache, weather_cache
from ..models import User, utcnow
from ..schemas import CommandRequest, WebsiteRequest
from ..security import is_loopback_host, rate_limiter

logger = logging.getLogger("jarvis.tools")
router = APIRouter(prefix="/api/v1", tags=["tools"])

APP_ACTIONS = {
    "calculator": ["calc.exe"],
    "notepad": ["notepad.exe"],
    "paint": ["mspaint.exe"],
    "file explorer": ["explorer.exe"],
    "chrome": ["chrome.exe"],
    "edge": ["msedge.exe"],
    "firefox": ["firefox.exe"],
}
DIAGNOSTIC_ACTIONS = {
    "system info": ["systeminfo.exe"],
    "network info": ["ipconfig.exe"],
    "running tasks": ["tasklist.exe"],
    "computer name": ["hostname.exe"],
}

APP_NAME_ALIASES = {
    "vs code": "visual studio code",
    "vscode": "visual studio code",
    "chrome": "google chrome",
    "edge": "microsoft edge",
}


def _normalize_app_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def _installed_app_shortcuts() -> dict[str, Path]:
    """Only Start Menu shortcuts installed on this Windows host can be launched."""
    shortcuts: dict[str, Path] = {}
    for variable in ("PROGRAMDATA", "APPDATA"):
        base = os.getenv(variable)
        if not base:
            continue
        root = Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        if not root.is_dir():
            continue
        for shortcut in root.rglob("*.lnk"):
            name = _normalize_app_name(shortcut.stem)
            if name and not name.startswith(("uninstall ", "remove ", "reset ")):
                shortcuts[name] = shortcut
    return shortcuts


def _find_installed_app(action: str) -> Path | None:
    shortcuts = _installed_app_shortcuts()
    name = APP_NAME_ALIASES.get(_normalize_app_name(action), _normalize_app_name(action))
    if name in shortcuts:
        return shortcuts[name]
    if len(name) < 4:
        return None
    matches = [path for app_name, path in shortcuts.items() if app_name.startswith(name + " ") or app_name.endswith(" " + name)]
    return matches[0] if len(matches) == 1 else None


def _require_local_system(request: Request) -> None:
    if settings.is_production or not settings.enable_local_system_commands:
        raise HTTPException(status_code=403, detail="Local host computer controls are disabled on this multi-user server.")
    if (settings.trust_proxy_headers or not is_loopback_host(request.client.host if request.client else None)
            or not is_loopback_host(request.url.hostname)):
        raise HTTPException(status_code=403, detail="Local computer actions require direct loopback access without a proxy.")
    if sys.platform != "win32":
        raise HTTPException(status_code=501, detail="Computer actions are supported on Windows hosts only.")

WMO_WEATHER_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow fall",
    73: "Moderate snow fall",
    75: "Heavy snow fall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}

COUNTRY_CODES = {
    "india": "IN", "in": "IN",
    "united states": "US", "usa": "US", "us": "US", "america": "US",
    "united kingdom": "GB", "uk": "GB", "gb": "GB", "britain": "GB", "england": "GB",
    "canada": "CA", "ca": "CA",
    "australia": "AU", "au": "AU",
    "germany": "DE", "de": "DE",
    "france": "FR", "fr": "FR",
    "japan": "JP", "jp": "JP",
    "singapore": "SG", "sg": "SG",
    "uae": "AE", "dubai": "AE", "ae": "AE",
    "pakistan": "PK", "pk": "PK",
    "bangladesh": "BD", "bd": "BD",
    "brazil": "BR", "br": "BR",
}


def _resolve_country(country: str) -> tuple[str, str]:
    cleaned = country.strip().lower()
    if not cleaned or cleaned in {"worldwide", "global"}:
        return "US", ""
    if cleaned in COUNTRY_CODES:
        code = COUNTRY_CODES[cleaned]
        return code, pycountry.countries.get(alpha_2=code).name
    try:
        resolved = pycountry.countries.lookup(cleaned)
    except LookupError as exc:
        raise HTTPException(status_code=400, detail=f"Unknown country: {country.strip()}") from exc
    return resolved.alpha_2, resolved.name


@router.post("/system/execute")
async def execute_system_command(
    payload: CommandRequest,
    request: Request,
    user: User = Depends(get_current_user),
):
    """
    Executes allowlisted local Windows apps or diagnostics.
    Disabled by default in multi-user/cloud mode; requires explicit server opt-in and loopback access.
    """
    _require_local_system(request)

    action = payload.action.strip().lower()
    if action.startswith("open "):
        action = action[5:].strip()
    custom_apps = {name: [path] for name, path in settings.local_app_allowlist.items() if name not in APP_ACTIONS}
    allowed_apps = {**APP_ACTIONS, **custom_apps}
    shortcut = None if action in custom_apps or action in DIAGNOSTIC_ACTIONS else _find_installed_app(action)
    if action not in allowed_apps and action not in DIAGNOSTIC_ACTIONS and shortcut is None:
        raise HTTPException(status_code=400, detail=f"No installed app named '{action}' was found in the Start Menu.")

    rate_limiter.check(f"system:{user.id}", 15)

    try:
        if shortcut is not None:
            os.startfile(str(shortcut))
            return {"status": "success", "stdout": f"Launched {action}.", "stderr": "", "exit_code": 0}
        if action in allowed_apps:
            subprocess.Popen(
                allowed_apps[action],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                shell=False,
            )
            return {
                "status": "success",
                "stdout": f"Launched {action}.",
                "stderr": "",
                "exit_code": 0,
            }

        result = await asyncio.to_thread(
            subprocess.run,
            DIAGNOSTIC_ACTIONS[action],
            capture_output=True,
            text=True,
            timeout=10,
            shell=False,
        )
        return {
            "status": "success",
            "stdout": result.stdout[:12000],
            "stderr": result.stderr[:4000],
            "exit_code": result.returncode,
        }
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=408, detail="Command execution timed out.")
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"'{action}' is not installed on the host device.")
    except Exception:
        logger.exception("System action failed: %s", action)
        raise HTTPException(status_code=500, detail="Failed to run the requested computer action.")


@router.post("/system/open-website")
async def open_local_website(
    payload: WebsiteRequest,
    request: Request,
    user: User = Depends(get_current_user),
):
    """Open an HTTP(S) URL in the host's default browser, without browser popup blocking."""
    _require_local_system(request)
    url = payload.url.strip()
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid website URL.") from exc
    if parsed.scheme not in {"http", "https"} or not hostname or parsed.username or parsed.password:
        raise HTTPException(status_code=400, detail="Only HTTP/HTTPS website URLs are supported.")
    rate_limiter.check(f"system:{user.id}", 15)
    try:
        os.startfile(url)
    except OSError as exc:
        logger.warning("Could not open website: %s", exc.__class__.__name__)
        raise HTTPException(status_code=500, detail="Could not open the website on this computer.") from exc
    return {"status": "success", "url": url}


@router.get("/weather")
async def get_weather(location: str = Query(..., min_length=1, max_length=120), user: User = Depends(get_current_user)):
    """Fetches current weather and today's forecast from Open-Meteo with Nominatim fallback."""
    rate_limiter.check(f"tools:{user.id}", settings.rate_limit_tools_per_min)
    cleaned_location = location.strip()
    if not cleaned_location:
        raise HTTPException(status_code=400, detail="Location is required.")

    cache_key = cleaned_location.lower()
    cached = weather_cache.get(cache_key)
    if cached is not None:
        return cached

    client = get_http_client()
    try:
        geo_response = await client.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": cleaned_location, "count": 1, "language": "en", "format": "json"},
            timeout=10.0,
        )
        geo_response.raise_for_status()
        results = (geo_response.json().get("results")) or []
        if results:
            place = results[0]
            latitude = place["latitude"]
            longitude = place["longitude"]
            display_name = ", ".join(
                part for part in [place.get("name"), place.get("admin1"), place.get("country")] if part
            )
        else:
            osm_response = await client.get(
                "https://nominatim.openstreetmap.org/search",
                params={"q": cleaned_location, "format": "jsonv2", "limit": 1},
                headers={"User-Agent": "JarvisAIWeatherAssistant/2.0"},
                timeout=12.0,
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
                "forecast_days": 1,
            },
            timeout=10.0,
        )
        weather_response.raise_for_status()
        weather_data = weather_response.json()
        current = weather_data.get("current", {})
        weather_code = current.get("weather_code")
        condition = WMO_WEATHER_CODES.get(weather_code, "Unknown conditions")

        result = {
            "status": "success",
            "location": display_name,
            "coordinates": {"latitude": latitude, "longitude": longitude},
            "condition": condition,
            "current": current,
            "current_units": weather_data.get("current_units", {}),
            "daily": weather_data.get("daily", {}),
            "daily_units": weather_data.get("daily_units", {}),
            "source": "Open-Meteo",
            "retrieved_at": utcnow().isoformat(),
        }
        weather_cache.set(cache_key, result, ttl_seconds=300)
        return result
    except httpx.HTTPError as exc:
        logger.warning("Weather provider error for '%s': %s", cleaned_location, exc.__class__.__name__)
        raise HTTPException(status_code=502, detail="Weather provider is temporarily unavailable.") from exc


@router.get("/news")
async def get_news(
    topic: str = Query(default="", max_length=120),
    country: str = Query(default="", max_length=60),
    user: User = Depends(get_current_user),
):
    """Fetches latest news from Google News RSS with optional NewsAPI/NewsData fallbacks."""
    rate_limiter.check(f"tools:{user.id}", settings.rate_limit_tools_per_min)
    cleaned_topic = topic.strip()
    country_code, country_name = _resolve_country(country)
    language = "en"

    cache_key = f"{country_code}:{cleaned_topic.lower()}"
    cached = news_cache.get(cache_key)
    if cached is not None:
        return cached

    items: list[dict] = []
    client = get_http_client()

    try:
        search_terms = " ".join(part for part in (cleaned_topic, country_name) if part)
        if search_terms:
            rss_url = (
                "https://news.google.com/rss/search"
                f"?q={quote_plus(search_terms)}&hl={language}-US&gl={country_code}&ceid=US:{language}"
            )
        else:
            rss_url = f"https://news.google.com/rss?hl={language}-US&gl=US&ceid=US:{language}"

        response = await client.get(rss_url, timeout=10.0)
        response.raise_for_status()
        if len(response.content) <= 2 * 1024 * 1024:
            rss_lower = response.text.lower()
            if "<!entity" in rss_lower or "<!doctype" in rss_lower:
                raise ET.ParseError("Disallowed XML DTD or entity declaration")
            root = ET.fromstring(response.text)
            for article in root.findall("./channel/item")[:8]:
                link = article.findtext("link", default="")
                if link and not link.startswith(("http://", "https://")):
                    continue
                source_node = article.find("source")
                items.append({
                    "title": article.findtext("title", default="Untitled")[:220],
                    "link": link,
                    "source": (source_node.text if source_node is not None and source_node.text else "Google News")[:80],
                    "pubDate": article.findtext("pubDate", default=""),
                })
        if items:
            result = {"status": "success", "provider": "Google News RSS", "country": country_code, "retrieved_at": utcnow().isoformat(), "news": items}
            news_cache.set(cache_key, result, ttl_seconds=300)
            return result
    except (httpx.HTTPError, ET.ParseError) as exc:
        logger.warning("Google News RSS error: %s", exc.__class__.__name__)

    newsapi_key = settings.effective_newsapi_key
    newsdata_key = settings.effective_newsdata_key
    country_lower = country_code.lower()

    if newsapi_key:
        try:
            params: dict = {"apiKey": newsapi_key, "pageSize": 6}
            if cleaned_topic:
                params["q"] = cleaned_topic
            if country_name or not cleaned_topic:
                params["country"] = country_lower
            response = await client.get("https://newsapi.org/v2/top-headlines", params=params, timeout=10.0)
            data = response.json()
            if data.get("status") == "ok":
                for article in data.get("articles", [])[:6]:
                    link = article.get("url") or ""
                    if link and not link.startswith(("http://", "https://")):
                        continue
                    items.append({
                        "title": (article.get("title") or "Untitled")[:220],
                        "link": link,
                        "source": (article.get("source", {}).get("name") or "NewsAPI")[:80],
                        "pubDate": article.get("publishedAt") or "",
                    })
                if items:
                    result = {"status": "success", "provider": "NewsAPI", "country": country_code, "retrieved_at": utcnow().isoformat(), "news": items}
                    news_cache.set(cache_key, result, ttl_seconds=300)
                    return result
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("NewsAPI fallback error: %s", exc.__class__.__name__)

    if newsdata_key:
        try:
            params = {"apikey": newsdata_key, "language": "en"}
            if cleaned_topic:
                params["q"] = cleaned_topic
            if country_name or not cleaned_topic:
                params["country"] = country_lower
            response = await client.get("https://newsdata.io/api/1/latest", params=params, timeout=10.0)
            data = response.json()
            if data.get("status") == "success":
                for article in data.get("results", [])[:6]:
                    link = article.get("link") or ""
                    if link and not link.startswith(("http://", "https://")):
                        continue
                    items.append({
                        "title": (article.get("title") or "Untitled")[:220],
                        "link": link,
                        "source": (article.get("source_id") or "NewsData.io")[:80],
                        "pubDate": article.get("pubDate") or "",
                    })
                if items:
                    result = {"status": "success", "provider": "NewsData.io", "country": country_code, "retrieved_at": utcnow().isoformat(), "news": items}
                    news_cache.set(cache_key, result, ttl_seconds=300)
                    return result
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("NewsData fallback error: %s", exc.__class__.__name__)

    return {"status": "error", "error": "Unable to fetch news right now. Please try again later."}


@router.get("/search")
async def search_web(
    query: str = Query(..., min_length=1, max_length=200),
    max_results: int = Query(default=4, ge=1, le=100),
    freshness: Literal["all", "day", "week", "month"] = Query(default="all"),
    user: User = Depends(get_current_user),
):
    """Performs a bounded web search via DuckDuckGo and returns short source results."""
    rate_limiter.check(f"tools:{user.id}", settings.rate_limit_tools_per_min)
    cleaned_query = query.strip()[:200]
    if not cleaned_query:
        raise HTTPException(status_code=400, detail="Search query is required.")

    bounded_limit = max(1, min(max_results, 4))
    cache_key = f"{freshness}:{bounded_limit}:{cleaned_query.lower()}"
    cached = search_cache.get(cache_key)
    if cached is not None:
        return cached

    def fetch_results():
        with DDGS(timeout=5) as ddgs:
            output = []
            search_options = {"max_results": bounded_limit}
            if freshness != "all":
                search_options["timelimit"] = {"day": "d", "week": "w", "month": "m"}[freshness]
            for r in ddgs.text(cleaned_query, **search_options):
                href = str(r.get("href", ""))
                if href and not href.startswith(("http://", "https://")):
                    continue
                output.append({
                    "title": str(r.get("title", ""))[:150],
                    "snippet": str(r.get("body", ""))[:350],
                    "url": href,
                })
            return output

    try:
        results = await asyncio.wait_for(asyncio.to_thread(fetch_results), timeout=8)
        if not results:
            return {"status": "error", "error": "No results found for your query."}
        payload = {"status": "success", "query": cleaned_query, "freshness": freshness, "retrieved_at": utcnow().isoformat(), "results": results}
        search_cache.set(cache_key, payload, ttl_seconds=60 if freshness != "all" else 120)
        return payload
    except asyncio.TimeoutError as exc:
        raise HTTPException(status_code=504, detail="Search timed out.") from exc
    except Exception as exc:
        logger.warning("Web search failed for '%s': %s", cleaned_query, exc.__class__.__name__)
        raise HTTPException(status_code=502, detail=f"Search provider failed ({exc.__class__.__name__}).") from exc
