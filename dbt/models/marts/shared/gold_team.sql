-- Grain: one row per team, plus one unknown member with team_id '-1'.
select
    team_id,
    team_name
from {{ source('schedule', 'silver_teams') }}

union all

select
    '-1' as team_id,
    'Unknown' as team_name
