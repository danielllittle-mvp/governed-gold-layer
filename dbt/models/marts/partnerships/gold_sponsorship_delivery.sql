-- Grain: one row per contracted asset per game.
-- The grain test uses source_game_id, because two unmatched games for one
-- asset would both carry game_id '-1'.
select
    d.asset_id,
    d.game_id as source_game_id,
    coalesce(g.game_id, '-1') as game_id,
    d.sponsor_id,
    g.game_date,
    d.units_contracted,
    d.units_delivered,
    -- Extra units on one asset must not hide a shortfall on another.
    least(d.units_delivered, d.units_contracted) as units_credited,
    d.contracted_value,
    -- Delivery beyond the contract earns no additional value.
    case
        when d.units_contracted > 0
            then d.contracted_value
                * least(d.units_delivered, d.units_contracted)
                / d.units_contracted
        else 0
    end as delivered_value
from {{ source('partnerships', 'silver_sponsorship_delivery') }} as d
left join {{ ref('gold_game') }} as g
    on d.game_id = g.game_id
