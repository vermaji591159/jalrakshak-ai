"""
JalRakshak GeoShield — Incoming Official NDMA SACHET CAP v1.2 / RSS Public Alert Reader

Reads ONLY official incoming public alerts from NDMA SACHET:
  - Index: https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml
    (Note: live portal currently serves XSLT-rendered HTML listing FetchXMLFile links;
     parser supports both standard RSS XML and the live HTML index.)
  - Detail: https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=<ID>
    (with ETag / If-None-Match caching as documented by NDMA.)

Strict truthfulness guardrails:
  - Never invents alerts or fills missing instructions/expiry/authority.
  - Clearly distinguishes incoming official alerts from JalRakshak model estimates
    and local simulated outbox drafts.
  - Marks expired alerts (expires <= now) and stale feeds (> 12 h since newest item).
  - Returns honest status="unavailable" with exact error detail on failure.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import html
import re
import time
from typing import Dict, List, Literal, Optional, Tuple
import xml.etree.ElementTree as ET

import httpx
from pydantic import BaseModel, Field

SACHET_INDEX_URL = "https://sachet.ndma.gov.in/cap_public_website/rss/rss_india.xml"
SACHET_DETAIL_URL = "https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile"
SACHET_PORTAL_URL = "https://sachet.ndma.gov.in/"
SACHET_CACHE_TTL_SECONDS = 900.0  # 15 minutes
SACHET_STALE_HOURS = 12.0
MAX_DETAIL_FETCHES = 12

# In-memory caches (feed snapshot + per-identifier ETag/parsed alert detail)
_FEED_CACHE: Dict[str, Tuple[float, List[Dict[str, Optional[str]]]]] = {}
_CAP_ETAG_CACHE: Dict[str, Tuple[str, "OfficialAlertItem"]] = {}

_HTML_LINK_RE = re.compile(
    r'<a\s+href="([^"]*FetchXMLFile\?identifier=([A-Za-z0-9._:\-]+))"[^>]*>(.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
_HTML_TIME_RE = re.compile(r'<span\s+class="comments"[^>]*>(.*?)</span>', re.IGNORECASE | re.DOTALL)
_TAG_STRIP_RE = re.compile(r"<[^>]+>")


class OfficialAlertItem(BaseModel):
    identifier: str
    event: Optional[str] = None
    headline: Optional[str] = None
    issuing_authority: Optional[str] = None
    area_desc: Optional[str] = None
    sent_at: Optional[str] = None
    effective_at: Optional[str] = None
    expires_at: Optional[str] = None
    is_expired: Optional[bool] = None
    language: Optional[str] = None
    severity: Optional[str] = None
    urgency: Optional[str] = None
    certainty: Optional[str] = None
    category: Optional[str] = None
    instructions: Optional[str] = None
    description: Optional[str] = None
    lgd_district_codes: List[str] = Field(default_factory=list)
    source_url: str
    detail_parsed: bool = False
    is_official_incoming: bool = True
    matches_location: bool = False


class OfficialAlertsFeedResponse(BaseModel):
    source_name: str = "NDMA SACHET (CAP v1.2 Public Portal)"
    source_url: str = SACHET_INDEX_URL
    portal_url: str = SACHET_PORTAL_URL
    feed_status: Literal["live", "no_active_alerts", "stale", "unavailable"] = "unavailable"
    is_official_source: bool = True
    is_model_estimate: bool = False
    scope: Literal["district_or_state", "all_india"] = "district_or_state"
    location_filter: Optional[str] = None
    last_checked_at: str
    newest_alert_at: Optional[str] = None
    total_feed_items: int = 0
    matched_count: int = 0
    active_count: int = 0
    expired_count: int = 0
    alerts: List[OfficialAlertItem] = Field(default_factory=list)
    error_detail: Optional[str] = None
    disclaimer: str = (
        "Incoming official public alerts retrieved directly from NDMA SACHET (CAP v1.2). "
        "Distinct from JalRakshak model estimates, risk scores, and local simulated outbox drafts. "
        "Always confirm emergency instructions with local District Magistrate / UPSDMA / 112."
    )


def _parse_any_datetime(raw: Optional[str]) -> Optional[datetime]:
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    if not s:
        return None
    # Try ISO-8601 first (CAP v1.2 timestamps include offsets like +05:30)
    iso_s = s[:-1] + "+00:00" if s.endswith("Z") else s
    try:
        dt = datetime.fromisoformat(iso_s)
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except ValueError:
        pass
    # Fallback RFC-2822 (RSS pubDate / SACHET HTML timestamp comments)
    try:
        dt = parsedate_to_datetime(s)
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _reject_unsafe_xml(text: str) -> None:
    lowered = text.lower()
    if "<!doctype" in lowered or "<!entity" in lowered:
        raise ValueError("Refusing XML payload containing DOCTYPE or ENTITY declarations.")


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def parse_sachet_index(body: str) -> List[Dict[str, Optional[str]]]:
    """
    Parses NDMA SACHET index listing. Handles BOTH:
      1. Standard RSS XML (<rss><channel><item>)
      2. Live XSLT-rendered HTML page returned by rss_india.xml
    """
    stripped = body.lstrip()
    items: List[Dict[str, Optional[str]]] = []

    if stripped.startswith("<?xml") or stripped.startswith("<rss"):
        _reject_unsafe_xml(body)
        root = ET.fromstring(body)
        for item_el in root.iter():
            if _strip_ns(item_el.tag) != "item":
                continue
            title = link = pub_date = None
            for child in item_el:
                name = _strip_ns(child.tag)
                val = (child.text or "").strip() or None
                if name == "title":
                    title = val
                elif name == "link":
                    link = val
                elif name == "pubDate":
                    pub_date = val
            if not link:
                continue
            m = re.search(r"identifier=([A-Za-z0-9._:\-]+)", link)
            if not m:
                continue
            items.append({
                "identifier": m.group(1),
                "headline": title,
                "source_url": link,
                "sent_at": pub_date,
            })
        return items

    # Live SACHET XSLT-rendered HTML index (<dd><a href="...FetchXMLFile?identifier=...">...</a></dd><dt>...<span class="comments">...</span></dt>)
    for match in _HTML_LINK_RE.finditer(body):
        raw_url = html.unescape(match.group(1)).strip()
        ident = match.group(2).strip()
        raw_text = _TAG_STRIP_RE.sub("", html.unescape(match.group(3))).strip() or None
        # Look ahead in the next ~400 chars for the paired <span class="comments"> timestamp
        tail = body[match.end() : match.end() + 400]
        tm = _HTML_TIME_RE.search(tail)
        ts_raw = _TAG_STRIP_RE.sub("", html.unescape(tm.group(1))).strip() if tm else None
        items.append({
            "identifier": ident,
            "headline": raw_text,
            "source_url": raw_url if raw_url.startswith("https://") else f"{SACHET_DETAIL_URL}?identifier={ident}",
            "sent_at": ts_raw,
        })
    return items


def parse_cap_xml(xml_text: str, source_url: str, now_utc: Optional[datetime] = None) -> OfficialAlertItem:
    """Safely parses a CAP v1.2 XML alert payload preserving missing fields as None."""
    _reject_unsafe_xml(xml_text)
    now = now_utc or datetime.now(timezone.utc)
    root = ET.fromstring(xml_text)

    def _child_text(parent: ET.Element, target: str) -> Optional[str]:
        for ch in parent:
            if _strip_ns(ch.tag) == target:
                txt = (ch.text or "").strip()
                return txt or None
        return None

    identifier = _child_text(root, "identifier") or ""
    if not identifier:
        m = re.search(r"identifier=([A-Za-z0-9._:\-]+)", source_url)
        identifier = m.group(1) if m else "unknown"
    sender = _child_text(root, "sender")
    sent_at = _child_text(root, "sent")

    info_el = next((ch for ch in root if _strip_ns(ch.tag) == "info"), None)
    event = headline = area_desc = effective_at = expires_at = language = None
    severity = urgency = certainty = category = instructions = description = None
    lgd_codes: List[str] = []

    if info_el is not None:
        event = _child_text(info_el, "event")
        headline = _child_text(info_el, "headline")
        effective_at = _child_text(info_el, "effective")
        expires_at = _child_text(info_el, "expires")
        language = _child_text(info_el, "language")
        severity = _child_text(info_el, "severity")
        urgency = _child_text(info_el, "urgency")
        certainty = _child_text(info_el, "certainty")
        category = _child_text(info_el, "category")
        instructions = _child_text(info_el, "instruction")
        description = _child_text(info_el, "description")
        area_el = next((ch for ch in info_el if _strip_ns(ch.tag) == "area"), None)
        if area_el is not None:
            area_desc = _child_text(area_el, "areaDesc")
            for gc in area_el:
                if _strip_ns(gc.tag) == "geocode":
                    vname = _child_text(gc, "valueName")
                    val = _child_text(gc, "value")
                    if val and (not vname or "lgd" in vname.lower()):
                        lgd_codes.append(val)

    exp_dt = _parse_any_datetime(expires_at)
    is_expired = (exp_dt <= now) if exp_dt is not None else None

    return OfficialAlertItem(
        identifier=identifier,
        event=event,
        headline=headline,
        issuing_authority=sender,
        area_desc=area_desc,
        sent_at=sent_at,
        effective_at=effective_at,
        expires_at=expires_at,
        is_expired=is_expired,
        language=language,
        severity=severity,
        urgency=urgency,
        certainty=certainty,
        category=category,
        instructions=instructions,
        description=description,
        lgd_district_codes=lgd_codes,
        source_url=source_url,
        detail_parsed=True,
        is_official_incoming=True,
    )


def _matches_district_or_up(text_blob: str, district_slug: Optional[str]) -> bool:
    if not district_slug:
        return True
    low = text_blob.lower()
    terms = [district_slug.lower().replace("district-", "").replace("-", " "), "uttar pradesh", "up sdma", "up-sdma"]
    for t in terms:
        if t and re.search(rf"\b{re.escape(t)}\b", low):
            return True
    return False


async def fetch_official_alerts(
    location: Optional[str] = None,
    scope: Literal["district_or_state", "all_india"] = "district_or_state",
) -> OfficialAlertsFeedResponse:
    """Fetches, caches, and parses live public NDMA SACHET alerts with ETag caching."""
    now = datetime.now(timezone.utc)
    clean_loc = location.strip().lower().replace("district-", "") if location and location.strip() else None
    headers = {"User-Agent": "JalRakshak-GeoShield/1.0"}

    # 1. Load/refresh index listing
    cached_index = _FEED_CACHE.get("india")
    index_items: Optional[List[Dict[str, Optional[str]]]] = None
    if cached_index and (time.monotonic() - cached_index[0]) < SACHET_CACHE_TTL_SECONDS:
        index_items = cached_index[1]
    else:
        try:
            async with httpx.AsyncClient(timeout=20.0, headers=headers, follow_redirects=True) as client:
                resp = await client.get(SACHET_INDEX_URL)
                resp.raise_for_status()
                index_items = parse_sachet_index(resp.text)
            _FEED_CACHE["india"] = (time.monotonic(), index_items)
        except (httpx.HTTPError, ET.ParseError, ValueError) as exc:
            return OfficialAlertsFeedResponse(
                feed_status="unavailable",
                scope=scope,
                location_filter=clean_loc,
                last_checked_at=now.isoformat(),
                error_detail=f"{type(exc).__name__}: {exc}",
            )

    if not index_items:
        return OfficialAlertsFeedResponse(
            feed_status="no_active_alerts",
            scope=scope,
            location_filter=clean_loc,
            last_checked_at=now.isoformat(),
            total_feed_items=0,
        )

    # Determine newest item timestamp for feed staleness check
    parsed_times = [_parse_any_datetime(it.get("sent_at")) for it in index_items]
    valid_times = [dt for dt in parsed_times if dt is not None]
    newest_dt = max(valid_times) if valid_times else None
    is_stale = bool(newest_dt is not None and (now - newest_dt).total_seconds() > SACHET_STALE_HOURS * 3600.0)

    # Select candidate entries to enrich with full CAP XML
    if scope == "district_or_state" and clean_loc:
        selected = [
            it for it in index_items
            if _matches_district_or_up(it.get("headline") or "", clean_loc)
        ]
    else:
        selected = list(index_items)

    to_fetch = selected[:MAX_DETAIL_FETCHES]
    alerts: List[OfficialAlertItem] = []

    async with httpx.AsyncClient(timeout=15.0, headers=headers, follow_redirects=True) as client:
        async def _fetch_one(entry: Dict[str, Optional[str]]) -> OfficialAlertItem:
            ident = str(entry["identifier"])
            detail_url = str(entry.get("source_url") or f"{SACHET_DETAIL_URL}?identifier={ident}")
            req_headers = dict(headers)
            cached_cap = _CAP_ETAG_CACHE.get(ident)
            if cached_cap:
                req_headers["If-None-Match"] = cached_cap[0]
            try:
                r = await client.get(detail_url, headers=req_headers)
                if r.status_code == 304 and cached_cap:
                    item = cached_cap[1]
                    exp_dt = _parse_any_datetime(item.expires_at)
                    return item.model_copy(update={"is_expired": (exp_dt <= now) if exp_dt else None})
                r.raise_for_status()
                item = parse_cap_xml(r.text, detail_url, now_utc=now)
                etag = r.headers.get("etag")
                if etag:
                    _CAP_ETAG_CACHE[ident] = (etag, item)
                return item
            except (httpx.HTTPError, ET.ParseError, ValueError):
                # Honest partial fallback from index listing without inventing missing CAP fields
                return OfficialAlertItem(
                    identifier=ident,
                    headline=entry.get("headline"),
                    sent_at=entry.get("sent_at"),
                    source_url=detail_url,
                    detail_parsed=False,
                    is_official_incoming=True,
                )

        if to_fetch:
            alerts = list(await asyncio.gather(*(_fetch_one(it) for it in to_fetch)))

    # Mark exact district match
    final_alerts: List[OfficialAlertItem] = []
    for item in alerts:
        blob = " ".join(filter(None, [item.headline, item.description, item.area_desc, item.issuing_authority]))
        matched = _matches_district_or_up(blob, clean_loc) if clean_loc else True
        final_alerts.append(item.model_copy(update={"matches_location": matched}))

    active_count = sum(1 for a in final_alerts if a.is_expired is False)
    expired_count = sum(1 for a in final_alerts if a.is_expired is True)

    if is_stale:
        feed_status: Literal["live", "no_active_alerts", "stale", "unavailable"] = "stale"
    elif active_count == 0 and len(final_alerts) == 0:
        feed_status = "no_active_alerts"
    else:
        feed_status = "live"

    return OfficialAlertsFeedResponse(
        feed_status=feed_status,
        scope=scope,
        location_filter=clean_loc,
        last_checked_at=now.isoformat(),
        newest_alert_at=newest_dt.isoformat() if newest_dt else None,
        total_feed_items=len(index_items),
        matched_count=len(final_alerts),
        active_count=active_count,
        expired_count=expired_count,
        alerts=final_alerts,
    )
