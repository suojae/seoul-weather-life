"""여러 날짜를 한 프로세스에서 수집·적재한다. Airflow 워커 컨테이너 안에서 돌린다.

    make backfill-bulk src=airkorea_station_hourly from=2026-09-01 to=2026-11-29   # to 포함

`make backfill`(Airflow backfill)은 날짜마다 따로 실행돼 날짜 수만큼 API를 부른다.
에어코리아처럼 "지금부터 석 달"을 한 번에 돌려주는 API는 클라이언트 하나를 모든 날짜에 재사용하면
측정소마다 한 번만 부른다 (AirKoreaStationClient가 응답을 기억한다).
Airflow를 거치지 않으므로 raw Asset이 갱신되지 않는다. 끝나면 `make dbt cmd=build`로 변환한다.
"""

from __future__ import annotations

import argparse
import os
from datetime import date, timedelta

from swl import pipeline
from swl.errors import DataNotReady
from swl.sources import load_sources


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("source")
    parser.add_argument("start", type=date.fromisoformat)
    parser.add_argument("end", type=date.fromisoformat, help="마지막 수집 대상 날짜 (포함)")
    args = parser.parse_args(argv)

    from airflow.providers.amazon.aws.hooks.s3 import S3Hook
    from airflow.providers.postgres.hooks.postgres import PostgresHook

    source = load_sources(os.environ.get("SWL_SOURCES", "/opt/airflow/conf/sources.yml"))[args.source]
    client = pipeline.CLIENTS[source.client].make()
    s3 = S3Hook(aws_conn_id="landing").get_conn()
    conn = PostgresHook(postgres_conn_id="warehouse").get_conn()
    try:
        day = args.start
        while day <= args.end:
            try:
                keys = pipeline.extract(source, day, s3, client=client)
            except DataNotReady as exc:
                print(f"{source.name} {day}: skipped ({exc})")
            else:
                rows = pipeline.load(source, day, s3, conn)
                print(f"{source.name} {day}: {len(keys)} page(s), {rows} row(s) → {source.raw_table}")
            day += timedelta(days=1)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
