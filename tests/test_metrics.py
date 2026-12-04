"""What a metric says of itself: all five are declared, none of them empty."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from regression_linter.metrics import NO_SOURCE, Better, Metric

ADVICE = "split the function into named steps"
NOT_A_FIX = "joining lines so the function is shorter"


def test_a_metric_with_no_published_source_says_so() -> None:
    metric = Metric(antipattern=None, source=NO_SOURCE, better=Better.LOWER, advice=ADVICE, not_a_fix=NOT_A_FIX)
    assert metric.source == NO_SOURCE and metric.better is Better.LOWER


@pytest.mark.parametrize("field", ["source", "advice", "not_a_fix"])
def test_no_field_of_a_metric_is_empty(field: str) -> None:
    declared = {"antipattern": None, "source": NO_SOURCE, "better": Better.LOWER, "advice": ADVICE,
                "not_a_fix": NOT_A_FIX}
    with pytest.raises(ValidationError):
        Metric.model_validate({**declared, field: ""})
