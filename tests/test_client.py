import json

import requests

from sports_data.client import OpenLigaDBClient


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class FakeSession(requests.Session):
    def __init__(self, payload):
        super().__init__()
        self.payload = payload
        self.calls = []

    def get(self, url, timeout=None):
        self.calls.append(url)
        return FakeResponse(self.payload)


def test_client_caches_and_builds_urls(tmp_path):
    session = FakeSession([{"ok": True}])
    client = OpenLigaDBClient(cache_dir=tmp_path, min_interval_seconds=0, session=session)
    assert client.match_data("bl1", 2025) == [{"ok": True}]
    assert client.match_data("bl1", 2025) == [{"ok": True}]  # served from cache
    assert session.calls == ["https://api.openligadb.de/getmatchdata/bl1/2025"]
    assert client.league_table("bl1", 2025) == [{"ok": True}]
    assert session.calls[-1].endswith("/getbltable/bl1/2025")
