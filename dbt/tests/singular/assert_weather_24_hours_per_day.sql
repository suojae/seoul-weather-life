-- 관측소마다 하루 24시간이 모두 있어야 한다. 빠진 시간이 있으면 시간대별 분석이 비어 보인다.
select station_id, observed_date, count(*) as hours
from {{ ref('fct_weather_hourly') }}
group by station_id, observed_date
having count(*) <> 24
