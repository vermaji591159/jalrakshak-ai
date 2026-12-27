"""
JalRakshak GeoShield — Incoming Official NDMA SACHET CAP/RSS Alert Reader Tests

All fixtures are offline snapshots modeled on real 2026-12-27 NDMA SACHET responses.
Zero live network calls, zero fabricated alerts.
"""

import asyncio
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import httpx
import pytest

from app.main import app
from app.services import official_alerts as oa
from app.services.official_alerts import (
    fetch_official_alerts,
    parse_cap_xml,
    parse_sachet_index,
)

_SAMPLE_HTML_INDEX = """
<html><body><dl>
<dd><a href="https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=1798360742231013">Dense Fog is possible to occur at few places over Ambedkar Nagar, Gorakhpur, Mau in next 24 hours.</a></dd>
<dt><br><span class="comments">Sun, 27 Dec 2026 08:42:44 GMT</span></dt>
<dd><a href="https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=1798373075525036">Light Thunderstorm over Ludhiana, Patiala in next 3 hours.</a></dd>
<dt><br><span class="comments">Sun, 27 Dec 2026 12:10:03 GMT</span></dt>
</dl></body></html>
"""

_SAMPLE_RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>NDMA SACHET</title>
<item>
  <title>Heavy rain possible over Gorakhpur</title>
  <link>https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=999001</link>
  <pubDate>Sun, 27 Dec 2026 12:00:00 GMT</pubDate>
</item>
</channel></rss>
"""

_SAMPLE_CAP_XML = """<cap:alert xmlns:cap="urn:oasis:names:tc:emergency:cap:1.2">
<cap:identifier>IN-1798360742231013_13</cap:identifier>
<cap:sender>Uttar-Pradesh-SDMA</cap:sender>
<cap:sent>2026-12-27T14:12:44+05:30</cap:sent>
<cap:status>Actual</cap:status>
<cap:msgType>Update</cap:msgType>
<cap:scope>Public</cap:scope>
<cap:info>
<cap:language>en-IN</cap:language>
<cap:category>Met</cap:category>
<cap:event>Dense Fog</cap:event>
<cap:urgency>Future</cap:urgency>
<cap:severity>Severe</cap:severity>
<cap:certainty>Possible</cap:certainty>
<cap:effective>2026-12-27T13:52:00+05:30</cap:effective>
<cap:expires>2026-12-28T13:52:00+05:30</cap:expires>
<cap:headline>Dense Fog is possible to occur at few places over Gorakhpur in next 24 hours.</cap:headline>
<cap:description/>
<cap:instruction>Please follow SDMA guidelines.</cap:instruction>
<cap:area>
<cap:areaDesc>14 districts of Uttar Pradesh</cap:areaDesc>
<cap:geocode><cap:valueName>LGD District Code</cap:valueName><cap:value>148</cap:value></cap:geocode>
</cap:area>
</cap:info>
</cap:alert>
"""


def test_parse_sachet_index_supports_html_and_rss_xml():
    html_items = parse_sachet_index(_SAMPLE_HTML_INDEX)
    assert len(html_items) == 2
    assert html_items[0]["identifier"] == "1798360742231013"
    assert "Gorakhpur" in (html_items[0]["headline"] or "")
    assert html_items[0]["sent_at"] == "Sun, 27 Dec 2026 08:42:44 GMT"

    rss_items = parse_sachet_index(_SAMPLE_RSS_XML)
    assert len(rss_items) == 1
    assert rss_items[0]["identifier"] == "999001"
    assert rss_items[0]["sent_at"] == "Sun, 27 Dec 2026 12:00:00 GMT"


def test_parse_cap_xml_extracts_fields_expiry_and_rejects_doctype():
    url = "https://sachet.ndma.gov.in/cap_public_website/FetchXMLFile?identifier=1798360742231013"
    active = parse_cap_xml(_SAMPLE_CAP_XML, url, now_utc=datetime(2026, 12, 27, 13, 0, tzinfo=timezone.utc))
    assert active.identifier == "IN-1798360742231013_13"
    assert active.event == "Dense Fog"
    assert active.issuing_authority == "Uttar-Pradesh-SDMA"
    assert active.area_desc == "14 districts of Uttar Pradesh"
    assert active.language == "en-IN"
    assert active.severity == "Severe"
    assert active.instructions == "Please follow SDMA guidelines."
    assert active.description is None  # Empty tag stays None
    assert active.lgd_district_codes == ["148"]
    assert active.is_expired is False
    assert active.is_official_incoming is True

    expired = parse_cap_xml(_SAMPLE_CAP_XML, url, now_utc=datetime(2026, 12, 29, 0, 0, tzinfo=timezone.utc))
    assert expired.is_expired is True

    with pytest.raises(ValueError, match="DOCTYPE"):
        parse_cap_xml("<!DOCTYPE foo><cap:alert/>", url)


def test_official_alerts_unavailable_stale_empty_and_mocked_live_etag():
    oa._FEED_CACHE.clear()
    oa._CAP_ETAG_CACHE.clear()

    # 1. Offline failure -> unavailable with error_detail, zero invented alerts
    with patch("app.services.official_alerts.httpx.AsyncClient") as client:
        client.return_value.__aenter__.return_value.get = _async_exc(httpx.ConnectError("offline"))
        res = asyncio.run(fetch_official_alerts("gorakhpur"))
    assert res.feed_status == "unavailable"
    assert res.is_official_source is True
    assert res.is_model_estimate is False
    assert res.alerts == []
    assert "ConnectError" in (res.error_detail or "")

    # 2. Empty feed -> no_active_alerts
    oa._FEED_CACHE.clear()
    with patch("app.services.official_alerts.httpx.AsyncClient") as client:
        client.return_value.__aenter__.return_value.get = _async_resp("<html><body></body></html>")
        res = asyncio.run(fetch_official_alerts("gorakhpur"))
    assert res.feed_status == "no_active_alerts"
    assert res.total_feed_items == 0

    # 3. Stale feed (old timestamp) -> feed_status == "stale"
    oa._FEED_CACHE.clear()
    stale_html = _SAMPLE_HTML_INDEX.replace("27 Dec 2026", "20 Dec 2026")
    with patch("app.services.official_alerts.httpx.AsyncClient") as client:
        async def _stale_get(url, headers=None):
            r = MagicMock()
            r.status_code = 200
            r.headers = {}
            r.raise_for_status = MagicMock()
            r.text = stale_html if "rss_india.xml" in url else _SAMPLE_CAP_XML
            return r
        client.return_value.__aenter__.return_value.get = _stale_get
        res = asyncio.run(fetch_official_alerts("gorakhpur"))
    assert res.feed_status == "stale"

    # 4. Live flow through FastAPI endpoint + ETag cache population
    oa._FEED_CACHE.clear()
    oa._CAP_ETAG_CACHE.clear()
    now_rfc = datetime.now(timezone.utc).strftime("%a, %d %b %Y %H:%M:%S GMT")
    live_html = _SAMPLE_HTML_INDEX.replace("Sun, 27 Dec 2026 08:42:44 GMT", now_rfc)

    with patch("app.services.official_alerts.httpx.AsyncClient") as client:
        async def _live_get(url, headers=None):
            r = MagicMock()
            r.raise_for_status = MagicMock()
            if "rss_india.xml" in url:
                r.status_code = 200
                r.headers = {}
                r.text = live_html
            else:
                r.status_code = 200
                r.headers = {"etag": '"abc123"'}
                r.text = _SAMPLE_CAP_XML
            return r
        client.return_value.__aenter__.return_value.get = _live_get
        resp = TestClient(app).get("/api/v1/geoshield/official-alerts?location=gorakhpur")
    assert resp.status_code == 200
    body = resp.json()
    assert body["feed_status"] == "live"
    assert body["matched_count"] == 1
    assert body["alerts"][0]["event"] == "Dense Fog"
    assert body["alerts"][0]["issuing_authority"] == "Uttar-Pradesh-SDMA"
    assert "1798360742231013" in oa._CAP_ETAG_CACHE
    oa._FEED_CACHE.clear()
    oa._CAP_ETAG_CACHE.clear()


def _async_exc(exc):
    async def _fn(*args, **kwargs):
        raise exc
    return _fn


def _async_resp(text: str):
    async def _fn(*args, **kwargs):
        r = MagicMock()
        r.status_code = 200
        r.headers = {}
        r.text = text
        r.raise_for_status = MagicMock()
        return r
    return _fn
