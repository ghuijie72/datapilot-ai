import pandas as pd
import pytest

from backend.app.services.analytics import AnalysisInputError, execute_tool


@pytest.fixture
def frame():
    return pd.DataFrame(
        {
            "channel": ["web", "app", "web"],
            "sales": [100, 250, 50],
        }
    )


def test_group_aggregate_sums_values_by_category(frame):
    result = execute_tool(
        frame,
        "group_aggregate",
        {"group_by": "channel", "value_column": "sales", "operation": "sum"},
    )

    assert result["rows"] == [
        {"channel": "app", "value": 250},
        {"channel": "web", "value": 150},
    ]


def test_filter_rows_rejects_unknown_column(frame):
    with pytest.raises(AnalysisInputError, match="找不到字段"):
        execute_tool(
            frame,
            "filter_rows",
            {"column": "unknown", "operator": "eq", "value": "x"},
        )
