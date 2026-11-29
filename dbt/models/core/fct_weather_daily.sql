-- 일별 날씨 팩트. 관측소 × 날짜 한 행. fct_weather_hourly를 하루로 묶고 날씨 유형을 하나 붙인다.
-- 여러 조건이 겹치면 dim_weather_type.priority가 작은 유형을 쓴다 (비 > 한파 > 폭염 > 미세먼지 > 맑음).
-- 미세먼지는 대기질 수집이 붙으면 판정에 넣는다.

with daily as (
    select
        station_id,
        observed_date,
        date_key,
        count(*)                                                  as hours_observed,
        sum(precipitation_mm)                                     as precipitation_mm,
        count(*) filter (where is_rain)                           as rain_hours,
        coalesce(sum(precipitation_mm) filter (where hour between 7 and 21), 0)
                                                                  as daytime_precipitation_mm,  -- 07~21시
        max(temperature_c)                                        as temp_max_c,
        min(temperature_c)                                        as temp_min_c,
        round(avg(temperature_c)::numeric, 1)                     as temp_avg_c,
        round(avg(humidity_pct)::numeric, 1)                      as humidity_avg_pct,
        round(avg(wind_speed_ms)::numeric, 1)                     as wind_speed_avg_ms,
        max(snow_depth_cm)                                        as snow_depth_max_cm
    from {{ ref('fct_weather_hourly') }}
    group by station_id, observed_date, date_key
),

flags as (
    select
        *,
        array_remove(array[
            case when precipitation_mm >= {{ var('weather_rain_day_mm') }} then 'rain' end,
            case when temp_min_c <= {{ var('weather_coldwave_tmin_c') }} then 'coldwave' end,
            case when temp_max_c >= {{ var('weather_heatwave_tmax_c') }} then 'heatwave' end
        ], null) as matched_types
    from daily
)

select
    f.station_id,
    f.observed_date,
    f.date_key,
    coalesce(
        (select t.weather_type_code
         from {{ ref('dim_weather_type') }} t
         where t.weather_type_code = any(f.matched_types)
         order by t.priority
         limit 1),
        'clear'
    )                                  as weather_type_code,
    f.hours_observed,
    f.precipitation_mm,
    f.rain_hours,
    f.daytime_precipitation_mm,
    f.temp_max_c,
    f.temp_min_c,
    f.temp_avg_c,
    f.humidity_avg_pct,
    f.wind_speed_avg_ms,
    f.snow_depth_max_cm
from flags f
