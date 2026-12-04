"""What a metric says of itself: all five are declared, none of them empty; every number of every tool declares one;
a source is one of the works the package names once; and the judged numbers with no published source are a list
held exact, which only shrinks."""
from __future__ import annotations

import pytest
from pydantic import BaseModel, ValidationError

from regression_linter import metrics
from regression_linter.changes.files import FILE_METRICS, FileClass
from regression_linter.changes.spread import COUNT_METRICS, Count
from regression_linter.coupling import metrics as coupling
from regression_linter.duplication.representations import Record
from regression_linter.metrics import NO_SOURCE, Better, Metric

ADVICE = "split the function into named steps"
NOT_A_FIX = "joining lines so the function is shorter"
#: Each judged number (`Better.LOWER`) whose metric has no published source, by its model and field. Held exact both
#: ways: a source found for one takes it off; a new number without one must be added here, in plain sight.
UNSOURCED = frozenset({
    ("Crossing", "imports"),
    ("Crossing", "files_importing"),
    ("EnumerationSites", "silent_catch_alls"),
})
#: Each metric drawn from a published work that names no antipattern, by its model and field. Held exact both
#: ways: Martin's afferent and efferent coupling are measures, and no antipattern is named for them yet.
NAMELESS = frozenset({
    ("Numbers", "most_dependants"),
    ("Numbers", "most_dependencies"),
})


def test_a_metric_with_no_published_source_says_so() -> None:
    metric = Metric(antipattern=None, source=NO_SOURCE, better=Better.LOWER, advice=ADVICE, not_a_fix=NOT_A_FIX)
    assert metric.source == NO_SOURCE and metric.better is Better.LOWER


@pytest.mark.parametrize("field", ["source", "advice", "not_a_fix"])
def test_no_field_of_a_metric_is_empty(field: str) -> None:
    declared = {"antipattern": None, "source": NO_SOURCE, "better": Better.LOWER, "advice": ADVICE,
                "not_a_fix": NOT_A_FIX}
    with pytest.raises(ValidationError):
        Metric.model_validate({**declared, field: ""})


def coupling_models() -> list[type[BaseModel]]:
    """Every model of the coupling gate with a field that carries a rule, read from the module."""
    found = [value for value in vars(coupling).values() if isinstance(value, type) and issubclass(value, BaseModel)]
    return [model for model in found if model.__module__ == coupling.__name__
            and any(coupling.Rule.of(field) is not None for field in model.model_fields.values())]


#: The tools whose numbers are the members of a closed set, each with what its members say of themselves.
NUMBER_SETS = ((FileClass, FILE_METRICS), (Count, COUNT_METRICS))
#: The records each of whose fields is a number.
RECORDS = (Record,)


def declared() -> list[tuple[str, str, Metric]]:
    """Every metric the package declares, by its model or set and its field or member."""
    models = [*coupling_models(), *RECORDS]
    fields = [(model.__name__, name, model.metrics[name]) for model in models for name in model.metrics]
    members = [(numbers.__name__, member.name, held[member]) for numbers, held in NUMBER_SETS for member in held]
    return [*fields, *members]


def test_every_number_of_a_record_declares_its_metric() -> None:
    for record in RECORDS:
        assert set(record.metrics) == set(record.model_fields), record.__name__


def test_every_number_of_the_scorecard_declares_its_metric() -> None:
    for numbers, held in NUMBER_SETS:
        assert set(held) == set(numbers), numbers.__name__


def test_every_number_of_the_coupling_gate_declares_its_metric_and_its_rule_agrees() -> None:
    models = coupling_models()
    assert {"Numbers", "SharedReach", "Crossing", "TableSites", "SetSites", "EnumerationSites",
            "SharedTables"} <= {model.__name__ for model in models}
    for model in models:
        rules = {name: rule for name, field in model.model_fields.items()
                 if (rule := coupling.Rule.of(field)) is not None}
        assert set(model.metrics) == set(rules), model.__name__
        for name, rule in rules.items():
            assert model.metrics[name].better is rule.better, (model.__name__, name)


def test_every_source_is_a_work_the_package_names_once() -> None:
    works = {value for name, value in vars(metrics).items() if name.isupper() and isinstance(value, str)}
    assert NO_SOURCE in works and len(works) > 1
    assert {metric.source for _, _, metric in declared()} <= works


def test_the_judged_numbers_with_no_published_source_are_held_exact() -> None:
    unsourced = {(model, name) for model, name, metric in declared()
                 if metric.better is Better.LOWER and metric.source == NO_SOURCE}
    assert unsourced == UNSOURCED


def test_every_antipattern_is_named_by_one_declared_work() -> None:
    works = {value for name, value in vars(metrics).items() if name.isupper() and isinstance(value, str)}
    assert set(metrics.NAMED_BY) == set(metrics.Antipattern)
    assert set(metrics.NAMED_BY.values()) <= works - {NO_SOURCE}


def test_a_measure_drawn_from_a_work_but_naming_no_antipattern_is_a_decision_held_exact() -> None:
    """A blank antipattern beside a published source is listed by name, so it is a decision someone made."""
    blank = {(model, name) for model, name, metric in declared()
             if metric.antipattern is None and metric.source != NO_SOURCE}
    assert blank == NAMELESS


def test_the_two_counts_of_concept_duplication_are_named_as_their_sources_name_them() -> None:
    copies, same = Record.metrics["tables"], Record.metrics["same"]
    assert (copies.antipattern, copies.source) == (metrics.Antipattern.DUPLICATION, metrics.PRAGMATIC_PROGRAMMER)
    assert (same.antipattern, same.source) == (metrics.Antipattern.DATA_CLUMPS, metrics.REFACTORING)


def test_a_number_never_judged_names_no_antipattern() -> None:
    for model, name, metric in declared():
        if metric.better is Better.NEITHER:
            assert metric.antipattern is None, (model, name)
