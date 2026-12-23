-- Grain: one row per player, plus one unknown member with player_id '-1'.
-- The reviewed crosswalk joins the two feeds into one canonical player_id.
select
    x.player_id,
    x.stats_player_id,
    x.tracking_player_id,
    coalesce(s.full_name, t.full_name) as player_name,
    s.position
from {{ ref('player_id_crosswalk') }} as x
left join {{ source('league_stats', 'silver_stats_players') }} as s
    on x.stats_player_id = s.stats_player_id
left join {{ source('player_tracking', 'silver_tracking_players') }} as t
    on x.tracking_player_id = t.tracking_player_id

union all

select
    '-1' as player_id,
    cast(null as string) as stats_player_id,
    cast(null as string) as tracking_player_id,
    'Unknown' as player_name,
    cast(null as string) as position
