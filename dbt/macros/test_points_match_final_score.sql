{#
  Fails for each team and game where possession points differ from the final
  score.  Games with no possessions loaded are not compared.
#}
{% test points_match_final_score(model, game_model) %}

with scored as (
    select
        game_id,
        offense_team_id as team_id,
        sum(points) as possession_points
    from {{ model }}
    where game_id <> '-1'
    group by game_id, offense_team_id
),

final_scores as (
    select game_id, home_team_id as team_id, home_score as final_score
    from {{ game_model }}
    union all
    select game_id, away_team_id as team_id, away_score as final_score
    from {{ game_model }}
)

select
    f.game_id,
    f.team_id,
    f.final_score,
    s.possession_points
from final_scores as f
left join scored as s
    on f.game_id = s.game_id
    and f.team_id = s.team_id
where f.game_id in (select game_id from scored)
    and coalesce(s.possession_points, 0) <> f.final_score

{% endtest %}
