import json
from datetime import date

import httpx
import pytest

from swl.clients.geojson import GeoJsonClient
from swl.errors import SourceError
from swl.sources import Source

URL = "https://example.test/dong.geojson"


def _source(url=URL):
    return Source(
        name="admdong_boundary",
        description="",
        client="geojson",
        service="admdongkor",
        lag_days=0,
        schedule="0 6 1 * *",
        raw_table="raw.admdong_boundary",
        kind="reference",
        params={"url": url},
    )


def _fc(n):
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {"adm_cd": f"1101053{i}"},
                "geometry": {"type": "MultiPolygon", "coordinates": []},
            }
            for i in range(n)
        ],
    }


def test_whole_file_is_one_page_and_features_are_rows():
    def handler(request):
        assert str(request.url) == URL
        return httpx.Response(200, content=json.dumps(_fc(3)).encode())

    pages = list(
        GeoJsonClient(http=httpx.Client(transport=httpx.MockTransport(handler))).fetch_source(
            _source(), date(2026, 12, 1)
        )
    )

    assert len(pages) == 1 and pages[0].total == 3
    assert [f["properties"]["adm_cd"] for f in GeoJsonClient.rows_from_body(pages[0].body)] == [
        "11010530",
        "11010531",
        "11010532",
    ]


@pytest.mark.parametrize(
    "body", [b"<html>not found</html>", json.dumps({"type": "FeatureCollection", "features": []}).encode()]
)
def test_rejects_non_geojson_or_empty(body):
    client = GeoJsonClient(
        http=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=body)))
    )
    with pytest.raises(SourceError):
        list(client.fetch_source(_source(), date(2026, 12, 1)))
