{#
  Fails when the revenue steps leave a remainder, or when gold revenue differs
  from revenue calculated directly from silver (duplicated or lost rows).
#}
{% test revenue_reconciles(model, silver) %}

with gold as (
    select
        sum(gross_amount) as gross,
        sum(case when transaction_type = 'sale' then fee else 0 end) as fees,
        sum(case when transaction_type = 'sale' then tax else 0 end) as taxes,
        sum(case when transaction_type = 'refund' then net_amount else 0 end) as refunds,
        sum(net_amount) as net
    from {{ model }}
),

silver as (
    select
        sum(
            case transaction_type
                when 'sale' then face_value - discount
                when 'refund' then discount - face_value
                else 0
            end
        ) as net
    from {{ silver }}
)

select
    'steps leave a remainder' as failure,
    gross - fees - taxes + refunds - net as difference
from gold
where abs(gross - fees - taxes + refunds - net) >= 0.005

union all

select
    'gold differs from silver' as failure,
    gold.net - silver.net as difference
from gold
cross join silver
where abs(gold.net - silver.net) >= 0.005

{% endtest %}
