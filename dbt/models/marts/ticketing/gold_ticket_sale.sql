-- Grain: one row per seat per ticket transaction.
-- Silver stores positive amounts as the vendor sent them.  Refunds become
-- negative here, so every measure can be summed without a filter.
with signed as (
    select
        *,
        case transaction_type
            when 'sale' then 1
            when 'refund' then -1
            else 0
        end as direction
    from {{ source('ticketing', 'silver_ticket_transactions') }}
)

select
    t.transaction_id,
    t.seat_id,
    coalesce(g.game_id, '-1') as game_id,
    t.account_id,
    t.transaction_type,
    t.transaction_date as sale_date,
    g.game_date,
    t.direction * t.face_value as face_value,
    t.direction * t.discount as discount,
    t.direction * t.fee as fee,
    t.direction * t.tax as tax,
    case
        when t.transaction_type = 'sale'
            then t.face_value - t.discount + t.fee + t.tax
        else 0
    end as gross_amount,
    t.direction * (t.face_value - t.discount) as net_amount,
    t.direction as net_paid_seats
from signed as t
left join {{ ref('gold_game') }} as g
    on t.game_id = g.game_id
