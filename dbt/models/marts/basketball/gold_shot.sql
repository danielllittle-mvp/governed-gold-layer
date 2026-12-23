-- Grain: one row per shot attempt.
select
    s.shot_id,
    s.possession_id,
    coalesce(g.game_id, '-1') as game_id,
    coalesce(t.team_id, '-1') as team_id,
    coalesce(p.player_id, '-1') as shooter_id,
    g.game_date,
    s.location_x,
    s.location_y,
    s.shot_value,
    s.shot_made,
    s.shooter_fouled,
    -- A fouled miss becomes free throws and is not a field goal attempt.
    not (s.shooter_fouled and not s.shot_made) as counts_as_fga
from {{ source('player_tracking', 'silver_shots') }} as s
left join {{ ref('gold_game') }} as g
    on s.game_id = g.game_id
left join {{ ref('gold_team') }} as t
    on s.team_id = t.team_id
left join {{ ref('gold_player') }} as p
    on s.tracking_player_id = p.tracking_player_id
