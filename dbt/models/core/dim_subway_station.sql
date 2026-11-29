-- 지하철역 차원. 승하차 데이터에 나오는 호선 × 역명 하나가 한 행 (= fct_subway_ridership의 역 키).
-- 승하차 데이터에는 역 ID가 없어 역사 마스터와 이름으로 맞춘다.
--   1) 호선 + 역명    호선명이 다르면 seeds/subway_line_map.csv로 바꿔 맞춘다
--   2) 역명만          호선 매칭이 안 될 때. 환승역은 노선마다 좌표가 조금씩 달라 코드가 가장 작은 행을 쓴다
--   역명이 다르면 seeds/subway_station_aliases.csv로 먼저 바꾼다.
-- 수도권 역도 있으므로 서울 밖 역은 dong_code가 null이다.

with ridership as (
    select distinct line_name, station_name
    from {{ ref('stg_seoul__subway_daily') }}
),

keyed as (
    select
        r.line_name,
        r.station_name,
        {{ station_name_key('coalesce(a.master_station_name, r.station_name)') }} as name_key,
        a.master_station_name is not null as via_alias
    from ridership r
    left join {{ ref('subway_station_aliases') }} a on a.ridership_station_name = r.station_name
),

routes as (
    select k.*, coalesce(m.master_route, k.line_name) as route_name
    from keyed k
    left join {{ ref('subway_line_map') }} m on m.ridership_line = k.line_name
),

master as (
    select *, {{ station_name_key('station_name') }} as name_key
    from {{ ref('stg_seoul__subway_station') }}
),

by_line as (
    select distinct on (r.line_name, r.station_name)
        r.line_name, r.station_name, r.via_alias, m.station_code, m.route_name, m.lat, m.lng,
        'line+name' as match_method
    from routes r
    join master m on m.route_name = r.route_name and m.name_key = r.name_key
    order by r.line_name, r.station_name, m.station_code
),

by_name as (
    select distinct on (k.line_name, k.station_name)
        k.line_name, k.station_name, k.via_alias, m.station_code, m.route_name, m.lat, m.lng, 'name' as match_method
    from keyed k
    join master m on m.name_key = k.name_key
    where not exists (
        select 1
        from by_line b
        where b.line_name = k.line_name and b.station_name = k.station_name
    )
    order by k.line_name, k.station_name, m.station_code
),

matched as (
    select * from by_line
    union all
    select * from by_name
),

located as (
    select
        r.line_name,
        r.station_name,
        m.station_code                    as master_station_code,
        m.route_name                      as master_route_name,
        case when m.match_method is null then null
             when m.via_alias then m.match_method || '+alias'
             else m.match_method end      as match_method,
        m.lat,
        m.lng,
        case when m.lat is not null then st_setsrid(st_makepoint(m.lng, m.lat), 4326) end as geom
    from ridership r
    left join matched m using (line_name, station_name)
)

select
    md5(l.line_name || '|' || l.station_name) as station_key,
    l.*,
    d.dong_code,
    d.dong_code is not null                   as is_seoul
from located l
left join {{ ref('dim_dong') }} d on st_contains(d.geom, l.geom)
