-- 시간별 날씨 팩트. 관측소 × 정시 한 행. 지금은 서울(108) 한 곳.
-- 강수 강도 구분은 기상청 시간 강수량 기준: 약한 비 3mm 미만, 보통 3~15, 강한 비 15~30, 매우 강한 비 30 이상.

{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='observed_date',
    on_schema_change='fail',
) }}

select
    station_id,
    observed_at,
    observed_date,
    to_char(observed_date, 'YYYYMMDD')::int     as date_key,
    extract(hour from observed_at)::int         as hour,
    temperature_c,
    precipitation_mm,
    precipitation_mm > 0                        as is_rain,
    case when precipitation_mm = 0  then '없음'
         when precipitation_mm < 3  then '약한 비'
         when precipitation_mm < 15 then '보통 비'
         when precipitation_mm < 30 then '강한 비'
         else '매우 강한 비' end                 as rain_band,
    humidity_pct,
    wind_speed_ms,
    wind_direction_deg,
    pressure_hpa,
    sunshine_hr,
    snow_depth_cm,
    cloud_cover_tenths,
    visibility_10m,
    loaded_at
from {{ ref('stg_kma__asos_hourly') }}
{{ new_loads() }}
