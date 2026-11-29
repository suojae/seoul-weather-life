{{ config(indexes=[{'columns': ['geom'], 'type': 'gist'}]) }}

-- 서울 행정동 차원. 모든 주제를 잇는 공간 축이다.
-- 대여소·역·관측소 좌표를 이 경계에 공간 조인해 dong_code를 붙인다.

select
    dong_code,
    dong_code_mois,
    dong_name,
    gu_code,
    gu_name,
    full_name,
    geom,
    st_pointonsurface(geom)                          as label_point,   -- 경계 안에 반드시 들어가는 대표점
    round((st_area(geom::geography) / 1e6)::numeric, 3) as area_km2,
    snapshot_date                                    as boundary_snapshot_date
from {{ ref('stg_admdong__boundary') }}
