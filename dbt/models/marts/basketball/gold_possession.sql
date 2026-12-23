-- Grain: one row per possession.
select
    p.possession_id,
    coalesce(g.game_id, '-1') as game_id,
    coalesce(o.team_id, '-1') as offense_team_id,
    coalesce(d.team_id, '-1') as defense_team_id,
    g.game_date,
    p.period,
    p.seconds_remaining,
    p.score_margin,
    -- All points on the possession count, including free throws.
    p.points,
    p.ended_in_turnover,
    p.period = 4
        and p.seconds_remaining <= {{ var('garbage_time_max_seconds') }}
        and abs(p.score_margin) >= {{ var('garbage_time_min_margin') }}
        as is_garbage_time
from {{ source('player_tracking', 'silver_possessions') }} as p
left join {{ ref('gold_game') }} as g
    on p.game_id = g.game_id
left join {{ ref('gold_team') }} as o
    on p.offense_team_id = o.team_id
left join {{ ref('gold_team') }} as d
    on p.defense_team_id = d.team_id
