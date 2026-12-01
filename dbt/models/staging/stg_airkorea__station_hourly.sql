-- 에어코리아 측정소별 시간 측정정보. 측정소 × 시간 한 행. 확정 전 실시간 자료다.
-- 시각은 1시~24시 표기다. measured_hour 24는 그날의 마지막 시간(다음 날 0시)이고
-- measured_date는 그 표기를 따른다 (에어코리아 일평균도 1시~24시로 낸다).
-- 점검·통신장애 시간은 값이 "-"라 null이 되고, 사유는 *_flag에 남는다.

with source as (
    select dt, record, loaded_at
    from {{ source('raw', 'airkorea_station_hourly') }}
)

select
    record ->> 'stationCode'                                        as station_code,
    record ->> 'stationName'                                        as station_name,
    record ->> 'mangName'                                           as network,          -- 도시대기 · 도로변대기 등
    dt                                                              as measured_date,
    split_part(split_part(record ->> 'dataTime', ' ', 2), ':', 1)::int as measured_hour,
    dt + make_interval(hours => split_part(split_part(record ->> 'dataTime', ' ', 2), ':', 1)::int)
                                                                    as measured_at,      -- KST, 시간 끝 시각
    {{ numeric_or_null("record ->> 'pm10Value'") }}                 as pm10_ugm3,
    {{ numeric_or_null("record ->> 'pm25Value'") }}                 as pm25_ugm3,
    {{ numeric_or_null("record ->> 'o3Value'") }}                   as o3_ppm,
    {{ numeric_or_null("record ->> 'no2Value'") }}                  as no2_ppm,
    {{ numeric_or_null("record ->> 'coValue'") }}                   as co_ppm,
    {{ numeric_or_null("record ->> 'so2Value'") }}                  as so2_ppm,
    {{ numeric_or_null("record ->> 'khaiValue'") }}                 as khai,             -- 통합대기환경지수
    record ->> 'pm10Flag'                                           as pm10_flag,
    record ->> 'pm25Flag'                                           as pm25_flag,
    loaded_at
from source
