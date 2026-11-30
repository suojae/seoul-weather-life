-- 서울시 역사 마스터. 가장 최근 스냅샷의 역 × 노선 하나가 한 행 (환승역은 노선마다 한 행).
-- 수도권 전철 전체가 들어 있어 서울 밖 역도 있다.

with source as (
    select src.dt, src.record, src.loaded_at
    from {{ source('raw', 'seoul_subway_station') }} src
    where src.dt = (select max(latest.dt) from {{ source('raw', 'seoul_subway_station') }} latest)
)

select
    record ->> 'BLDN_ID'                       as station_code,
    record ->> 'BLDN_NM'                       as station_name,
    record ->> 'ROUTE'                         as route_name,
    nullif(record ->> 'LAT', '')::numeric      as lat,
    nullif(record ->> 'LOT', '')::numeric      as lng,
    dt                                         as snapshot_date,
    loaded_at
from source
