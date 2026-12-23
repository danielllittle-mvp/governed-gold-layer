import copy

import glossary
import pytest


@pytest.fixture
def current():
    return copy.deepcopy(glossary.load())


def find(document, name):
    return next(metric for metric in document["metrics"] if metric["name"] == name)


def test_the_published_glossary_is_valid(current):
    assert glossary.problems(current) == []


def test_a_ratio_divides_two_sums(current):
    metric = find(current, "average_ticket_price")
    assert glossary.expression(metric) == "try_divide(sum(net_amount), sum(net_paid_seats))"


def test_a_ratio_cannot_be_additive(current):
    find(current, "points_per_possession")["additive"] = True
    assert "cannot be additive" in glossary.problems(current)[0]


def test_every_metric_needs_an_owner(current):
    find(current, "net_ticket_revenue")["owner"] = ""
    assert glossary.problems(current) == ["net_ticket_revenue is missing owner"]


def test_a_metric_cannot_be_defined_twice(current):
    current["metrics"].append(copy.deepcopy(find(current, "net_ticket_revenue")))
    assert "net_ticket_revenue is defined twice" in glossary.problems(current)
