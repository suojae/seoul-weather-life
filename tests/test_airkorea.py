from datetime import date

import httpx
import pytest

from swl.clients.airkorea import AirKoreaStationClient, pick_term
from swl.errors import DataNotReady, SourceError
from swl.sources import Source

TODAY = date(2026, 11, 30)


def _source(stations=("중구", "종로구")):
    return Source(
        name="airkorea_station_hourly",
        description="",
        client="airkorea_station",
        service="getMsrstnAcctoRltmMesureDnsty",
        lag_days=1,
        schedule="0 7 * * *",
        raw_table="raw.airkorea_station_hourly",
        params={"stations": list(stations)},
    )


def _rows(station, days):
    """days 날짜마다 1시~24시 24행. 실제 응답처럼 최신순."""
    rows = [
        {"stationName": station, "dataTime": f"{d} {h:02d}:00", "pm10Value": "40"} for d in days for h in range(1, 25)
    ]
    return list(reversed(rows))


def _resp(items, code="00"):
    return {
        "response": {
            "header": {"resultCode": code, "resultMsg": "NORMAL_CODE"},
            "body": {"items": items, "totalCount": len(items)},
        }
    }


def _client(handler):
    return AirKoreaStationClient("KEY", http=httpx.Client(transport=httpx.MockTransport(handler)), today=TODAY)


def test_pick_term_uses_shortest_window_that_covers_target():
    assert pick_term(date(2026, 11, 29), TODAY) == "MONTH"
    assert pick_term(date(2026, 11, 2), TODAY) == "MONTH"
    assert pick_term(date(2026, 9, 3), TODAY) == "3MONTH"
    with pytest.raises(SourceError):
        pick_term(date(2026, 8, 1), TODAY)


def test_keeps_only_target_day_including_hour_24():
    seen = []

    def handler(request):
        p = request.url.params
        seen.append((p["stationName"], p["dataTerm"], p["returnType"], p["ver"]))
        return httpx.Response(200, json=_resp(_rows(p["stationName"], ["2026-11-28", "2026-11-29", "2026-11-30"])))

    pages = list(_client(handler).fetch_source(_source(), date(2026, 11, 29)))

    assert seen == [("중구", "MONTH", "json", "1.5"), ("종로구", "MONTH", "json", "1.5")]
    assert [p.number for p in pages] == [1, 2]
    times = sorted(r["dataTime"] for r in pages[0].rows)
    assert len(times) == 24 and times[0] == "2026-11-29 01:00" and times[-1] == "2026-11-29 24:00"
    # 랜딩에 저장하는 본문도 대상 날짜 행만 담는다
    assert AirKoreaStationClient.rows_from_body(pages[1].body) == pages[1].rows
    assert pages[1].rows[0]["stationName"] == "종로구"


def test_reuses_station_response_across_dates():
    calls = []

    def handler(request):
        calls.append(request.url.params["stationName"])
        return httpx.Response(200, json=_resp(_rows(request.url.params["stationName"], ["2026-11-27", "2026-11-28"])))

    client = _client(handler)
    for day in (date(2026, 11, 27), date(2026, 11, 28)):
        list(client.fetch_source(_source(stations=("중구",)), day))

    assert calls == ["중구"]


def test_today_or_missing_day_is_not_ready():
    def handler(request):
        return httpx.Response(200, json=_resp(_rows(request.url.params["stationName"], ["2026-11-28"])))

    with pytest.raises(DataNotReady):
        list(_client(handler).fetch_source(_source(), TODAY))
    with pytest.raises(DataNotReady):
        list(_client(handler).fetch_source(_source(), date(2026, 11, 29)))


def test_error_code_and_gateway_error_raise():
    def bad_code(request):
        return httpx.Response(200, json=_resp([], code="30"))

    def gateway(request):
        return httpx.Response(
            200,
            json={"OpenAPI_ServiceResponse": {"cmmMsgHeader": {"errMsg": "SERVICE ERROR", "returnReasonCode": "30"}}},
        )

    for handler in (bad_code, gateway):
        with pytest.raises(SourceError):
            list(_client(handler).fetch_source(_source(), date(2026, 11, 29)))


def test_requires_key_and_stations():
    with pytest.raises(SourceError):
        AirKoreaStationClient("")
    with pytest.raises(SourceError):
        list(_client(lambda r: httpx.Response(200)).fetch_source(_source(stations=()), date(2026, 11, 29)))
