{#- dpf: fail-closed runtime guard ensuring policy_tag_* vars are set during dbt run/build (offline dbt parse has execute=false). -#}
{% macro assert_policy_tag(var_name) -%}
  {%- if execute and var('enforce_policy_tags', true) and (var(var_name, '') | string | trim == '') -%}
    {{ exceptions.raise_compiler_error("dpf fail-closed: dbt var '" ~ var_name ~ "' is empty. Pass --vars from `terraform output policy_tags` before building tagged tables.") }}
  {%- endif -%}
{%- endmacro %}
