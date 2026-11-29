{#
  증분 팩트의 입력 필터. 지난 실행 이후 새로 적재된(loaded_at이 더 큰) 행만 고른다.
  raw는 dt 파티션 단위로 통째로 교체되므로, 다시 적재한 날짜는 그날 행이 모두 새 loaded_at을 갖는다.
  팩트는 날짜 키로 delete+insert 하므로 백필·재적재한 날짜도 통째로 바뀐다.
#}
{% macro new_loads(column='loaded_at') %}
  {%- if is_incremental() %}
    where {{ column }} > (select coalesce(max(loaded_at), '-infinity') from {{ this }})
  {%- endif %}
{% endmacro %}
