-- 일별 대기질 팩트. 측정소 × 날짜 한 행. 시간값(1시~24시)을 평균한다.
-- 유효 시간이 air_quality_min_hours(18) 미만이면 일평균을 null로 둔다 (환경부 일평균 산정 기준 75%).
-- 도시대기 측정소는 이름이 자치구 이름이라 gu_code를 붙인다.

with daily as (
    select
        station_code,
        station_name,
        network,
        measured_date,
        count(pm10_ugm3)            as pm10_hours,
        count(pm25_ugm3)            as pm25_hours,
        avg(pm10_ugm3)              as pm10_avg,
        avg(pm25_ugm3)              as pm25_avg,
        max(pm10_ugm3)              as pm10_max_ugm3,
        max(pm25_ugm3)              as pm25_max_ugm3,
        max(o3_ppm)                 as o3_max_ppm,
        avg(no2_ppm)                as no2_avg,
        max(khai)                   as khai_max
    from {{ ref('stg_airkorea__station_hourly') }}
    group by station_code, station_name, network, measured_date
),

gu as (
    select distinct gu_code, gu_name
    from {{ ref('dim_dong') }}
)

select
    d.station_code,
    d.station_name,
    d.network,
    g.gu_code,
    d.measured_date,
    to_char(d.measured_date, 'YYYYMMDD')::int                                                     as date_key,
    d.pm10_hours,
    d.pm25_hours,
    case when d.pm10_hours >= {{ var('air_quality_min_hours') }} then round(d.pm10_avg, 1) end    as pm10_avg_ugm3,
    case when d.pm25_hours >= {{ var('air_quality_min_hours') }} then round(d.pm25_avg, 1) end    as pm25_avg_ugm3,
    d.pm10_max_ugm3,
    d.pm25_max_ugm3,
    d.o3_max_ppm,
    round(d.no2_avg, 4)                                                                           as no2_avg_ppm,
    d.khai_max
from daily d
left join gu g on d.network = '도시대기' and g.gu_name = d.station_name
