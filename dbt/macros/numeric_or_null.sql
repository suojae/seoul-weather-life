{#- 숫자가 아니면 null. 에어코리아는 결측을 "-"로 준다 (점검·통신장애 시간). -#}
{% macro numeric_or_null(expr) -%}
    case when {{ expr }} ~ '^-?[0-9]+(\.[0-9]+)?$' then ({{ expr }})::numeric end
{%- endmacro %}
