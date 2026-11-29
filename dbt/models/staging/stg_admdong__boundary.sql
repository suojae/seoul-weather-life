-- 서울 행정동 경계. 가장 최근 스냅샷의 행정동 하나가 한 행.
-- 원본은 전국이라 시도 코드 11(서울)만 남긴다. 좌표계는 WGS84 (EPSG:4326).

with source as (
    select src.dt, src.record, src.loaded_at
    from {{ source('raw', 'admdong_boundary') }} src
    where src.dt = (select max(latest.dt) from {{ source('raw', 'admdong_boundary') }} latest)
      and src.record -> 'properties' ->> 'sido' = '11'
)

select
    record -> 'properties' ->> 'adm_cd'        as dong_code,       -- 통계청 행정구역분류 8자리
    record -> 'properties' ->> 'adm_cd2'       as dong_code_mois,  -- 행정안전부 행정기관코드 10자리
    split_part(record -> 'properties' ->> 'adm_nm', ' ', 3) as dong_name,
    record -> 'properties' ->> 'sgg'           as gu_code,
    record -> 'properties' ->> 'sggnm'         as gu_name,
    record -> 'properties' ->> 'adm_nm'        as full_name,
    st_multi(st_setsrid(st_geomfromgeojson(record ->> 'geometry'), 4326)) as geom,
    dt                                         as snapshot_date,
    loaded_at
from source
