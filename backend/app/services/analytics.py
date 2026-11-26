from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

MAX_RESULT_ROWS = 100


class AnalysisInputError(ValueError):
    pass


def _column(frame: pd.DataFrame, name: str) -> pd.Series:
    if name not in frame.columns:
        raise AnalysisInputError(f"找不到字段：{name}")
    return frame[name]


def execute_tool(frame: pd.DataFrame, name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "data_profile":
        return {
            "rows": int(len(frame)),
            "columns": int(len(frame.columns)),
            "missing": {str(k): int(v) for k, v in frame.isna().sum().items()},
            "duplicate_rows": int(frame.duplicated().sum()),
            "dtypes": {str(k): str(v) for k, v in frame.dtypes.items()},
        }

    if name == "describe_numeric":
        column_name = str(args.get("column", ""))
        series = pd.to_numeric(_column(frame, column_name), errors="coerce").dropna()
        if series.empty:
            raise AnalysisInputError(f"字段“{column_name}”没有可计算的数值。")
        return {
            "column": column_name,
            "count": int(series.count()),
            "mean": float(series.mean()),
            "median": float(series.median()),
            "min": float(series.min()),
            "max": float(series.max()),
            "std": float(series.std()) if len(series) > 1 else 0.0,
        }

    if name == "group_aggregate":
        group_by = args.get("group_by")
        group_columns = [group_by] if isinstance(group_by, str) else group_by
        value_column = str(args.get("value_column", ""))
        operation = str(args.get("operation", "sum"))
        if not isinstance(group_columns, list) or not group_columns:
            raise AnalysisInputError("group_by 必须是字段名或非空字段名列表。")
        if operation not in {"sum", "mean", "count", "min", "max"}:
            raise AnalysisInputError("仅支持 sum、mean、count、min、max 聚合方式。")
        for column_name in group_columns:
            _column(frame, str(column_name))
        values = _column(frame, value_column)
        if operation != "count":
            values = pd.to_numeric(values, errors="coerce")
        working = frame[list(group_columns)].copy()
        working["__value__"] = values
        grouped = working.groupby(group_columns, dropna=False)["__value__"]
        result = getattr(grouped, operation)().reset_index(name="value")
        result = result.sort_values("value", ascending=False, na_position="last").head(
            MAX_RESULT_ROWS
        )
        return {"rows": _frame_records(result), "truncated": len(result) == MAX_RESULT_ROWS}

    if name == "correlation":
        columns = args.get("columns")
        if not isinstance(columns, list) or len(columns) < 2:
            raise AnalysisInputError("columns 需要至少两个数值字段。")
        values = pd.DataFrame(
            {
                str(column): pd.to_numeric(_column(frame, str(column)), errors="coerce")
                for column in columns
            }
        )
        return {
            "columns": list(values.columns),
            "matrix": values.corr().fillna(0).round(4).to_dict(),
        }

    if name == "filter_rows":
        column_name = str(args.get("column", ""))
        operator = str(args.get("operator", ""))
        value = args.get("value")
        limit = int(args.get("limit", 20))
        if not 1 <= limit <= MAX_RESULT_ROWS:
            raise AnalysisInputError(f"limit 必须在 1 到 {MAX_RESULT_ROWS} 之间。")
        series = _column(frame, column_name)
        if operator in {"gt", "gte", "lt", "lte"}:
            series = pd.to_numeric(series, errors="coerce")
            try:
                value = float(value)
            except (TypeError, ValueError) as exc:
                raise AnalysisInputError("数值筛选的 value 必须是数字。") from exc
            mask = {
                "gt": series > value,
                "gte": series >= value,
                "lt": series < value,
                "lte": series <= value,
            }[operator]
        elif operator == "eq":
            mask = series.astype(str) == str(value)
        elif operator == "contains":
            mask = series.astype(str).str.contains(str(value), case=False, na=False, regex=False)
        else:
            raise AnalysisInputError("operator 仅支持 gt、gte、lt、lte、eq、contains。")
        rows = frame.loc[mask].head(limit)
        return {"rows": _frame_records(rows), "matched": int(mask.sum()), "limit": limit}

    if name == "value_counts":
        column_name = str(args.get("column", ""))
        limit = int(args.get("limit", 20))
        if not 1 <= limit <= MAX_RESULT_ROWS:
            raise AnalysisInputError(f"limit 必须在 1 到 {MAX_RESULT_ROWS} 之间。")
        counts = _column(frame, column_name).value_counts(dropna=False).head(limit)
        return {
            "column": column_name,
            "rows": [
                {"value": _json_scalar(value), "count": int(count)}
                for value, count in counts.items()
            ],
        }

    raise AnalysisInputError(f"不支持的分析工具：{name}")


def _json_scalar(value: Any) -> Any:
    if pd.isna(value):
        return None
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    return value if isinstance(value, (str, int, float, bool)) else str(value)


def _frame_records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    return [
        {str(key): _json_scalar(value) for key, value in row.items()}
        for row in frame.to_dict(orient="records")
    ]
