-- 이용권별 건수의 합이 전체 이용 건수와 같아야 한다 (이용권 분류에서 빠지는 행이 없는지).
select rent_date, station_no, rides, rides_season_pass + rides_day_pass + rides_other_pass as split_sum
from {{ ref('fct_bike_rides_daily') }}
where rides <> rides_season_pass + rides_day_pass + rides_other_pass
