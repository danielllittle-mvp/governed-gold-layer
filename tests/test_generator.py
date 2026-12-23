from collections import Counter

import generate


def points_by_game(tables):
    totals = Counter()
    for row in tables["silver_possessions"]:
        totals[row["game_id"], row["offense_team_id"]] += row["points"]
    return totals


def final_scores(tables):
    return {
        (game["game_id"], game[f"{side}_team_id"]): game[f"{side}_score"]
        for game in tables["silver_schedule"]
        for side in ("home", "away")
    }


def ticket_keys(tables):
    return Counter(
        (row["transaction_id"], row["seat_id"]) for row in tables["silver_ticket_transactions"]
    )


def test_a_scenario_always_produces_the_same_data():
    assert generate.build("season") == generate.build("season")


def test_the_season_is_clean():
    season = generate.build("season")
    assert points_by_game(season) == final_scores(season)
    assert max(ticket_keys(season).values()) == 1


def test_the_duplicate_batch_repeats_25_tickets():
    counts = ticket_keys(generate.build("duplicate_tickets"))
    assert sum(count - 1 for count in counts.values()) == 25


def test_the_free_throw_batch_is_one_point_short():
    batch = generate.build("missing_free_throw")
    assert sum(final_scores(batch).values()) - sum(points_by_game(batch).values()) == 1
