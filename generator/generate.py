"""Generate synthetic batches of silver data as CSV files.

The same scenario always produces the same files.  No real team, player,
customer, sponsor or vendor data is used.

    python generator/generate.py season
    python generator/generate.py duplicate_tickets
"""

import argparse
import csv
import random
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

SEED = 2026
SEASON = "2025-26"
HOME_TEAM = "TM01"
TEAMS = [f"TM{n:02d}" for n in range(1, 9)]
PLAYERS_PER_TEAM = 10
SEASON_GAMES = 20
SEATS_PER_GAME = 400
SPONSOR_ASSETS = [
    # asset_id, sponsor_id, units promised per game, contracted value per game
    ("AST01", "SP01", 10, "5000.00"),
    ("AST02", "SP01", 8, "12000.00"),
    ("AST03", "SP02", 6, "3000.00"),
    ("AST04", "SP02", 4, "8000.00"),
    ("AST05", "SP03", 12, "4800.00"),
    ("AST06", "SP04", 2, "15000.00"),
]

SCENARIOS = {
    "season": "A clean season of home games",
    "duplicate_tickets": "One game whose ticket file repeats 25 rows",
    "unmatched_sponsorship": "One game with sponsorship rows for an unknown game",
    "missing_free_throw": "One game whose possessions are one point short",
}


def cents(value):
    return Decimal(value).quantize(Decimal("0.01"))


def players():
    """Yield (number, team_id) for every player."""
    for index in range(len(TEAMS) * PLAYERS_PER_TEAM):
        yield index + 1, TEAMS[index // PLAYERS_PER_TEAM]


def tracking_ids(team_id):
    return [f"T{500 + number}" for number, team in players() if team == team_id]


def reference_tables():
    return {
        "silver_teams": [
            {"team_id": team, "team_name": f"Club {team[-2:]}"} for team in TEAMS
        ],
        "silver_stats_players": [
            {
                "stats_player_id": f"S{1000 + number}",
                "full_name": f"Player {number:03d}",
                "position": ("Guard", "Forward", "Center")[number % 3],
            }
            for number, _ in players()
        ],
        "silver_tracking_players": [
            {
                "tracking_player_id": f"T{500 + number}",
                "full_name": f"Player {number:03d}",
            }
            for number, _ in players()
        ],
    }


def play_game(rng, game_id, home, away):
    """Simulate a game and return its possessions, shots and final score."""
    score = {home: 0, away: 0}
    strength = {home: rng.gauss(0.01, 0.04), away: rng.gauss(0, 0.04)}
    possessions, shots = [], []

    def play_period(period, count, seconds):
        for index in range(count):
            offense, defense = (home, away) if index % 2 == 0 else (away, home)
            possession_id = f"{game_id}-{len(possessions) + 1:04d}"
            turnover = rng.random() < 0.13
            points = 0
            if not turnover:
                is_three = rng.random() < 0.38
                value = 3 if is_three else 2
                chance = (0.37 if is_three else 0.55) + strength[offense]
                made = rng.random() < chance
                fouled = rng.random() < 0.10
                free_throws = (1 if made else value) if fouled else 0
                points = value * made
                points += sum(rng.random() < 0.78 for _ in range(free_throws))
                distance = rng.uniform(23.8, 27) if is_three else rng.uniform(1, 21)
                across = rng.uniform(-0.8, 0.8)
                shots.append(
                    {
                        "shot_id": f"{possession_id}-S",
                        "possession_id": possession_id,
                        "game_id": game_id,
                        "team_id": offense,
                        "tracking_player_id": rng.choice(tracking_ids(offense)),
                        "location_x": round(distance * across, 1),
                        "location_y": round(distance * (1 - across**2) ** 0.5, 1),
                        "shot_value": value,
                        "shot_made": made,
                        "shooter_fouled": fouled,
                    }
                )
            possessions.append(
                {
                    "possession_id": possession_id,
                    "game_id": game_id,
                    "offense_team_id": offense,
                    "defense_team_id": defense,
                    "period": period,
                    "seconds_remaining": seconds - index * seconds // count,
                    "score_margin": score[offense] - score[defense],
                    "points": points,
                    "ended_in_turnover": turnover,
                }
            )
            score[offense] += points

    for period in range(1, 5):
        play_period(period, 50, 720)
    period = 5
    while score[home] == score[away]:
        play_period(period, 20, 300)
        period += 1
    return possessions, shots, score


def sell_tickets(rng, game_id, game_date):
    rows = []
    seat = 0
    order = 0
    while seat < SEATS_PER_GAME:
        order += 1
        party = min(rng.randint(1, 4), SEATS_PER_GAME - seat)
        account = f"AC{rng.randint(1, 1500):05d}"
        kind = "comp" if rng.random() < 0.04 else "sale"
        sold_on = game_date - timedelta(days=rng.randint(3, 90))
        discount_rate = Decimal(rng.choice(["0", "0", "0", "0.10", "0.20"]))
        refunded = kind == "sale" and rng.random() < 0.04
        for _ in range(party):
            seat += 1
            face = Decimal(0) if kind == "comp" else Decimal(140 - 30 * (seat * 4 // 401))
            discount = cents(face * discount_rate)
            row = {
                "transaction_id": f"{game_id}-T{order:04d}",
                "seat_id": f"SEAT{seat:04d}",
                "game_id": game_id,
                "account_id": account,
                "transaction_type": kind,
                "transaction_date": sold_on,
                "face_value": cents(face),
                "discount": discount,
                "fee": cents((face - discount) * Decimal("0.12")),
                "tax": cents((face - discount) * Decimal("0.07")),
            }
            rows.append(row)
            if refunded:
                rows.append(
                    row
                    | {
                        "transaction_id": f"{game_id}-R{order:04d}",
                        "transaction_type": "refund",
                        "transaction_date": sold_on + timedelta(days=2),
                    }
                )
    return rows


def deliver_sponsorships(rng, game_id):
    return [
        {
            "asset_id": asset_id,
            "game_id": game_id,
            "sponsor_id": sponsor_id,
            "units_contracted": units,
            # Mostly complete, sometimes one or two short, sometimes one over.
            "units_delivered": max(0, units + rng.choice([0, 0, 0, 0, 1, -1, -2])),
            "contracted_value": value,
        }
        for asset_id, sponsor_id, units, value in SPONSOR_ASSETS
    ]


def build_games(rng, first_number, count):
    tables = {
        name: []
        for name in (
            "silver_schedule",
            "silver_ticket_transactions",
            "silver_sponsorship_delivery",
            "silver_possessions",
            "silver_shots",
        )
    }
    for number in range(first_number, first_number + count):
        game_id = f"GM{number:03d}"
        game_date = date(2025, 10, 24) + timedelta(days=(number - 1) * 7)
        away = TEAMS[1 + (number - 1) % (len(TEAMS) - 1)]
        possessions, shots, score = play_game(rng, game_id, HOME_TEAM, away)
        tables["silver_possessions"] += possessions
        tables["silver_shots"] += shots
        tables["silver_schedule"].append(
            {
                "game_id": game_id,
                "season": SEASON,
                "game_date": game_date,
                "home_team_id": HOME_TEAM,
                "away_team_id": away,
                "home_score": score[HOME_TEAM],
                "away_score": score[away],
            }
        )
        tables["silver_ticket_transactions"] += sell_tickets(rng, game_id, game_date)
        tables["silver_sponsorship_delivery"] += deliver_sponsorships(rng, game_id)
    return tables


def build(scenario):
    """Return {table name: rows} for a scenario."""
    rng = random.Random(f"{SEED}-{scenario}")
    if scenario == "season":
        return reference_tables() | build_games(rng, 1, SEASON_GAMES)

    # Each defect uses its own game, so the scenarios can be loaded in any order.
    game_number = SEASON_GAMES + list(SCENARIOS).index(scenario)
    tables = build_games(rng, game_number, 1)
    if scenario == "duplicate_tickets":
        tickets = tables["silver_ticket_transactions"]
        tickets += [row for row in tickets if row["transaction_type"] == "sale"][:25]
    elif scenario == "unmatched_sponsorship":
        for row in tables["silver_sponsorship_delivery"][:2]:
            row["game_id"] = "GM999"
    elif scenario == "missing_free_throw":
        scored = [row for row in tables["silver_possessions"] if row["points"] > 0]
        scored[0]["points"] -= 1
    return tables


def write_batch(tables, folder):
    folder.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        with open(folder / f"{name}.csv", "w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("scenario", choices=SCENARIOS)
    parser.add_argument("--out", type=Path, default=Path("data"))
    args = parser.parse_args()

    tables = build(args.scenario)
    folder = args.out / args.scenario
    write_batch(tables, folder)
    print(f"{SCENARIOS[args.scenario]}, written to {folder}")
    for name, rows in tables.items():
        print(f"  {name:<30}{len(rows):>7,} rows")


if __name__ == "__main__":
    main()
