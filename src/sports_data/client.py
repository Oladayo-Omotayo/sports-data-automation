"""Polite, resilient client for the public OpenLigaDB API.

Design choices that matter in production scraping/automation work:
- a descriptive User-Agent so the provider can identify the traffic;
- retries with exponential backoff on transient failures only (429/5xx);
- a minimum interval between requests (rate-limit courtesy);
- an on-disk JSON cache with a TTL, so re-runs do not re-hit the API;
- structured logging instead of print statements.
Only public, documented endpoints are used. No login, no access-control
bypass, no personal data.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)
BASE_URL = "https://api.openligadb.de"
USER_AGENT = "sports-data-automation/2.0 (portfolio project; contact via GitHub)"


class OpenLigaDBClient:
    """Minimal client for OpenLigaDB match and table endpoints."""

    def __init__(self, cache_dir: Path | str = "data/cache", cache_ttl_seconds: int = 3600,
                 min_interval_seconds: float = 1.0, timeout: float = 30.0,
                 session: requests.Session | None = None):
        self.cache_dir = Path(cache_dir)
        self.cache_ttl = cache_ttl_seconds
        self.min_interval = min_interval_seconds
        self.timeout = timeout
        self._last_request_at = 0.0
        self.session = session or self._build_session()

    @staticmethod
    def _build_session() -> requests.Session:
        session = requests.Session()
        retry = Retry(total=4, backoff_factor=1.0,
                      status_forcelist=(429, 500, 502, 503, 504),
                      allowed_methods=frozenset({"GET"}),
                      respect_retry_after_header=True)
        adapter = HTTPAdapter(max_retries=retry)
        session.mount("https://", adapter)
        session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
        return session

    def _cache_path(self, url: str) -> Path:
        return self.cache_dir / (hashlib.sha256(url.encode()).hexdigest()[:16] + ".json")

    def _get_json(self, path: str):
        url = f"{BASE_URL}{path}"
        cache_file = self._cache_path(url)
        if cache_file.exists() and time.time() - cache_file.stat().st_mtime < self.cache_ttl:
            log.info("cache hit %s", url)
            return json.loads(cache_file.read_text(encoding="utf-8"))
        wait = self.min_interval - (time.time() - self._last_request_at)
        if wait > 0:
            time.sleep(wait)
        log.info("GET %s", url)
        response = self.session.get(url, timeout=self.timeout)
        self._last_request_at = time.time()
        response.raise_for_status()
        payload = response.json()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(payload), encoding="utf-8")
        return payload

    def match_data(self, league: str = "bl1", season: int = 2025) -> list[dict]:
        """All fixtures/results for a league season, e.g. Bundesliga 2025/26."""
        return self._get_json(f"/getmatchdata/{league}/{season}")

    def league_table(self, league: str = "bl1", season: int = 2025) -> list[dict]:
        """The provider's official league table for reconciliation."""
        return self._get_json(f"/getbltable/{league}/{season}")
