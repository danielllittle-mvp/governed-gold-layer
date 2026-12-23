import pytest
from load import AlreadyLoadedError, BatchError, Loader, literal, read_batch

TEAMS = "team_id,team_name\n"


def write(folder, name, text):
    (folder / f"{name}.csv").write_text(text)


@pytest.mark.parametrize(
    ("value", "kind", "expected"),
    [
        ("", "INT", "NULL"),
        ("7", "INT", "7"),
        ("O'Hara", "STRING", "'O\\'Hara'"),
        ("back\\slash", "STRING", "'back\\\\slash'"),
        ("2025-11-07", "DATE", "DATE'2025-11-07'"),
        ("True", "BOOLEAN", "TRUE"),
        ("80.00", "DECIMAL(12,2)", "CAST(80.00 AS DECIMAL(12,2))"),
    ],
)
def test_values_become_sql(value, kind, expected):
    assert literal(value, kind) == expected


@pytest.mark.parametrize(
    ("value", "kind"),
    [("1); DROP TABLE x", "INT"), ("yes", "BOOLEAN"), ("NaN", "DECIMAL(12,2)"), ("soon", "DATE")],
)
def test_values_of_the_wrong_type_are_refused(value, kind):
    with pytest.raises(ValueError):
        literal(value, kind)


def test_unexpected_columns_are_refused(tmp_path):
    write(tmp_path, "silver_teams", "team_id,nickname\nTM01,Reds\n")
    with pytest.raises(BatchError, match="expected columns"):
        read_batch(tmp_path)


class Warehouse:
    """Stand in for Databricks: record statements and report chosen failures."""

    def __init__(self, duplicates=0):
        self.statements = []
        self.duplicates = duplicates

    def __call__(self, statement):
        self.statements.append(statement)
        if "duplicate key in batch" in statement:
            return [("duplicate key in batch", self.duplicates)]
        return []

    def reached_silver(self):
        return any("INSERT INTO dev.schedule.silver_teams" in s for s in self.statements)


def test_a_clean_batch_reaches_silver(tmp_path):
    write(tmp_path, "silver_teams", TEAMS + "TM01,Club 01\n")
    warehouse = Warehouse()
    assert Loader(warehouse, "dev").load(tmp_path) == []
    assert warehouse.reached_silver()


def test_a_failed_batch_never_reaches_silver(tmp_path):
    write(tmp_path, "silver_teams", TEAMS + "TM01,Club 01\nTM01,Club 01\n")
    warehouse = Warehouse(duplicates=1)
    assert Loader(warehouse, "dev").load(tmp_path) == [
        ("silver_teams", "duplicate key in batch", 1)
    ]
    assert not warehouse.reached_silver()


def test_a_batch_is_loaded_only_once(tmp_path):
    write(tmp_path, "silver_teams", TEAMS + "TM01,Club 01\n")

    def warehouse(statement):
        return [("published",)] if "SELECT status" in statement else []

    with pytest.raises(AlreadyLoadedError):
        Loader(warehouse, "dev").load(tmp_path)
