from check_gold_models import problems

KEY_TEST = {"test_metadata": {"name": "unique"}, "config": {"severity": "ERROR"}}


def model(**changes):
    good = {
        "name": "gold_example",
        "raw_code": "-- Grain: one row per example.\nselect 1 as id",
        "description": "One row per example.",
        "columns": {"id": {"description": "Primary key."}},
        "config": {"materialized": "view", "meta": {"owner": "ticketing"}},
    }
    return good | changes


def test_a_complete_view_passes():
    assert problems(model(), [KEY_TEST]) == []


def test_the_grain_must_come_first():
    assert problems(model(raw_code="select 1 as id"), [KEY_TEST]) == [
        "the first line does not state the grain"
    ]


def test_a_warning_does_not_count_as_a_key_test():
    warning = KEY_TEST | {"config": {"severity": "warn"}}
    assert problems(model(), [warning]) == ["no test enforces its key"]


def test_a_table_needs_a_decision_record(tmp_path):
    table = model(config={"materialized": "table", "meta": {"owner": "ticketing"}})
    assert len(problems(table, [KEY_TEST], tmp_path)) == 1
    (tmp_path / "gold_example.md").write_text("Too slow as a view.")
    assert problems(table, [KEY_TEST], tmp_path) == []
