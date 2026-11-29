from datetime import date

import httpx
import pytest

from swl.clients.kasi import KasiHolidayClient
from swl.errors import SourceError
from swl.sources import Source


def _source(**params):
    return Source(
        name="kasi_holidays",
        description="",
        client="kasi_holidays",
        service="getRestDeInfo",
        lag_days=0,
        schedule="0 6 * * 1",
        raw_table="raw.kasi_holidays",
        kind="reference",
        params=params,
    )


def _ok(items):
    body = {"items": {"item": items} if items else "", "totalCount": len(items)}
    return {"response": {"header": {"resultCode": "00", "resultMsg": "NORMAL SERVICE."}, "body": body}}


def _client(handler):
    return KasiHolidayClient("KEY", http=httpx.Client(transport=httpx.MockTransport(handler)))


def test_fetches_one_page_per_year_in_range():
    years = []

    def handler(request):
        year = int(request.url.params["solYear"])
        years.append(year)
        if year == 2027:
            return httpx.Response(200, json=_ok([]))  # 아직 발표 전: 빈 결과
        if year == 2025:  # 한 건이면 item이 dict로 온다
            return httpx.Response(200, json=_ok({"locdate": 20251225, "dateName": "기독탄신일", "isHoliday": "Y"}))
        return httpx.Response(
            200, json=_ok([{"locdate": 20261003, "isHoliday": "Y"}, {"locdate": 20261005, "isHoliday": "Y"}])
        )

    pages = list(_client(handler).fetch_source(_source(years_back=1, years_ahead=1), date(2026, 11, 30)))

    assert years == [2025, 2026, 2027]
    assert [p.number for p in pages] == [1, 2, 3]
    assert [len(p.rows) for p in pages] == [1, 2, 0]
    assert KasiHolidayClient.rows_from_body(pages[0].body) == [
        {"locdate": 20251225, "dateName": "기독탄신일", "isHoliday": "Y"}
    ]


def test_unregistered_key_is_an_error():
    err = {
        "OpenAPI_ServiceResponse": {
            "cmmMsgHeader": {
                "errMsg": "SERVICE_KEY_IS_NOT_REGISTERED_ERROR",
                "returnAuthMsg": "등록되지 않은 서비스키",
                "returnReasonCode": "30",
            }
        }
    }
    with pytest.raises(SourceError, match="NOT_REGISTERED"):
        list(_client(lambda r: httpx.Response(200, json=err)).fetch_source(_source(), date(2026, 11, 30)))
