-- 날씨 유형 차원. 정의와 우선순위는 seeds/weather_types.csv.

select weather_type_code, weather_type_name, priority, rule
from {{ ref('weather_types') }}
