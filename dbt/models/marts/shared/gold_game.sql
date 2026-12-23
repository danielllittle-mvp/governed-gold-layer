-- Grain: one row per game, plus one unknown member with game_id '-1'.
select
    game_id,
    season,
    game_date,
    home_team_id,
    away_team_id,
    home_score,
    away_score
from {{ source('schedule', 'silver_schedule') }}

union all

select
    '-1' as game_id,
    'Unknown' as season,
    cast(null as date) as game_date,
    '-1' as home_team_id,
    '-1' as away_team_id,
    cast(null as int) as home_score,
    cast(null as int) as away_score
