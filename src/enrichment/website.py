"""Website content extraction via Jina AI Reader."""

from __future__ import annotations

import httpx

from src.config import Config
from src.models import WebsiteSignals


async def extract_website_signals(url: str) -> WebsiteSignals:
    """
    Fetch a startup's website using Jina AI Reader and extract signals.
    """
    signals = WebsiteSignals()

    if not url:
        return signals

    if not Config.JINA_API_KEY:
        return await _direct_fetch(url, signals)

    # Use Jina AI Reader
    jina_url = f"https://r.jina.ai/{url}"
    headers = {
        "Accept": "application/json",
        "X-With-Images-Summary": "true",
        "X-With-Links-Summary": "true"
    }

    if Config.JINA_API_KEY:
        headers["Authorization"] = f"Bearer {Config.JINA_API_KEY}"

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(jina_url, headers=headers)
            
            if resp.status_code == 200:
                data = resp.json()
                content = data.get("content", "") or data.get("text", "") # Jina response format varies
                title = data.get("title", "")
                
                # Combine title and content
                full_text = f"{title}\n\n{content}"
                
                # Cap text for LLM context (Jina usually returns markdown)
                signals.page_text = full_text[:6000]

                text_lower = full_text.lower()

                # Detect key signals from text
                signals.has_pricing = any(
                    kw in text_lower
                    for kw in ["pricing", "plans", "per month", "/mo", "free tier"]
                )
                signals.has_book_demo = any(
                    kw in text_lower
                    for kw in ["book a demo", "book demo", "request demo", "schedule demo"]
                )
                signals.has_soc2_badge = "soc 2" in text_lower or "soc2" in text_lower
                signals.has_enterprise_tier = any(
                    kw in text_lower
                    for kw in ["enterprise", "custom pricing", "contact sales", "talk to sales"]
                )
            else:
                print(f"Jina AI failed for {url}: {resp.status_code}; fetching directly")
                return await _direct_fetch(url, signals)

    except Exception as e:
        print(f"Error fetching website {url}: {e}")

    return signals


def _apply_signals(signals: WebsiteSignals, full_text: str) -> WebsiteSignals:
    signals.page_text = full_text[:6000]
    t = full_text.lower()
    signals.has_pricing = any(k in t for k in ["pricing", "plans", "per month", "/mo", "free tier"])
    signals.has_book_demo = any(k in t for k in ["book a demo", "book demo", "request demo", "schedule demo"])
    signals.has_soc2_badge = "soc 2" in t or "soc2" in t
    signals.has_enterprise_tier = any(k in t for k in ["enterprise", "custom pricing", "contact sales", "talk to sales"])
    return signals


async def _direct_fetch(url: str, signals: WebsiteSignals) -> WebsiteSignals:
    """Plain GET of the page with tags stripped. No key needed."""
    import html as _html
    import re as _re
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True,
                                     headers={"User-Agent": "Mozilla/5.0 dealflow-bot"}) as client:
            resp = await client.get(url)
        if resp.status_code != 200 or "html" not in resp.headers.get("content-type", ""):
            return signals
        text = _re.sub(r"(?is)<(script|style|noscript).*?</\1>", " ", resp.text)
        text = _re.sub(r"<[^>]+>", " ", text)
        text = _re.sub(r"\s+", " ", _html.unescape(text)).strip()
        return _apply_signals(signals, text)
    except Exception as e:
        print(f"Direct fetch failed for {url}: {e}")
        return signals
