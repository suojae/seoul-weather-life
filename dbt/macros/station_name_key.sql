{#- 역명 비교용 키: 괄호 부기("삼각지(전쟁기념관)")와 공백을 지운다. -#}
{% macro station_name_key(column) -%}
    replace(regexp_replace({{ column }}, '\(.*?\)', '', 'g'), ' ', '')
{%- endmacro %}
