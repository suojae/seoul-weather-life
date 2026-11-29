"""URL 하나로 공개된 GeoJSON 파일 (예: 행정동 경계).

파일 전체를 한 페이지로 랜딩 존에 그대로 저장하고, 적재할 때 Feature 하나를 레코드 한 행으로 푼다.
URL은 conf/sources.yml의 params.url로 받는다. 버전이 들어간 URL을 고정해 두고, 경계가 바뀌면 URL을 올린다.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date

import httpx

from swl.clients.base import Page
from swl.errors import SourceError
from swl.sources import Source


class GeoJsonClient:
    def __init__(self, http: httpx.Client | None = None):
        self.http = http or httpx.Client(timeout=120, follow_redirects=True)

    def fetch_source(self, source: Source, target: date) -> Iterator[Page]:
        url = source.params.get("url")
        if not url:
            raise SourceError(f"{source.name}: params.url is empty")
        resp = self.http.get(url)
        resp.raise_for_status()
        rows = self._features(source.name, resp.content)
        yield Page(number=1, body=resp.content, rows=rows, total=len(rows))

    @staticmethod
    def rows_from_body(body: bytes) -> list[dict]:
        return GeoJsonClient._features("geojson", body)

    @staticmethod
    def _features(name: str, body: bytes) -> list[dict]:
        try:
            data = json.loads(body)
        except ValueError as exc:
            raise SourceError(f"{name}: not JSON: {body[:200]!r}") from exc
        if data.get("type") != "FeatureCollection" or not data.get("features"):
            raise SourceError(f"{name}: expected a non-empty FeatureCollection")
        return data["features"]
