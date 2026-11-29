-- 따릉이 대여소 차원. 현재 운영 중인 대여소 하나가 한 행 (최근 스냅샷 기준). 팩트와는 station_no로 잇는다.
-- 좌표가 행정동 경계 안에 있으면 그 동을, 경계에서 조금 벗어나면 가장 가까운 동(300m 이내)을 붙인다.
-- 2026-11 기준 4곳이 nearest다. 시 경계 바로 밖(하남 북위례, 6~33m)과 공원 입구(229m).
-- 이력 관리(SCD Type 2)는 스냅샷이 쌓인 뒤 dbt snapshot으로 따로 한다.

with stations as (
    select
        *,
        case when lat is not null and lng is not null
             then st_setsrid(st_makepoint(lng, lat), 4326) end as geom
    from {{ ref('stg_seoul__bike_station') }}
),

contained as (
    select s.station_id, d.dong_code
    from stations s
    join {{ ref('dim_dong') }} d on st_contains(d.geom, s.geom)
),

nearest as (
    select s.station_id, n.dong_code
    from stations s
    cross join lateral (
        select d.dong_code
        from {{ ref('dim_dong') }} d
        where st_dwithin(d.geom::geography, s.geom::geography, 300)
        order by d.geom <-> s.geom
        limit 1
    ) n
    where s.geom is not null
      and s.station_id not in (select c.station_id from contained c)
)

select
    s.station_id,
    s.station_no,
    s.station_name,
    s.gu_name                                         as gu_name_source,  -- 원본이 적은 구 (참고용)
    s.address,
    s.address_detail,
    s.dock_count,
    s.lat,
    s.lng,
    s.geom,
    coalesce(c.dong_code, n.dong_code)                as dong_code,
    case when c.dong_code is not null then 'contains'
         when n.dong_code is not null then 'nearest' end as dong_match,
    s.snapshot_date
from stations s
left join contained c using (station_id)
left join nearest n using (station_id)
