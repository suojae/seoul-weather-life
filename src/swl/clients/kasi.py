"""한국천문연구원 특일 정보 — 공휴일 (공공데이터포털).

    GET https://apis.data.go.kr/B090041/openapi/service/SpcdeInfoService/getRestDeInfo
        ?serviceKey=..&_type=json&solYear=YYYY&numOfRows=..

공휴일은 몇 년 치 전체를 매번 다시 받는 기준 정보다. 대체공휴일·임시공휴일이 연중에 추가되기 때문이다.
수집 대상 날짜(dt)는 스냅샷 날짜이고, 받는 연도는 그 해 기준 years_back ~ years_ahead 범위다.
아직 발표되지 않은 연도는 빈 결과가 온다 (오류 아님).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date

import httpx

from swl.clients.base import Page
from swl.clients.datagokr import gateway_error, items
from swl.errors import SourceError
from swl.sources import Source

BASE_URL = "https://apis.data.go.kr/B090041/openapi/service/SpcdeInfoService"
PAGE_SIZE = 100  # 한 해 공휴일은 20건 남짓

_OK = "00"


class KasiHolidayClient:
    def __init__(self, key: str, http: httpx.Client | None = None):
        if not key:
            raise SourceError("KMA_SERVICE_KEY is empty (특일 정보도 같은 공공데이터포털 키를 쓴다)")
        self.key = key
        self.http = http or httpx.Client(timeout=30)

    def fetch_source(self, source: Source, target: date) -> Iterator[Page]:
        back = int(source.params.get("years_back", 1))
        ahead = int(source.params.get("years_ahead", 1))
        for number, year in enumerate(range(target.year - back, target.year + ahead + 1), start=1):
            yield self.fetch_year(source.service, year, number)

    def fetch_year(self, service: str, year: int, number: int = 1) -> Page:
        resp = self.http.get(
            f"{BASE_URL}/{service}",
            params={"serviceKey": self.key, "_type": "json", "solYear": year, "numOfRows": PAGE_SIZE},
        )
        resp.raise_for_status()
        try:
            data = resp.json()
        except ValueError as exc:
            raise SourceError(f"{service} {year}: non-JSON response: {resp.text[:200]}") from exc
        if err := gateway_error(data):
            raise SourceError(f"{service} {year}: {err}")

        header = data["response"]["header"]
        if header.get("resultCode") != _OK:
            raise SourceError(f"{service} {year}: {header.get('resultCode')} {header.get('resultMsg')}")
        body = data["response"].get("body", {})
        total = int(body.get("totalCount", 0))
        if total > PAGE_SIZE:
            raise SourceError(f"{service} {year}: {total} rows exceed one page ({PAGE_SIZE})")
        return Page(number=number, body=resp.content, rows=items(body), total=total)

    @staticmethod
    def rows_from_body(body: bytes) -> list[dict]:
        return items(json.loads(body)["response"].get("body", {}))
