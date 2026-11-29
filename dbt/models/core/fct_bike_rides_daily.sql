-- 따릉이 일별 이용 팩트. 대여소 × 대여일 한 행.
-- 원본은 이용권·성별·연령 조합마다 행이 나뉘어 오므로 여기서 대여소 단위로 합친다.
-- 대여소 속성(행정동 등)은 dim_bike_station과 station_no로 잇는다. 팩트에는 키만 둔다.

{{ config(
    materialized='incremental',
    incremental_strategy='delete+insert',
    unique_key='rent_date',
    on_schema_change='fail',
) }}

select
    rent_date,
    to_char(rent_date, 'YYYYMMDD')::int                         as date_key,
    station_no,
    sum(rides)                                                  as rides,
    coalesce(sum(rides) filter (where pass_type = '정기권'), 0)       as rides_season_pass,
    coalesce(sum(rides) filter (where pass_type like '일일권%'), 0)   as rides_day_pass,
    coalesce(sum(rides) filter (where pass_type is null
                                   or (pass_type <> '정기권' and pass_type not like '일일권%')), 0)
                                                                as rides_other_pass,   -- 가족권 등
    sum(distance_m)                                             as distance_m,
    sum(duration_min)                                           as duration_min,
    sum(calories_kcal)                                          as calories_kcal,
    sum(carbon_saved_kg)                                        as carbon_saved_kg,
    max(loaded_at)                                              as loaded_at
from {{ ref('stg_seoul__bike_rent_daily') }}
{{ new_loads() }}
group by rent_date, station_no
