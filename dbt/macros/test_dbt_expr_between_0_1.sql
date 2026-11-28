{% test dbt_expr_between_0_1(model, column_name) %}
-- Fails for any non-null value outside [0, 1].
select {{ column_name }}
from {{ model }}
where {{ column_name }} is not null
  and ({{ column_name }} < 0 or {{ column_name }} > 1)
{% endtest %}
