"""conf/sources.yml을 읽어 수집 소스 정의를 만든다."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import yaml

_RAW_TABLE = re.compile(r"^raw\.[a-z_][a-z0-9_]*$")
_NAME = re.compile(r"^[a-z_][a-z0-9_]*$")
KINDS = ("fact", "reference")


@dataclass(frozen=True)
class Source:
    name: str
    description: str
    client: str
    service: str
    lag_days: int
    schedule: str
    raw_table: str
    path_params: tuple[str, ...] = field(default_factory=tuple)
    params: dict = field(default_factory=dict)  # 클라이언트별 추가 설정 (예: ASOS stations)
    # fact: 매일 쌓이는 활동 데이터. 모두 갱신되면 transform DAG이 돈다.
    # reference: 기준 정보 스냅샷 (대여소·역·행정동·공휴일). transform을 깨우지 않고 다음 변환 때 반영된다.
    kind: str = "fact"

    def __post_init__(self) -> None:
        if not _NAME.match(self.name):
            raise ValueError(f"invalid source name: {self.name!r}")
        # raw_table은 SQL에 식별자로 들어가므로 형식을 강제한다
        if not _RAW_TABLE.match(self.raw_table):
            raise ValueError(f"{self.name}: raw_table must look like raw.<name>, got {self.raw_table!r}")
        if self.kind not in KINDS:
            raise ValueError(f"{self.name}: kind must be one of {KINDS}, got {self.kind!r}")
        if self.lag_days < 0:
            raise ValueError(f"{self.name}: lag_days must be >= 0")

    @property
    def raw_asset_uri(self) -> str:
        """raw 테이블을 가리키는 Airflow Asset URI. 수집 DAG(outlet)과 변환 DAG(schedule)이 공유한다."""
        schema, table = self.raw_table.split(".")
        return f"postgres://postgres-warehouse:5432/warehouse/{schema}/{table}"

    def target_date(self, run_date: date) -> date:
        """실행일에서 공개 지연만큼 뺀 수집 대상 날짜."""
        return run_date - timedelta(days=self.lag_days)

    def render_path_params(self, target: date) -> list[str]:
        return [p.format(date=target) for p in self.path_params]


def load_sources(path: str | Path) -> dict[str, Source]:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    sources = {}
    for name, spec in (data.get("sources") or {}).items():
        spec = dict(spec)
        spec["path_params"] = tuple(spec.get("path_params", ()))
        sources[name] = Source(name=name, **spec)
    return sources
