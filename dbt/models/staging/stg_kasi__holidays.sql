-- 한국천문연구원 공휴일. 가장 최근 스냅샷의 공휴일 하나가 한 행.
-- 같은 날 공휴일이 둘일 수 있다 (2025-05-05 어린이날 + 부처님오신날).
--
-- 특일 정보 API는 활용신청이 승인돼야 수집되므로, raw 테이블이 아직 없으면 빈 결과를 낸다.
-- 그래야 dim_date가 공휴일 없이도 먼저 만들어진다.

{% set raw_rel = adapter.get_relation(database=target.database, schema='raw', identifier='kasi_holidays') %}

{% if raw_rel is none %}

select
    null::date        as holiday_date,
    null::text        as holiday_name,
    null::date        as snapshot_date,
    null::timestamptz as loaded_at
where false

{% else %}

with source as (
    select src.dt, src.record, src.loaded_at
    from {{ source('raw', 'kasi_holidays') }} src
    where src.dt = (select max(latest.dt) from {{ source('raw', 'kasi_holidays') }} latest)
)

select
    to_date(record ->> 'locdate', 'YYYYMMDD')  as holiday_date,
    record ->> 'dateName'                      as holiday_name,
    dt                                         as snapshot_date,
    loaded_at
from source
where record ->> 'isHoliday' = 'Y'

{% endif %}
