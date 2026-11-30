"""한국환경공단 에어코리아 대기오염정보 — 측정소별 실시간 측정정보 (공공데이터포털).

    GET https://apis.data.go.kr/B552584/ArpltnInforInqireSvc/getMsrstnAcctoRltmMesureDnsty
        ?serviceKey=..&returnType=json&stationName=중구&dataTerm=MONTH&ver=1.5&numOfRows=..

날짜를 지정해 조회할 수 없다. 지금부터 거슬러 dataTerm(DAILY 24시간 · MONTH 한 달 · 3MONTH 석 달) 만큼을
최신순으로 돌려준다. 그래서 수집 대상 날짜가 들어가는 가장 짧은 기간을 받아 그날 행만 남긴다.
석 달보다 오래된 날짜는 이 API로 받을 수 없다.

랜딩 존에는 응답 원본 대신 대상 날짜 행만 남긴 JSON을 저장한다. 원본을 그대로 두면 하루 수집마다
한 달 치(측정소당 약 720행)가 쌓인다.

시각(dataTime)은 1시~24시 표기다. "2026-11-29 24:00"은 11-29의 마지막 시간(11-30 00:00)이며
에어코리아 일평균도 1시~24시로 낸다. 그래서 대상 날짜 접두어로 고르면 그날 24시간이 정확히 잡힌다.

값은 확정 전 실시간 자료다. 점검·장애 시간은 값이 "-"이고 *Flag에 사유가 온다.
같은 클라이언트 인스턴스는 측정소 × dataTerm 응답을 기억한다. 여러 날짜를 한 번에 backfill할 때
(scripts/backfill_bulk.py) 측정소마다 한 번만 호출하기 위해서다 (개발 계정은 하루 호출 한도가 작다).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx

from swl.clients.base import Page
from swl.clients.datagokr import gateway_error
from swl.errors import DataNotReady, SourceError
from swl.sources import Source

BASE_URL = "https://apis.data.go.kr/B552584/ArpltnInforInqireSvc"
API_VERSION = "1.5"  # 1.3부터 stationName·mangName, 1.5부터 stationCode가 응답에 들어온다
PAGE_SIZE = 3000  # 3MONTH가 약 2,200행이라 한 페이지에 다 받는다
KST = ZoneInfo("Asia/Seoul")

# (dataTerm, 오늘 기준 며칠 전까지 확실히 들어가는가). 경계에서 하루씩 여유를 둔다.
TERMS = (("MONTH", 28), ("3MONTH", 89))

_OK = "00"


def pick_term(target: date, today: date) -> str:
    days_ago = (today - target).days
    for term, covers in TERMS:
        if days_ago <= covers:
            return term
    raise SourceError(f"{target}: {days_ago} days ago — 에어코리아 실시간 API는 약 석 달 전까지만 제공한다")


class AirKoreaStationClient:
    def __init__(self, key: str, http: httpx.Client | None = None, today: date | None = None):
        if not key:
            raise SourceError("AIRKOREA_SERVICE_KEY is empty")
        self.key = key
        self.http = http or httpx.Client(timeout=60)
        self.today = today
        self._cache: dict[tuple[str, str, str], list[dict]] = {}

    def fetch_source(self, source: Source, target: date) -> Iterator[Page]:
        stations = source.params.get("stations") or []
        if not stations:
            raise SourceError(f"{source.name}: params.stations is empty")
        today = self.today or datetime.now(KST).date()
        if target >= today:
            raise DataNotReady(f"{source.name} {target}: 하루가 끝나야 24시 자료가 나온다")
        term = pick_term(target, today)
        prefix = target.isoformat()

        pages = []
        for number, station in enumerate(stations, start=1):
            rows = [r for r in self._station_rows(source.service, station, term) if r["dataTime"].startswith(prefix)]
            body = json.dumps({"stationName": station, "date": prefix, "items": rows}, ensure_ascii=False)
            pages.append(Page(number=number, body=body.encode(), rows=rows, total=len(rows)))
        if not any(p.rows for p in pages):
            raise DataNotReady(f"{source.name} {target}: no rows for any station (dataTerm={term})")
        yield from pages

    def _station_rows(self, service: str, station: str, term: str) -> list[dict]:
        cache_key = (service, station, term)
        if cache_key not in self._cache:
            self._cache[cache_key] = self._request(service, station, term)
        return self._cache[cache_key]

    def _request(self, service: str, station: str, term: str) -> list[dict]:
        resp = self.http.get(
            f"{BASE_URL}/{service}",
            params={
                "serviceKey": self.key,
                "returnType": "json",
                "stationName": station,
                "dataTerm": term,
                "ver": API_VERSION,
                "numOfRows": PAGE_SIZE,
                "pageNo": 1,
            },
        )
        resp.raise_for_status()
        try:
            data = resp.json()
        except ValueError as exc:
            # 인증키 오류 등은 XML(OpenAPI_ServiceResponse)로 온다
            raise SourceError(f"{service} {station}: non-JSON response: {resp.text[:200]}") from exc
        if err := gateway_error(data):
            raise SourceError(f"{service} {station}: {err}")

        header = data["response"]["header"]
        if header.get("resultCode") != _OK:
            raise SourceError(f"{service} {station}: {header.get('resultCode')} {header.get('resultMsg')}")
        body = data["response"].get("body") or {}
        rows = body.get("items") or []  # 다른 포털 API와 달리 items가 바로 배열이다
        total = int(body.get("totalCount", 0))
        if total > len(rows):
            raise SourceError(f"{service} {station}: {total} rows exceed one page ({PAGE_SIZE})")
        return rows

    @staticmethod
    def rows_from_body(body: bytes) -> list[dict]:
        return json.loads(body)["items"]
