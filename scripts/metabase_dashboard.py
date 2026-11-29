"""Metabase에 웨어하우스 연결과 '서울 날씨 영향' 대시보드를 코드로 만든다.

    make metabase        # = python3 scripts/metabase_dashboard.py

몇 번 실행해도 같은 결과다. 이름으로 찾아 있으면 고치고 없으면 만든다.
UI에서 고친 질문·배치는 다시 실행하면 이 파일 내용으로 돌아간다. 바꿀 것은 여기서 바꾼다.

필요한 것 (.env):
    METABASE_API_KEY     Metabase 관리자 설정 › 인증 › API 키 (Admin 그룹)
    BI_READER_PASSWORD   웨어하우스 읽기 전용 계정 (make init이 만든다)
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MB_URL = os.environ.get("METABASE_URL", "http://localhost:3000")
DB_NAME = "Warehouse"
COLLECTION = "서울 날씨 영향"
DASHBOARD = "서울 날씨 영향: 비 온 날 따릉이·지하철"
MART = "marts.mart_weather_impact"

# 모든 질문이 받는 선택 필터. 대시보드의 '구' 필터와 잇는다.
GU_FILTER = "[[and gu_name = {{gu}}]]"
GU_TAG = {"gu": {"id": "gu", "name": "gu", "display-name": "구", "type": "text"}}

# 서울시 전체 증감률은 행정동별 증감률을 평균하지 않고 sum(실제) / sum(평소) − 1로 낸다.
# 실제·평소가 둘 다 있는 행만 쓴다.
BIKE = (
    "round(100 * (sum(bike_rides) filter (where bike_baseline is not null)"
    " / nullif(sum(bike_baseline) filter (where bike_rides is not null), 0) - 1), 1)"
)
SUBWAY = (
    "round(100 * (sum(subway_riders) filter (where subway_baseline is not null)"
    " / nullif(sum(subway_baseline) filter (where subway_riders is not null), 0) - 1), 1)"
)

PCT = {"suffix": "%", "decimals": 1}


def col(name: str) -> str:
    return json.dumps(["name", name], ensure_ascii=False, separators=(",", ":"))


def daily_combo(prefix: str, actual: str) -> dict:
    """일별 실제 vs 평소 (선) + 강수량 (막대, 오른쪽 축)."""
    return {
        "display": "combo",
        "sql": (
            'select date_day as "날짜",\n'
            '       max(precipitation_mm) as "강수량(mm)",\n'
            f'       sum({actual}) filter (where {prefix}_baseline is not null) as "실제",\n'
            f'       round(sum({prefix}_baseline) filter (where {actual} is not null)) as "평소"\n'
            f"from {MART}\nwhere true {GU_FILTER}\n"
            "group by 1 order by 1"
        ),
        "viz": {
            "graph.dimensions": ["날짜"],
            "graph.metrics": ["실제", "평소", "강수량(mm)"],
            "series_settings": {
                "실제": {"display": "line"},
                "평소": {"display": "line", "line.style": "dashed"},
                "강수량(mm)": {"display": "bar", "axis": "right"},
            },
        },
    }


CARDS = {
    "kpi_bike": {
        "name": "비 온 날 따릉이 (평소 대비)",
        "display": "scalar",
        "sql": f"select {BIKE} as \"따릉이 증감률\"\nfrom {MART}\nwhere weather_type_code = 'rain' {GU_FILTER}",
        "viz": {"column_settings": {col("따릉이 증감률"): PCT}},
    },
    "kpi_subway": {
        "name": "비 온 날 지하철 (평소 대비)",
        "display": "scalar",
        "sql": f"select {SUBWAY} as \"지하철 증감률\"\nfrom {MART}\nwhere weather_type_code = 'rain' {GU_FILTER}",
        "viz": {"column_settings": {col("지하철 증감률"): PCT}},
    },
    "kpi_days": {
        "name": "비 온 날 수",
        "display": "scalar",
        "sql": (
            "select count(distinct date_day) filter (where weather_type_code = 'rain') as \"비 온 날\"\n"
            f"from {MART}\nwhere true {GU_FILTER}"
        ),
        "viz": {"column_settings": {col("비 온 날"): {"suffix": "일"}}},
    },
    "bike_daily": {"name": "따릉이 일별 이용: 실제 vs 평소", **daily_combo("bike", "bike_rides")},
    "subway_daily": {"name": "지하철 일별 승하차: 실제 vs 평소", **daily_combo("subway", "subway_riders")},
    "by_daykind": {
        "name": "평일·주말별 비 온 날 증감률",
        "display": "bar",
        "sql": (
            "select case when day_group in ('토', '일·공휴일') then '주말·공휴일' else '평일' end as \"구분\",\n"
            f'       {BIKE} as "따릉이",\n'
            f'       {SUBWAY} as "지하철"\n'
            f"from {MART}\nwhere weather_type_code = 'rain' {GU_FILTER}\n"
            "group by 1 order by 1 desc"
        ),
        "viz": {
            "graph.dimensions": ["구분"],
            "graph.metrics": ["따릉이", "지하철"],
            "graph.show_values": True,
            "graph.y_axis.title_text": "평소 대비 증감률 (%)",
            "column_settings": {col("따릉이"): PCT, col("지하철"): PCT},
        },
    },
    "by_gu": {
        "name": "구별 비 온 날 증감률",
        "display": "bar",  # row 차트는 높이에 안 들어가는 구를 '기타'로 합쳐 버린다
        "sql": (
            'select gu_name as "구",\n'
            f'       {BIKE} as "따릉이",\n'
            f'       {SUBWAY} as "지하철"\n'
            f"from {MART}\nwhere weather_type_code = 'rain' {GU_FILTER}\n"
            "group by 1 order by 2"
        ),
        "viz": {
            "graph.dimensions": ["구"],
            "graph.metrics": ["따릉이", "지하철"],
            "graph.show_values": True,
            "graph.max_categories_enabled": False,  # 켜 두면 일부 구를 '기타'로 더해 증감률이 엉터리가 된다
            "graph.x_axis.axis_enabled": "rotate-90",
            "column_settings": {col("따릉이"): PCT, col("지하철"): PCT},
        },
    },
    "rain_days": {
        "name": "비 온 날 목록",
        "display": "table",
        "sql": (
            'select date_day as "날짜",\n'
            '       weekday_name as "요일",\n'
            '       holiday_name as "공휴일",\n'
            '       max(precipitation_mm) as "강수량(mm)",\n'
            '       max(daytime_precipitation_mm) as "07~21시 강수량(mm)",\n'
            f'       {BIKE} as "따릉이 증감률",\n'
            f'       {SUBWAY} as "지하철 증감률",\n'
            '       max(bike_baseline_days) as "평소 기준 맑은 날 수"\n'
            f"from {MART}\nwhere weather_type_code = 'rain' {GU_FILTER}\n"
            "group by 1, 2, 3 order by 1 desc"
        ),
        "viz": {"column_settings": {col("따릉이 증감률"): PCT, col("지하철 증감률"): PCT}},
    },
}

INTRO = (
    "**평소 대비**: 같은 행정동 · 같은 달 · 같은 요일의 맑은 날 평균과 비교한다 "
    "(공휴일은 일요일과 묶고, 그날 자신은 뺀다). "
    "**비 온 날**: ASOS 서울 관측소 일 강수량 1mm 이상. 서울 전체 증감률은 sum(실제) / sum(평소) − 1.\n\n"
    "맑은 날끼리 비교해도 지하철은 −2–3%가 나오므로 그 정도는 잡음이다. "
    "평소 기준 맑은 날 수가 1–2일이면 값이 흔들린다. "
    "추석처럼 일요일보다도 이용이 적은 날은 날씨와 상관없이 낮게 나온다."
)

# 대시보드 배치 (가로 24칸): 카드 key → (row, col, size_x, size_y)
LAYOUT = {
    "kpi_bike": (3, 0, 8, 3),
    "kpi_subway": (3, 8, 8, 3),
    "kpi_days": (3, 16, 8, 3),
    "bike_daily": (6, 0, 24, 6),
    "subway_daily": (12, 0, 24, 6),
    "by_daykind": (18, 0, 8, 8),
    "rain_days": (18, 8, 16, 8),
    "by_gu": (26, 0, 24, 8),
}


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip("'\"")
    for k in ("METABASE_API_KEY", "BI_READER_PASSWORD"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env


class Metabase:
    def __init__(self, url: str, api_key: str):
        self.url = url.rstrip("/")
        self.api_key = api_key

    def call(self, method: str, path: str, body: dict | None = None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"{self.url}/api{path}", data=data, method=method)
        req.add_header("x-api-key", self.api_key)
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as e:
            sys.exit(f"{method} {path} 실패 ({e.code}): {e.read().decode()[:500]}")
        return json.loads(raw) if raw else None


def ensure_database(mb: Metabase, password: str) -> int:
    details = {
        "host": "postgres-warehouse",  # Metabase 컨테이너에서 본 서비스 이름
        "port": 5432,
        "dbname": "warehouse",
        "user": "bi_reader",
        "password": password,
        "ssl": False,
        "schema-filters-type": "inclusion",
        "schema-filters-patterns": "core,marts",
    }
    dbs = mb.call("GET", "/database")
    dbs = dbs["data"] if isinstance(dbs, dict) else dbs
    found = next((d for d in dbs if d["name"] == DB_NAME), None)
    if found:
        db_id = found["id"]
        mb.call("PUT", f"/database/{db_id}", {"details": details})
        print(f"데이터베이스 '{DB_NAME}' 갱신 (id={db_id})")
    else:
        db_id = mb.call("POST", "/database", {"name": DB_NAME, "engine": "postgres", "details": details})["id"]
        print(f"데이터베이스 '{DB_NAME}' 생성 (id={db_id})")
    mb.call("POST", f"/database/{db_id}/sync_schema")
    return db_id


def ensure_collection(mb: Metabase) -> int:
    found = next(
        (c for c in mb.call("GET", "/collection") if c.get("name") == COLLECTION and not c.get("archived")),
        None,
    )
    if found:
        return found["id"]
    return mb.call("POST", "/collection", {"name": COLLECTION, "parent_id": None})["id"]


def collection_items(mb: Metabase, collection_id: int, model: str) -> dict[str, int]:
    items = mb.call("GET", f"/collection/{collection_id}/items?models={model}")["data"]
    return {i["name"]: i["id"] for i in items}


def ensure_cards(mb: Metabase, db_id: int, collection_id: int) -> dict[str, int]:
    existing = collection_items(mb, collection_id, "card")
    ids = {}
    for key, card in CARDS.items():
        body = {
            "name": card["name"],
            "display": card["display"],
            "collection_id": collection_id,
            "visualization_settings": card["viz"],
            "dataset_query": {
                "type": "native",
                "database": db_id,
                "native": {"query": card["sql"], "template-tags": GU_TAG},
            },
        }
        if card["name"] in existing:
            ids[key] = existing[card["name"]]
            mb.call("PUT", f"/card/{ids[key]}", body)
        else:
            ids[key] = mb.call("POST", "/card", body)["id"]
    print(f"질문 {len(ids)}개 준비")
    return ids


def ensure_dashboard(mb: Metabase, collection_id: int, card_ids: dict[str, int]) -> int:
    dash_id = collection_items(mb, collection_id, "dashboard").get(DASHBOARD)
    if dash_id is None:
        dash_id = mb.call("POST", "/dashboard", {"name": DASHBOARD, "collection_id": collection_id})["id"]

    dashcards = [
        {
            "id": -1,
            "card_id": None,
            "row": 0,
            "col": 0,
            "size_x": 24,
            "size_y": 3,
            "visualization_settings": {
                "virtual_card": {
                    "name": None,
                    "display": "text",
                    "visualization_settings": {},
                    "dataset_query": {},
                    "archived": False,
                },
                "text": INTRO,
            },
            "parameter_mappings": [],
        }
    ]
    for i, (key, (row, col_, sx, sy)) in enumerate(LAYOUT.items(), start=2):
        dashcards.append(
            {
                "id": -i,
                "card_id": card_ids[key],
                "row": row,
                "col": col_,
                "size_x": sx,
                "size_y": sy,
                "visualization_settings": {},
                "parameter_mappings": [
                    {"parameter_id": "gu", "card_id": card_ids[key], "target": ["variable", ["template-tag", "gu"]]}
                ],
            }
        )
    mb.call(
        "PUT",
        f"/dashboard/{dash_id}",
        {
            "name": DASHBOARD,
            "description": "mart_weather_impact 기반. 비 온 날 따릉이·지하철 이용이 평소보다 얼마나 변하는지.",
            "parameters": [{"id": "gu", "name": "구", "slug": "gu", "type": "string/=", "sectionId": "string"}],
            "dashcards": dashcards,
        },
    )
    print(f"대시보드 준비: {MB_URL}/dashboard/{dash_id}")
    return dash_id


def main() -> None:
    env = load_env()
    for key in ("METABASE_API_KEY", "BI_READER_PASSWORD"):
        if not env.get(key):
            sys.exit(f".env에 {key}가 없다. 파일 맨 위 설명을 본다.")
    mb = Metabase(MB_URL, env["METABASE_API_KEY"])
    db_id = ensure_database(mb, env["BI_READER_PASSWORD"])
    collection_id = ensure_collection(mb)
    card_ids = ensure_cards(mb, db_id, collection_id)
    ensure_dashboard(mb, collection_id, card_ids)


if __name__ == "__main__":
    main()
