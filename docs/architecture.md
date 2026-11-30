# 아키텍처

> 비가 오면 서울 사람들은 어떻게 움직이고, 어디에 머무나?

날씨 데이터와 서울의 이동·인구 데이터를 매일 모아 **날씨가 일상에 주는 영향**을 보여 주는 데이터 마트.
현업 데이터 플랫폼을 맥북 한 대 위에 축소해 재현하는 것이 목표다.

## 1. 전체 구조

```mermaid
flowchart TB
    API["외부 API<br/>서울 열린데이터 · 기상청 · 에어코리아"]
    GH["GitHub<br/>DAG·dbt 코드 · CI"]

    subgraph MAC["맥북 · Docker Compose (OrbStack)"]
        subgraph AF["Airflow 컨트롤 플레인"]
            APIS["api-server<br/>웹 UI · 상태 수신"]
            SCH["scheduler<br/>실행 시점 판단"]
            DP["dag-processor<br/>DAG 파일 해석"]
            META[("메타 DB<br/>Postgres")]
        end
        subgraph CEL["Celery 실행 계층 · CeleryExecutor"]
            REDIS[("Redis<br/>브로커 · 작업 큐")]
            W["worker × 2<br/>큐: default · dbt"]
            FL["Flower<br/>워커 모니터링"]
        end
        subgraph DATA["데이터 플랫폼"]
            S3[("SeaweedFS<br/>S3 호환 랜딩 존")]
            WH[("Postgres + PostGIS<br/>raw → staging → core → marts")]
            MB["Metabase<br/>날씨 영향 대시보드"]
        end
    end

    GH --> DP --> META
    SCH <--> META
    SCH -->|작업 넣기| REDIS -->|작업 꺼내기| W
    REDIS --- FL
    W -->|상태 보고| APIS --> META
    API --> W
    W -->|원본 저장| S3
    W -->|적재 · dbt 실행| WH
    S3 --> WH --> MB
```

태스크 하나가 도는 흐름:

1. **판단** — dag-processor가 DAG 파일을 해석해 메타 DB에 올리고, scheduler가 실행 시점이 된 태스크를 Redis 큐에 넣는다.
2. **실행** — 손이 빈 Celery worker가 큐에서 꺼내 외부 API를 호출하고, 응답 원본을 SeaweedFS에, 적재 결과를 웨어하우스 `raw` 스키마에 쓴다.
3. **보고** — worker는 상태를 api-server에 보고하고 api-server가 메타 DB에 기록한다 (Airflow 3부터 worker는 메타 DB에 직접 붙지 않는다).
4. **변환** — raw가 갱신되면 dbt가 웨어하우스 안에서 staging → core → marts를 만들고, Metabase가 marts를 읽는다.

## 2. 구성 요소

| 컨테이너 | 역할 | 현업에서의 대응 |
|---|---|---|
| airflow-api-server | 웹 UI, worker 상태 수신(Task Execution API) | MWAA · Astronomer |
| airflow-scheduler | 언제 무엇을 실행할지 판단, 큐에 투입 | 〃 |
| airflow-dag-processor | `dags/` 해석 | 〃 |
| airflow-triggerer | deferrable 태스크(센서 대기 등)를 비동기로 처리 | 〃 |
| airflow-worker | Celery worker. 실제 코드 실행 (`default`·`dbt` 큐) | 〃 |
| airflow-init | DB 마이그레이션·관리자 계정 생성 (1회 실행 후 종료) | — |
| postgres-meta | Airflow 메타 DB + Metabase 앱 DB | RDS |
| redis | Celery 브로커 | ElastiCache |
| flower | Celery 모니터링 | — |
| seaweedfs | S3 호환 오브젝트 스토리지 (랜딩 존, 단일 노드) | S3 · GCS |
| seaweedfs-init | `landing` 버킷 생성 (1회 실행 후 종료) | — |
| postgres-warehouse | 웨어하우스 (PostGIS 확장, `raw`·`staging`·`core`·`marts` 스키마, BI 읽기 전용 계정 `bi_reader`) | Redshift · Snowflake · BigQuery |
| metabase | BI | Tableau · Looker · Superset |

상시 실행 컨테이너 11개 + 초기화용 2개. 개발 머신은 M3 Pro 18GB.

- 웨어하우스 이미지는 `postgis/postgis`(amd64 전용) 대신 공식 `postgres:17`에 PGDG PostGIS 패키지를 얹어 Apple Silicon에서 네이티브로 돈다.
- 모든 포트는 `127.0.0.1`에만 열어 같은 네트워크의 다른 기기에서 접근할 수 없다.

## 3. 스택 선택 이유

- **Airflow 3 + CeleryExecutor** — scheduler(판단)와 worker(실행)를 Redis 큐로 분리한 현업 표준 구조를 연습한다. 맥북 한 대에는 LocalExecutor로도 충분하지만, worker 증설·장애 시 작업 반환·큐 분리 같은 운영 감각을 얻기 위해 Celery를 쓴다.
- **Redis** — 서로를 모르는 scheduler와 worker 사이의 작업 보관함(메시지 브로커). 한 작업은 한 worker만 가져가고, 완료 확인(ack) 전에 worker가 죽으면 작업이 큐로 돌아온다. 영구 기록은 메타 DB가 맡는다.
- **SeaweedFS (MinIO 대신)** — MinIO 커뮤니티 에디션은 2025년 10월 무렵 공식 Docker 이미지 배포를 멈췄고, 2025년 12월 유지보수 모드를 거쳐 2026년 저장소가 아카이브됐다. 보안 패치가 없으므로 Apache 2.0이고 오래 쓰인 SeaweedFS로 대체한다. S3 API 호환이라 코드는 `endpoint_url`만 다르다.
- **Postgres + PostGIS** — 관측소·대여소·역 좌표를 행정동 경계와 공간 조인해야 한다. SQL 문법이 Redshift와 가깝다.
- **dbt** — 변환은 웨어하우스 안에서 SQL로 (ELT). 테스트·문서·계보를 함께 관리한다.
- **Metabase** — 설치가 가장 가벼운 BI.

## 4. 데이터 소스

| 소스 | 제공처 | 주기 | 수집 DAG | 비고 |
|---|---|---|---|---|
| 종관기상관측 ASOS | 기상청 | 매시 | daily_batch | 정답 기상 |
| 방재기상관측 AWS | 기상청 API허브 | 매시 | daily_batch | 촘촘한 관측, 고정폭 텍스트 |
| 대기오염 측정 | 에어코리아 | 매시 | daily_batch | 미세먼지·오존. 석 달 전까지만 조회 가능 |
| 따릉이 이용 건수 | 서울 열린데이터광장 | 일 | daily_batch | |
| 지하철 역별 승하차 | 서울 열린데이터광장 | 일 | daily_batch | 공개 지연 있음 |
| 서울 생활인구 (행정동) | 서울 열린데이터광장 | 일 | daily_batch | 공개 지연 있음 |
| 따릉이 대여소 거치 현황 | 서울 열린데이터광장 | 실시간 | realtime_poll | 10분 스냅샷 |
| 실시간 도시데이터 (주요 장소) | 서울 열린데이터광장 | 실시간 | realtime_poll | 10분 스냅샷 |
| 지하철 시간대별 승하차 | 서울 열린데이터광장 | 월 | reference_sync | |
| 행정동 경계 | 행정안전부 등 | 수시 | reference_sync | GeoJSON |
| 특일정보 (공휴일) | 한국천문연구원 | 연 | reference_sync | |
| 대여소·역 위치 마스터 | 서울 열린데이터광장 | 수시 | reference_sync | SCD Type 2 |

정확한 API 이름, 공개 지연, 이용 조건은 수집기를 붙일 때 소스별로 확인해 README 표에 채운다.

## 5. DAG 설계

주기마다 적재 방식이 달라서 DAG을 셋으로 나눈다.

| DAG | 스케줄 | 적재 방식 |
|---|---|---|
| `realtime_poll` | 10분마다 | 현재 상태 스냅샷을 append. 지나간 시점은 다시 받을 수 없다 |
| `daily_batch` | 매일 | 소스별 공개 지연만큼 이전 날짜를 받아 `dt` 파티션 단위로 delete + insert (멱등) |
| `reference_sync` | 매월 | 기준 데이터 변경분을 SCD Type 2로 이력 관리 |
| `transform` | raw Asset 갱신 시 | dbt source freshness → Cosmos로 모델별 run·test (staging → core → marts) |

- 소스가 늘어나도 DAG을 손으로 쓰지 않는다. `conf/sources.yml`(이름·주기·클라이언트·파티션 키·지연)에서 DAG을 생성하는 **DAG 팩토리**로 만든다.

### 일 배치 수집 (구현됨)

`airflow/dags/ingest_factory.py`가 `conf/sources.yml`의 소스마다 `ingest__<소스>` DAG을 만든다. 소스별로 DAG을 나눠 backfill·재실행·일시 중지를 소스 단위로 할 수 있다. 위 표의 `daily_batch`는 이 DAG들의 묶음이다.

```mermaid
flowchart LR
    API["소스 API"] -->|extract| L[("SeaweedFS<br/>landing/소스/dt=날짜/page-NNNNN.json")]
    L -->|load| R[("웨어하우스<br/>raw.소스 (dt, record jsonb)")]
    R -.->|Asset 갱신| T["transform"]
```

- **수집 대상 날짜** = 실행 시각(KST)의 날짜 − `lag_days`. 공개 전이면 `DataNotReady`로 실패시키고 1시간 뒤 재시도한다(최대 3회). 첫 페이지를 받기 전에는 랜딩 존을 지우지 않아 이전 원본이 남는다.
- **extract**: 페이지별 원본을 그대로 저장한다. 같은 dt를 다시 받으면 프리픽스를 비우고 새로 쓴다.
- **load**: 테이블별 advisory lock → `DELETE WHERE dt` → `INSERT`를 한 트랜잭션으로 한다. 레코드는 JSONB 그대로 두고 타입·컬럼 정리는 dbt staging에서 한다.
- 로직은 `src/swl`(Airflow 비의존)에 있고 pytest로 검증한다. DAG은 Airflow Connection(`landing`, `warehouse`)만 넘긴다.

| 소스 | API 서비스 | 공개 지연 | 하루 행 수 |
|---|---|---|---|
| `seoul_subway_daily` | `CardSubwayStatsNew` | 3일 | 약 600 |
| `seoul_bike_rent_daily` | `tbCycleRentUseDayInfo` | 1일 | 4~6만 |
| `kma_asos_hourly` | ASOS 시간자료 `getWthrDataList` (공공데이터포털) | 1일 | 관측소당 24 |
| `airkorea_station_hourly` | 에어코리아 측정소별 실시간 측정정보 `getMsrstnAcctoRltmMesureDnsty` (공공데이터포털) | 1일 | 측정소당 24 (서울 도시대기 25곳) |

기준 정보(`kind: reference`)는 활동 데이터와 같은 DAG 팩토리로 수집하지만, 날짜 대신 **스냅샷**을 쌓는다. `lag_days: 0`이라 dt가 곧 스냅샷 날짜이고, staging은 가장 최근 dt만 쓴다. transform DAG을 깨우지 않으며 다음 변환 때 반영된다.

| 소스 | API / 파일 | 주기 | 행 수 |
|---|---|---|---|
| `seoul_bike_station` | `tbCycleStationInfo` | 매일 | 약 3,300 대여소 |
| `seoul_subway_station` | `subwayStationMaster` | 매일 | 약 780 역 × 노선 (수도권 포함) |
| `kasi_holidays` | 특일 정보 `getRestDeInfo` (공공데이터포털, 활용신청 필요) | 매주 | 전년~다음 해 공휴일 |
| `admdong_boundary` | 행정동 경계 GeoJSON ([vuski/admdongkor](https://github.com/vuski/admdongkor), 버전 고정 URL) | 매월 | 전국 약 3,500 행정동 |

ASOS는 요청 한 번에 관측소 하나만 받으므로 `params.stations`의 관측소마다 요청한다. 현재는 서울(108)만 받는다.

에어코리아 측정소 API는 날짜를 지정할 수 없고 "지금부터 한 달·석 달"을 최신순으로 준다. 그래서 대상 날짜가 들어가는 가장 짧은 기간을 받아 그날 행(1시~24시)만 랜딩에 남긴다. **석 달보다 오래된 날짜는 받을 수 없다.** 서울 도시대기 측정소 25곳은 이름이 자치구 이름이고, 도로변대기 측정소는 넣지 않는다. 값은 확정 전 실시간 자료다.

`make backfill`은 날짜마다 따로 실행돼 날짜 × 측정소만큼 API를 부른다 (개발 계정은 하루 호출 한도가 작다). `make backfill-bulk`(`swl.bulk_backfill`)는 한 프로세스에서 클라이언트 하나로 여러 날짜를 돌려, 에어코리아는 측정소마다 한 번만 부른다 (석 달 backfill = 50회). Airflow를 거치지 않으니 raw Asset이 갱신되지 않는다. 끝나면 `make dbt cmd=build`로 변환한다.

공개 지연은 2026-11-27에 API를 직접 호출해 확인했다.

**backfill 주의**: `airflow backfill create`의 `--from-date`·`--to-date`는 DAG 시간대(KST)의 **자정**으로 해석된다. 스케줄이 매일 07:00이라 `--to-date` 당일 07:00 실행은 범위에 들어가지 않는다. KST D일 실행까지 포함하려면 `--to-date`를 D+1로 준다. 이미 있는 실행은 건너뛰고(기본 `reprocess_behavior`), 범위를 넉넉히 잡아도 멱등이라 안전하다. 실제로 만들어질 실행은 `--dry-run`으로 먼저 확인한다.
- worker 큐는 `default`(API 호출·적재)와 `dbt`(변환)로 나눠 무거운 변환이 수집을 막지 않게 한다.

## 6. 웨어하우스 레이어

| 스키마 | 내용 | 구체화 |
|---|---|---|
| `raw` | API 응답을 거의 그대로 | table (적재기) |
| `staging` | 타입·단위·시간대(KST) 정리, 컬럼명 통일 | view |
| `core` | 공통 차원 + 주제별 팩트 | table / incremental |
| `marts` | 분석·대시보드용 최종 마트 | table |

### dbt 프로젝트 (`dbt/`)

- dbt Core 1.12 + dbt-postgres. Airflow와 의존성이 겹치지 않게 이미지 안의 별도 가상환경(`DBT_EXECUTABLE`)에 설치한다.
- 타깃: `prod`는 `staging`·`core`·`marts` 스키마에 그대로 쓰고(Airflow만 사용), `dev`는 `dev_staging`처럼 접두사를 붙여 운영 테이블을 건드리지 않는다 (`macros/generate_schema_name.sql`). 접속 정보는 환경변수에서 읽는다.
- `make dbt-dev`로 worker 컨테이너 안에서 dev 타깃을 빌드·테스트한다.
- **`transform` DAG**: `conf/sources.yml`의 fact 소스 raw Asset이 모두 갱신되면 실행된다. fact 소스의 `dbt source freshness`(36시간 경고, 72시간 오류) 뒤에 Cosmos가 모델마다 `run`·`test` 태스크를 만들어 `dbt` 큐에서 돌린다. 테스트가 실패하면 하위 모델은 실행되지 않는다. `relationships`처럼 모델 둘을 보는 테스트는 별도 태스크로 떼어 두 모델이 다 만들어진 뒤 돌린다 (`test_indirect_selection=cautious` + `should_detach_multiple_parents_tests`).

| staging 모델 | 그레인 | 주요 정리 |
|---|---|---|
| `stg_kma__asos_hourly` | 관측소 × 정시 | 빈 문자열 → null, 강수량 빈 값 → 0 (강수 없음) |
| `stg_seoul__subway_daily` | 사용일 × 호선 × 역명 | 역 ID가 없어 역명으로 식별 |
| `stg_seoul__bike_rent_daily` | 대여일 × rnum | 같은 대여소·이용권·성별·연령 조합이 여러 행으로 와서 원본 행 단위 유지. 성별 `M/m/F/f/빈 값` → `M/F/null` |

| `stg_seoul__bike_station` | 대여소 (최근 스냅샷) | 좌표 0 → null |
| `stg_seoul__subway_station` | 역 × 노선 (최근 스냅샷) | |
| `stg_kasi__holidays` | 공휴일 (최근 스냅샷) | raw 테이블이 아직 없으면 빈 결과 (활용신청 전에도 dim_date가 만들어지게) |
| `stg_admdong__boundary` | 서울 행정동 (최근 스냅샷) | 시도 코드 11만, GeoJSON → PostGIS MultiPolygon (EPSG:4326) |
| `stg_airkorea__station_hourly` | 측정소 × 시간 (1~24시) | 결측 "-" → null (사유는 `*_flag`), 24시는 그날의 마지막 시간 |

따릉이 이용 정보의 `RENT_ID`는 이름과 달리 대여소 번호("01337")라 `station_no`로 부른다. 대여소 정보의 `RENT_NO`와 같고, `RENT_ID`("ST-10")와는 다르다.

| core 차원 | 그레인 | 만드는 법 |
|---|---|---|
| `dim_date` | 하루 (2025~2027) | 생성한 날짜 + 공휴일. 요일·주말·근무일·계절 |
| `dim_hour` | 0~23시 | 시간대 (심야·새벽·출근·낮·퇴근·저녁) |
| `dim_dong` | 서울 행정동 427개 | 경계 geom (GiST 인덱스), 대표점, 면적. 통계청 8자리·행안부 10자리 코드 둘 다 |
| `dim_bike_station` | 대여소 | 좌표를 행정동 경계에 공간 조인. 경계 밖이면 300m 이내 가장 가까운 동 |
| `dim_weather_type` | 날씨 유형 5개 | seed `weather_types` (맑음·비·폭염·한파·미세먼지 나쁨). 조건이 겹치면 `priority`가 작은 쪽 (비 > 한파 > 폭염 > 미세먼지) |
| `dim_subway_station` | 승하차 데이터의 호선 × 역명 | 역사 마스터와 이름 매칭 (호선+역명 → 역명만). 다른 이름은 seed(`subway_line_map`, `subway_station_aliases`)로 맞춘 뒤 좌표 → 행정동 |

2026-11-29 기준 매칭률: 따릉이 이용 → 대여소 100%, 지하철 승하차 → 역 좌표 100% (623개 중 서울 안 391개). 좌표가 없는 대여소 3곳은 `dong_code`가 null이고 테스트가 경고로 알린다.

| core 팩트 | 그레인 | 키 | 측정값 |
|---|---|---|---|
| `fct_weather_hourly` | 관측소 × 정시 | `date_key`, `hour`, `station_id` | 기온·강수·습도·풍속 등, `is_rain`, `rain_band` (기상청 시간 강수 강도: 약한 비 3mm 미만 · 보통 3~15 · 강한 15~30 · 매우 강한 30 이상) |
| `fct_weather_daily` | 관측소 × 날짜 | `date_key`, `station_id`, `weather_type_code` | 일 강수량·강수 시간·07~21시 강수량, 최고·최저·평균 기온 등. 날씨 유형 판정: 비 = 일 강수량 1mm 이상, 한파 = 최저 −12℃ 이하, 폭염 = 최고 33℃ 이상, 미세먼지 나쁨 = 서울 도시대기 측정소 평균 PM10 81㎍/㎥ 이상 또는 PM2.5 36㎍/㎥ 이상 (`dbt_project.yml` vars) |
| `fct_air_quality_daily` | 측정소 × 날짜 | `date_key`, `station_code`, `gu_code` | PM10·PM2.5 일평균(유효 18시간 이상일 때만)·최고, O3 최고, NO2 평균, 통합대기환경지수 최고 |
| `fct_bike_rides_daily` | 대여소 × 대여일 | `date_key`, `station_no` | 이용 건수(정기권·일일권·기타로도 나눔), 거리·시간·칼로리·탄소 |
| `fct_subway_ridership_daily` | 역(호선 × 역명) × 사용일 | `date_key`, `station_key` | 승차·하차·합계 |

팩트에는 키와 측정값만 두고, 행정동 같은 속성은 차원에서 잇는다. 대여소의 행정동이 바뀌어도 팩트를 다시 만들 필요가 없다.

**증분 적재**: 팩트는 `incremental` + `delete+insert`이고, 날짜 컬럼이 교체 단위다. 지난 실행 이후 `loaded_at`이 커진 행만 읽어(`macros/new_loads.sql`) 그 날짜의 행을 통째로 바꾼다. raw가 dt 파티션 단위로 교체되므로 backfill·재적재한 날짜도 그날만 다시 계산된다. 모델 로직을 바꿨다면 `--full-refresh`로 다시 만든다.

데이터 테스트: 키 조합 유일성(`unique_combination`), 물리적 범위(`value_between`: 기온 −40~45℃, 습도 0~100% 등), not_null, 허용값.

### 버스 매트릭스

모든 주제가 **날짜·시간·행정동** 공통 차원을 공유한다.

| 팩트 | 그레인 | dim_date | dim_hour | dim_dong | 주제 차원 |
|---|---|:-:|:-:|:-:|---|
| `fct_weather_hourly` | 관측소 × 시간 (지금은 ASOS 서울 1곳. AWS를 붙이면 행정동 × 시간) | ✓ | ✓ | | |
| `fct_weather_daily` | 관측소 × 일 | ✓ | | | dim_weather_type |
| `fct_air_quality_hourly` | 행정동 × 시간 | ✓ | ✓ | ✓ | |
| `fct_bike_rides_daily` | 대여소 × 일 | ✓ | | ✓ | dim_bike_station |
| `fct_bike_availability` | 대여소 × 10분 | ✓ | ✓ | ✓ | dim_bike_station |
| `fct_subway_ridership_daily` | 역 × 일 | ✓ | | ✓ | dim_subway_station |
| `fct_living_population` | 행정동 × 시간 | ✓ | ✓ | ✓ | |
| `fct_place_congestion` | 장소 × 10분 | ✓ | ✓ | ✓ | dim_place |
| **`mart_weather_impact`** | 행정동 × 일 (그날의 날씨 유형 하나) | ✓ | | ✓ | dim_weather_type |

### 핵심 설계 결정

- **`dim_dong`이 연결고리** — 관측소·측정소·대여소·역 좌표를 PostGIS로 행정동에 배정한다. 날씨는 행정동마다 가장 가까운 AWS 관측소 값을 쓴다.
- **"평소 대비"로 비교** — `mart_weather_impact`는 같은 행정동·같은 달·같은 요일 그룹의 맑은 날 평균(그날 자신 제외)을 기준선으로 따릉이 이용·지하철 승하차 증감률을 낸다. 공휴일은 무슨 요일이든 일요일과 묶는다 (`day_group = '일·공휴일'`). 토요일과 일요일은 지하철 승하차가 30% 넘게 달라 주말을 하나로 묶지 않는다. 날씨 유형: 맑음 · 비 · 폭염 · 한파 · 미세먼지 나쁨. 서울시 전체는 증감률을 평균하지 않고 `sum(실제) / sum(기준선) − 1`로 본다.
  - 2026-08-30~11-28 데이터(비 온 날 12일): 비 온 날 따릉이 −50%, 지하철 −6% (평일 −2.5%, 주말·공휴일 −11%). 맑은 날끼리 비교해도 지하철이 −2~3% 나오므로 그 정도는 잡음이다. 추석 연휴처럼 일요일보다도 이용이 적은 날은 날씨와 상관없이 낮게 나온다.
- **그레인을 섞지 않는다** — 같은 대상이라도 일별 집계와 10분 스냅샷은 별도 팩트로 둔다.

## 7. 설계 원칙

- **원본 보존** — API 응답은 SeaweedFS `landing/소스/dt=날짜/`에 그대로 남긴다. 파싱을 고쳐도 API를 다시 부르지 않고 재처리한다.
- **멱등성** — 모든 일 단위 적재는 날짜 파티션을 지우고 다시 넣는다. 몇 번 재실행·backfill해도 결과가 같다.
- **DAG은 얇게** — 로직은 `src/` 파이썬 패키지에 두고 DAG은 호출만 한다. Airflow 없이 pytest로 테스트한다.
- **비밀값은 코드 밖에** — `.env`와 Airflow Connections로 관리하고 커밋하지 않는다.
- **품질 게이트** — dbt 테스트(키 중복, 값 범위, 관계)와 source freshness가 실패하면 marts 갱신을 멈추고 알린다.

## 8. 환경과 CI

| 단계 | 위치 | 하는 일 |
|---|---|---|
| 개발 | 내 브랜치 | `dbt build --target dev` → 개인 스키마에만 쓴다 |
| PR | GitHub Actions (`.github/workflows/ci.yml`) | ruff · pytest, PostGIS 서비스 컨테이너에 빈 raw 테이블(`scripts/ci_raw_tables.py`)을 만든 뒤 sqlfluff(dbt 템플레이터) · `dbt build --target ci`. 통과해야 머지 |
| 운영 | main 머지 후 | 맥북 Airflow가 main을 마운트해 `prod` 타깃으로 실행 |

## 9. 디렉터리 구조 (계획)

```
├── docker-compose.yml        # airflow · postgres(meta, warehouse) · redis · flower · seaweedfs · metabase
├── .env.example
├── Makefile                  # up / down / dbt-dev / test / lint
├── airflow/
│   ├── Dockerfile            # 공식 이미지 + dbt-postgres + astronomer-cosmos
│   └── dags/                 # DAG 팩토리, transform
├── src/swl/                  # 순수 파이썬 패키지
│   ├── clients/              # 소스별 API 클라이언트 (httpx)
│   ├── storage.py            # SeaweedFS(S3) 읽기·쓰기
│   ├── loaders.py            # 랜딩 존 → raw 적재
│   └── geo.py                # 좌표 ↔ 행정동, 격자 변환
├── conf/
│   └── sources.yml           # 소스 정의 (DAG 팩토리 입력, 디렉터리째 마운트)
├── dbt/
│   ├── seeds/                # weather_types.csv 등
│   └── models/{staging,core,marts}/
├── tests/
└── .github/workflows/ci.yml
```
