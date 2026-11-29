-- 시간 차원. 0~23시 한 행. 시간대 구분은 출퇴근 영향을 보기 위한 것이다.

select
    h                                                    as hour,
    case
        when h between 0 and 5   then '심야'
        when h between 6 and 6   then '새벽'
        when h between 7 and 9   then '출근'
        when h between 10 and 16 then '낮'
        when h between 17 and 19 then '퇴근'
        else '저녁'
    end                                                  as time_band,
    h between 7 and 9 or h between 17 and 19             as is_commute,
    h between 6 and 17                                   as is_daytime
from generate_series(0, 23) as h
