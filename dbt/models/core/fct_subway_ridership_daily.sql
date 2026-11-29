-- 지하철 일별 승하차 팩트. 역(호선 × 역명) × 사용일 한 행.
-- station_key는 dim_subway_station과 같은 식(md5(호선 | 역명))으로 만든다.

{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='use_date',
    on_schema_change='fail',
) }}

select
    use_date,
    to_char(use_date, 'YYYYMMDD')::int       as date_key,
    md5(line_name || '|' || station_name)    as station_key,
    sum(boardings)                           as boardings,
    sum(alightings)                          as alightings,
    sum(boardings) + sum(alightings)         as total_riders,
    max(loaded_at)                           as loaded_at
from {{ ref('stg_seoul__subway_daily') }}
{{ new_loads() }}
group by use_date, line_name, station_name
