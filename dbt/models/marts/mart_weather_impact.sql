-- 날씨 영향 마트. 행정동 × 날짜 한 행.
-- 그날 따릉이 이용·지하철 승하차가 "평소"보다 얼마나 늘거나 줄었는지 낸다.
--
-- 평소(기준선) = 같은 행정동 · 같은 달 · 같은 요일 그룹의 맑은 날 평균. 그날 자신은 뺀다.
--   요일 그룹: 요일마다 따로 본다(토요일과 일요일은 지하철 승하차가 30% 넘게 다르다).
--   공휴일은 무슨 요일이든 일요일과 묶는다 ('일·공휴일'). 평일 공휴일 이용 패턴이 일요일에 가깝다.
--   명절 연휴처럼 일요일보다도 이용이 적은 날은 기준선보다 낮게 나오므로 holiday_name을 같이 본다.
-- 날씨는 지금 ASOS 서울(var weather_station_id) 한 곳을 모든 행정동에 쓴다.
-- 서울시 전체로 볼 때는 증감률을 평균하지 말고 sum(실제) / sum(기준선) - 1로 계산한다.

with weather as (
    select w.*, t.weather_type_name
    from {{ ref('fct_weather_daily') }} w
    join {{ ref('dim_weather_type') }} t using (weather_type_code)
    where w.station_id = {{ var('weather_station_id') }}
),

bike as (
    select s.dong_code, f.rent_date as date_day, sum(f.rides) as rides
    from {{ ref('fct_bike_rides_daily') }} f
    join {{ ref('dim_bike_station') }} s using (station_no)
    where s.dong_code is not null
    group by s.dong_code, f.rent_date
),

subway as (
    select s.dong_code, f.use_date as date_day, sum(f.total_riders) as riders
    from {{ ref('fct_subway_ridership_daily') }} f
    join {{ ref('dim_subway_station') }} s using (station_key)
    where s.dong_code is not null            -- 서울 밖 역 제외
    group by s.dong_code, f.use_date
),

-- 소스마다 적재된 날짜 범위. 범위 안에서 행이 없는 날은 0건, 범위 밖은 모름(null)으로 둔다.
bike_range as (select min(date_day) as lo, max(date_day) as hi from bike),

subway_range as (select min(date_day) as lo, max(date_day) as hi from subway),

bike_dongs as (select distinct dong_code from bike),

subway_dongs as (select distinct dong_code from subway),

spine as (
    select d.dong_code, w.observed_date as date_day
    from (
        select dong_code from bike_dongs
        union
        select dong_code from subway_dongs
    ) d
    cross join weather w
),

daily as (
    select
        sp.dong_code,
        sp.date_day,
        case when bd.dong_code is not null and sp.date_day between br.lo and br.hi
             then coalesce(b.rides, 0) end           as bike_rides,
        case when sd.dong_code is not null and sp.date_day between sr.lo and sr.hi
             then coalesce(s.riders, 0) end          as subway_riders
    from spine sp
    cross join bike_range br
    cross join subway_range sr
    left join bike_dongs bd   on bd.dong_code = sp.dong_code
    left join subway_dongs sd on sd.dong_code = sp.dong_code
    left join bike b   on b.dong_code = sp.dong_code and b.date_day = sp.date_day
    left join subway s on s.dong_code = sp.dong_code and s.date_day = sp.date_day
),

enriched as (
    select
        x.*,
        d.date_key,
        d.year,
        d.month,
        d.weekday_name,
        d.is_workday,
        d.holiday_name,
        case when d.is_holiday or d.weekday_name = '일' then '일·공휴일' else d.weekday_name end as day_group,
        w.weather_type_code,
        w.weather_type_name,
        w.precipitation_mm,
        w.daytime_precipitation_mm,
        w.temp_max_c,
        w.temp_min_c,
        w.pm10_avg_ugm3,
        w.pm25_avg_ugm3
    from daily x
    join {{ ref('dim_date') }} d on d.date_day = x.date_day
    join weather w on w.observed_date = x.date_day
),

baseline as (
    select
        e.dong_code,
        e.date_day,
        avg(c.bike_rides)                            as bike_baseline,
        count(c.bike_rides)                          as bike_baseline_days,
        avg(c.subway_riders)                         as subway_baseline,
        count(c.subway_riders)                       as subway_baseline_days
    from enriched e
    left join enriched c
        on  c.dong_code = e.dong_code
        and c.year = e.year and c.month = e.month
        and c.day_group = e.day_group
        and c.weather_type_code = 'clear'
        and c.date_day <> e.date_day
    group by e.dong_code, e.date_day
)

select
    e.dong_code,
    g.gu_name,
    g.dong_name,
    e.date_key,
    e.date_day,
    e.weekday_name,
    e.is_workday,
    e.holiday_name,
    e.day_group,
    e.weather_type_code,
    e.weather_type_name,
    e.precipitation_mm,
    e.daytime_precipitation_mm,
    e.temp_max_c,
    e.temp_min_c,
    e.pm10_avg_ugm3,
    e.pm25_avg_ugm3,
    e.bike_rides,
    round(b.bike_baseline, 1)                                                        as bike_baseline,
    b.bike_baseline_days,
    round(100 * (e.bike_rides / nullif(b.bike_baseline, 0) - 1), 1)                  as bike_change_pct,
    e.subway_riders,
    round(b.subway_baseline, 1)                                                      as subway_baseline,
    b.subway_baseline_days,
    round(100 * (e.subway_riders / nullif(b.subway_baseline, 0) - 1), 1)             as subway_change_pct
from enriched e
join baseline b using (dong_code, date_day)
join {{ ref('dim_dong') }} g using (dong_code)
