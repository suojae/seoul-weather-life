# seoul-weather-life

비가 오면 서울 사람들은 어떻게 움직이고, 어디에 머무나? 날씨와 서울의 이동·인구 데이터를 매일 모아 날씨가 일상에 주는 영향을 보여 주는 데이터 마트.

- [아키텍처](docs/architecture.md) — 전체 구조, 스택 선택 이유, 데이터 소스, DAG, 버스 매트릭스
- [로드맵](docs/roadmap.md) — 1단계 로컬 플랫폼 → 2단계 데이터 확장 → 3단계 Kubernetes

## 로컬 실행

사전 준비: [OrbStack](https://orbstack.dev) (`brew install --cask orbstack` 후 앱을 한 번 실행)

```bash
make init   # .env 생성 (비밀값 자동 생성, 외부 API 키는 직접 채운다)
make up     # 전체 스택 빌드·기동
make ps     # 상태 확인 — 모두 healthy면 준비 완료
make smoke  # 연결 점검 DAG 실행 (worker → SeaweedFS · 웨어하우스)
make test   # 단위 테스트 (uv 필요)
make lint   # ruff (PR마다 GitHub Actions가 ruff · pytest · sqlfluff · dbt build를 돈다)
make dbt-dev  # dbt 모델을 dev_* 스키마에 빌드·테스트
make metabase # Metabase에 웨어하우스 연결 + 날씨 영향 대시보드 (아래 참고)
make backfill src=seoul_subway_daily from=2026-11-01 to=2026-11-28  # to는 마지막 실행일 + 1
make backfill-bulk src=airkorea_station_hourly from=2026-09-02 to=2026-11-29  # 한 프로세스로 (API 호출 절약, to 포함)
```

| 서비스 | 주소 | 로그인 |
|---|---|---|
| Airflow | http://localhost:8080 | `.env`의 `AIRFLOW_ADMIN_USER` / `AIRFLOW_ADMIN_PASSWORD` |
| Flower (Celery) | http://localhost:5555 | — |
| Metabase | http://localhost:3000 | 첫 접속 시 계정 생성 |
| SeaweedFS S3 | http://localhost:8333 | `.env`의 `S3_ACCESS_KEY` / `S3_SECRET_KEY` |
| 웨어하우스 | `localhost:5433` / DB `warehouse` | `.env`의 `WAREHOUSE_USER` / `WAREHOUSE_PASSWORD` |

### Metabase 대시보드

대시보드는 `scripts/metabase_dashboard.py`가 코드로 만든다. 몇 번 실행해도 결과가 같고, UI에서 고친 질문·배치는 다시 실행하면 스크립트 내용으로 돌아간다.

1. http://localhost:3000 에서 관리자 계정을 만든다. 데이터 추가 단계는 건너뛴다.
2. 관리자 설정 › 인증 › API 키에서 Admin 그룹 키를 만들고 `.env`의 `METABASE_API_KEY`에 넣는다.
3. `make metabase`를 실행하면 웨어하우스 연결(`Warehouse`: `postgres-warehouse:5432`, 읽기 전용 계정 `bi_reader`, `core`·`marts` 스키마), '서울 날씨 영향' 컬렉션, 대시보드가 만들어진다.

## 데이터 출처

| 소스 | 제공처 | 용도 | 라이선스 |
|---|---|---|---|
| 종관기상관측 ASOS · 방재기상관측 AWS | 기상청 | 날씨 | 확인 필요 |
| 대기오염 측정 | 에어코리아 | 대기질 | 확인 필요 |
| 따릉이 이용 · 대여소 현황 | 서울 열린데이터광장 | 이동 | 확인 필요 |
| 지하철 역별·시간대별 승하차 | 서울 열린데이터광장 | 이동 | 확인 필요 |
| 서울 생활인구 · 실시간 도시데이터 | 서울 열린데이터광장 | 인구 | 확인 필요 |
| 따릉이 대여소 정보 · 역사 마스터 | 서울 열린데이터광장 | 기준 정보 (좌표) | 확인 필요 |
| 행정동 경계 | 통계청 SGIS 경계 기반 [vuski/admdongkor](https://github.com/vuski/admdongkor) | 기준 정보 | 확인 필요 |
| 특일 정보 (공휴일) | 한국천문연구원 (공공데이터포털, 활용신청 필요) | 기준 정보 | 확인 필요 |

코드는 [MIT](LICENSE). 데이터는 각 소스의 이용 조건을 따른다.
