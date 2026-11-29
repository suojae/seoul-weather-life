-- 날짜 차원. 하루 한 행. 모든 팩트가 공유한다 (date_key = YYYYMMDD).
-- 범위는 dbt_project.yml의 vars(dim_date_start, dim_date_end).

with days as (
    select d::date as date_day
    from generate_series(
        '{{ var("dim_date_start") }}'::date,
        '{{ var("dim_date_end") }}'::date,
        interval '1 day'
    ) as d
),

holidays as (
    -- 같은 날 공휴일이 둘이면 이름을 이어 붙인다
    select holiday_date, string_agg(holiday_name, ', ' order by holiday_name) as holiday_name
    from {{ ref('stg_kasi__holidays') }}
    group by holiday_date
)

select
    to_char(d.date_day, 'YYYYMMDD')::int                     as date_key,
    d.date_day                                               as date_day,
    extract(year from d.date_day)::int                       as year,
    extract(quarter from d.date_day)::int                    as quarter,
    extract(month from d.date_day)::int                      as month,
    extract(day from d.date_day)::int                        as day_of_month,
    extract(isodow from d.date_day)::int                     as day_of_week,      -- 1 = 월요일
    (array['월','화','수','목','금','토','일'])[extract(isodow from d.date_day)::int] as weekday_name,
    extract(isodow from d.date_day) in (6, 7)                as is_weekend,
    h.holiday_date is not null                               as is_holiday,
    h.holiday_name,
    not (extract(isodow from d.date_day) in (6, 7) or h.holiday_date is not null) as is_workday,
    case
        when extract(month from d.date_day) in (3, 4, 5)  then '봄'
        when extract(month from d.date_day) in (6, 7, 8)  then '여름'
        when extract(month from d.date_day) in (9, 10, 11) then '가을'
        else '겨울'
    end                                                      as season
from days d
left join holidays h on h.holiday_date = d.date_day
