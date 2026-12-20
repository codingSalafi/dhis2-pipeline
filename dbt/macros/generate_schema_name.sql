-- Use the schema names we chose (staging, marts) exactly as written.
-- Without this, dbt would name them analytics_staging and analytics_marts.
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name if custom_schema_name else target.schema }}
{%- endmacro %}
