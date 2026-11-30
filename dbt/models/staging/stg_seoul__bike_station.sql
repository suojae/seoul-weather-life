-- 따릉이 대여소 정보. 가장 최근 스냅샷의 대여소 하나가 한 행.
-- station_id(RENT_ID, "ST-10")가 이용 정보(stg_seoul__bike_rent_daily.station_id)와 같은 키다.

with source as (
    select src.dt, src.record, src.loaded_at
    from {{ source('raw', 'seoul_bike_station') }} src
    where src.dt = (select max(latest.dt) from {{ source('raw', 'seoul_bike_station') }} latest)
)

select
    record ->> 'RENT_ID'                                  as station_id,
    record ->> 'RENT_NO'                                  as station_no,
    record ->> 'RENT_NM'                                  as station_name,
    nullif(record ->> 'STA_LOC', '')                      as gu_name,
    nullif(record ->> 'STA_ADD1', '')                     as address,
    nullif(record ->> 'STA_ADD2', '')                     as address_detail,
    nullif(record ->> 'HOLD_NUM', '')::int                as dock_count,
    -- 좌표가 0("0.00000000")인 대여소가 있다 → null
    nullif(nullif(record ->> 'STA_LAT', '')::numeric, 0)  as lat,
    nullif(nullif(record ->> 'STA_LONG', '')::numeric, 0) as lng,
    dt                                                    as snapshot_date,
    loaded_at
from source
