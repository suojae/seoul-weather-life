"""conf/sources.yml의 raw 테이블을 빈 채로 만드는 SQL을 출력한다. CI에서 dbt build 전에 쓴다.

    python scripts/ci_raw_tables.py | psql

CI에는 수집 데이터가 없으므로 모델이 빈 테이블 위에서 컴파일·실행되고 테스트가 도는지만 본다.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from swl.loaders import raw_table_ddl  # noqa: E402
from swl.sources import load_sources  # noqa: E402


def main() -> None:
    print("CREATE EXTENSION IF NOT EXISTS postgis;")  # dim_dong 경계
    print("CREATE SCHEMA IF NOT EXISTS raw;")
    for source in load_sources(ROOT / "conf" / "sources.yml").values():
        for sql in raw_table_ddl(source.raw_table):
            print(f"{sql};")


if __name__ == "__main__":
    main()
