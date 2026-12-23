"""Questions the application asks of the semantic layer.

Every figure comes from a metric view.  This module arranges the results and
never restates how a metric is calculated.
"""

from datetime import date, datetime
from decimal import Decimal

SALE_MONTH = "trunc(sale_date, 'MM')"
GAME_MONTH = "trunc(game_date, 'MM')"
MONTH = "CAST(:month AS DATE)"


def plain(value):
    """Convert database values to values that JSON can hold."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


class Questions:
    """`run(sql, parameters)` returns a list of rows."""

    def __init__(self, run, catalog):
        self.run = run
        self.gold = f"{catalog}.analytics"
        self.audit = f"{catalog}.load_audit"
        self.tickets = f"{self.gold}.metrics_ticket_sale"

    def ask(self, sql, names, **parameters):
        rows = self.run(sql, parameters)
        return [dict(zip(names, map(plain, row), strict=True)) for row in rows]

    def months(self):
        """Return every month that has a sale or a game."""
        rows = self.run(
            f"SELECT DISTINCT {SALE_MONTH}, {GAME_MONTH} FROM {self.gold}.gold_ticket_sale",
            {},
        )
        return sorted({plain(month)[:7] for row in rows for month in row if month})

    def reconciliation(self, month=None):
        """Walk from box office gross to corporate revenue.

        The box office counts a ticket when it is sold.  Corporate counts it when
        the game is played.  For a whole season the two dates cover the same
        tickets, so only a single month has timing steps.
        """
        day = {"month": f"{month}-01"} if month else {}
        sold = f"WHERE {SALE_MONTH} = {MONTH}" if month else ""
        played = f"WHERE {GAME_MONTH} = {MONTH}" if month else "WHERE game_date IS NOT NULL"

        names = ("gross", "fees", "taxes", "refunds")
        box_office = self.ask(
            "SELECT MEASURE(gross_ticket_sales), MEASURE(ticket_fees), "
            f"MEASURE(ticket_taxes), MEASURE(ticket_refunds) FROM {self.tickets} {sold}",
            names,
            **day,
        )[0]
        corporate = self.ask(
            f"SELECT MEASURE(net_ticket_revenue) FROM {self.tickets} {played}",
            ("net",),
            **day,
        )[0]
        ticketing = self.ask(
            f"SELECT MEASURE(net_ticket_revenue) FROM {self.tickets} {sold}",
            ("net",),
            **day,
        )[0]

        def moved(condition):
            return (
                self.ask(
                    f"SELECT MEASURE(net_ticket_revenue) FROM {self.tickets} WHERE {condition}",
                    ("net",),
                    **day,
                )[0]["net"]
                or 0
            )

        steps = [
            ("fees", "Remove service fees", "ticket_fees", -(box_office["fees"] or 0)),
            ("taxes", "Remove taxes", "ticket_taxes", -(box_office["taxes"] or 0)),
            ("refunds", "Subtract refunds", "ticket_refunds", -(box_office["refunds"] or 0)),
        ]
        timing = []
        if month:
            later = f"{SALE_MONTH} = {MONTH} AND {GAME_MONTH} <> {MONTH}"
            earlier = f"{SALE_MONTH} <> {MONTH} AND {GAME_MONTH} = {MONTH}"
            timing = [
                (
                    "other_games",
                    "Take out tickets for games in other months",
                    "net_ticket_revenue",
                    -moved(later),
                ),
                (
                    "other_sales",
                    "Add tickets sold in other months for this month's games",
                    "net_ticket_revenue",
                    moved(earlier),
                ),
            ]
        unmatched = moved("game_date IS NULL" + (f" AND {SALE_MONTH} = {MONTH}" if month else ""))
        if unmatched:
            timing.append(
                (
                    "unmatched",
                    "Take out tickets that match no game",
                    "net_ticket_revenue",
                    -unmatched,
                )
            )

        def total(label, metric, dated_by, amount):
            return {
                "label": label,
                "metric": metric,
                "dated_by": dated_by,
                "amount": amount or 0,
            }

        def listed(items):
            keys = ("id", "label", "metric", "amount")
            return [dict(zip(keys, item, strict=True)) for item in items]

        start = total("Box office gross", "gross_ticket_sales", "sale date", box_office["gross"])
        middle = total("Ticketing net", "net_ticket_revenue", "sale date", ticketing["net"])
        end = total("Corporate revenue", "net_ticket_revenue", "game date", corporate["net"])
        # Each half of the walk is checked against its own published figure.
        first = start["amount"] + sum(item[3] for item in steps) - middle["amount"]
        second = middle["amount"] + sum(item[3] for item in timing) - end["amount"]
        return {
            "month": month,
            "start": start,
            "deductions": listed(steps),
            "middle": middle,
            "timing": listed(timing),
            "end": end,
            "unexplained": round(first, 2) or round(second, 2),
        }

    def games(self):
        return self.ask(
            f"""
            SELECT g.game_id, g.game_date, g.home_team_id, h.team_name, g.home_score,
                   g.away_team_id, a.team_name, g.away_score
            FROM {self.gold}.gold_game AS g
            JOIN {self.gold}.gold_team AS h ON g.home_team_id = h.team_id
            JOIN {self.gold}.gold_team AS a ON g.away_team_id = a.team_id
            WHERE g.game_id <> '-1'
            ORDER BY g.game_date
            """,
            ("game_id", "game_date", "home_id", "home", "home_score")
            + ("away_id", "away", "away_score"),
        )

    def scorecard(self, game_id):
        """Return one game's results from every department."""

        def one(view, *metrics):
            measures = ", ".join(f"MEASURE({metric})" for metric in metrics)
            rows = self.ask(
                f"SELECT {measures} FROM {self.gold}.{view} WHERE game_id = :game",
                metrics,
                game=game_id,
            )
            return rows[0] if rows else dict.fromkeys(metrics)

        efficiency = self.ask(
            "SELECT offense_team_id, MEASURE(points_per_possession), "
            "MEASURE(points_per_possession_competitive) "
            f"FROM {self.gold}.metrics_possession WHERE game_id = :game "
            "GROUP BY offense_team_id",
            ("team_id", "points_per_possession", "points_per_possession_competitive"),
            game=game_id,
        )
        shooting = self.ask(
            "SELECT team_id, MEASURE(effective_field_goal_pct) "
            f"FROM {self.gold}.metrics_shot WHERE game_id = :game GROUP BY team_id",
            ("team_id", "effective_field_goal_pct"),
            game=game_id,
        )
        teams = {row["team_id"]: row for row in efficiency}
        for row in shooting:
            teams.setdefault(row["team_id"], {}).update(row)
        return {
            "business": one("metrics_ticket_sale", "net_ticket_revenue", "average_ticket_price")
            | one("metrics_sponsorship_delivery", "sponsorship_delivery_rate")
            | one("metrics_game_revenue", "total_game_revenue"),
            "teams": teams,
        }

    def loads(self):
        """Return the latest load and any quarantined batches."""
        published = self.ask(
            f"SELECT MAX(recorded_at) FROM {self.audit}.batch_events WHERE status = 'published'",
            ("at",),
        )
        failures = self.ask(
            f"SELECT batch_id, table_name, failure, row_count, recorded_at "
            f"FROM {self.audit}.batch_failures ORDER BY recorded_at DESC LIMIT 20",
            ("batch", "table", "failure", "rows", "at"),
        )
        return {"last_published": published[0]["at"], "quarantined": failures}
