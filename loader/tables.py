"""Silver table definitions: schema, columns, key and required columns."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Table:
    schema: str
    columns: dict
    key: tuple
    nullable: tuple = ()

    @property
    def required(self):
        return [name for name in self.columns if name not in self.nullable]


MONEY = "DECIMAL(12,2)"

# Reference tables come first, so that they are published before the facts.
TABLES = {
    "silver_teams": Table(
        "schedule",
        {"team_id": "STRING", "team_name": "STRING"},
        ("team_id",),
    ),
    "silver_schedule": Table(
        "schedule",
        {
            "game_id": "STRING",
            "season": "STRING",
            "game_date": "DATE",
            "home_team_id": "STRING",
            "away_team_id": "STRING",
            "home_score": "INT",
            "away_score": "INT",
        },
        ("game_id",),
    ),
    "silver_stats_players": Table(
        "league_stats",
        {"stats_player_id": "STRING", "full_name": "STRING", "position": "STRING"},
        ("stats_player_id",),
        nullable=("position",),
    ),
    "silver_tracking_players": Table(
        "player_tracking",
        {"tracking_player_id": "STRING", "full_name": "STRING"},
        ("tracking_player_id",),
    ),
    "silver_ticket_transactions": Table(
        "ticketing",
        {
            "transaction_id": "STRING",
            "seat_id": "STRING",
            "game_id": "STRING",
            "account_id": "STRING",
            "transaction_type": "STRING",
            "transaction_date": "DATE",
            "face_value": MONEY,
            "discount": MONEY,
            "fee": MONEY,
            "tax": MONEY,
        },
        ("transaction_id", "seat_id"),
    ),
    "silver_sponsorship_delivery": Table(
        "partnerships",
        {
            "asset_id": "STRING",
            "game_id": "STRING",
            "sponsor_id": "STRING",
            "units_contracted": "INT",
            "units_delivered": "INT",
            "contracted_value": MONEY,
        },
        ("asset_id", "game_id"),
    ),
    "silver_possessions": Table(
        "player_tracking",
        {
            "possession_id": "STRING",
            "game_id": "STRING",
            "offense_team_id": "STRING",
            "defense_team_id": "STRING",
            "period": "INT",
            "seconds_remaining": "INT",
            "score_margin": "INT",
            "points": "INT",
            "ended_in_turnover": "BOOLEAN",
        },
        ("possession_id",),
    ),
    "silver_shots": Table(
        "player_tracking",
        {
            "shot_id": "STRING",
            "possession_id": "STRING",
            "game_id": "STRING",
            "team_id": "STRING",
            "tracking_player_id": "STRING",
            "location_x": "DOUBLE",
            "location_y": "DOUBLE",
            "shot_value": "INT",
            "shot_made": "BOOLEAN",
            "shooter_fouled": "BOOLEAN",
        },
        ("shot_id",),
    ),
}
