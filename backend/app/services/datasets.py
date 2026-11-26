from __future__ import annotations

import io
import uuid
from typing import Any

import numpy as np
import pandas as pd

from backend.app.core.config import settings

_DATASETS: dict[str, tuple[str, pd.DataFrame]] = {}
SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls"}


class DatasetNotFoundError(KeyError):
    pass


class DatasetValidationError(ValueError):
    pass


def _read_csv(content: bytes) -> pd.DataFrame:
    errors = []
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return pd.read_csv(io.BytesIO(content), encoding=encoding)
        except UnicodeDecodeError as exc:
            errors.append(exc)
    raise DatasetValidationError("CSV 文件编码无法识别，请使用 UTF-8 编码。") from errors[-1]


def parse_file(filename: str, content: bytes) -> pd.DataFrame:
    suffix = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix not in SUPPORTED_EXTENSIONS:
        raise DatasetValidationError("仅支持 CSV、XLSX、XLS 文件。")
    if not content:
        raise DatasetValidationError("上传文件为空。")
    if len(content) > settings.max_file_bytes:
        raise DatasetValidationError("文件不能超过 20 MB。")

    try:
        if suffix == ".csv":
            frame = _read_csv(content)
        elif suffix == ".xlsx":
            frame = pd.read_excel(io.BytesIO(content), engine="openpyxl")
        else:
            frame = pd.read_excel(io.BytesIO(content), engine="xlrd")
    except DatasetValidationError:
        raise
    except (ValueError, OSError, ImportError, pd.errors.ParserError) as exc:
        raise DatasetValidationError(f"文件读取失败：{str(exc)[:200]}") from exc

    if frame.columns.empty:
        raise DatasetValidationError("文件中没有可用字段。")
    if len(frame.columns) > 500:
        raise DatasetValidationError("字段数不能超过 500 列。")
    return frame


def _json_value(value: Any) -> Any:
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    return [
        {str(column): _json_value(value) for column, value in row.items()}
        for row in frame.to_dict(orient="records")
    ]


def register_dataset(filename: str, frame: pd.DataFrame) -> str:
    dataset_id = str(uuid.uuid4())
    _DATASETS[dataset_id] = (filename, frame)
    return dataset_id


def get_dataset(dataset_id: str) -> tuple[str, pd.DataFrame]:
    try:
        return _DATASETS[dataset_id]
    except KeyError as exc:
        raise DatasetNotFoundError(dataset_id) from exc


def remove_dataset(dataset_id: str) -> None:
    if dataset_id not in _DATASETS:
        raise DatasetNotFoundError(dataset_id)
    del _DATASETS[dataset_id]


def profile(frame: pd.DataFrame) -> dict[str, Any]:
    return {
        "rows": int(len(frame)),
        "columns": int(len(frame.columns)),
        "column_names": [str(column) for column in frame.columns],
        "dtypes": {str(column): str(dtype) for column, dtype in frame.dtypes.items()},
        "missing": {str(column): int(count) for column, count in frame.isna().sum().items()},
        "duplicate_rows": int(frame.duplicated().sum()),
    }


def sample(frame: pd.DataFrame, limit: int) -> dict[str, Any]:
    return {
        "columns": [str(column) for column in frame.columns],
        "rows": _records(frame.head(limit)),
    }


def dataset_names() -> list[str]:
    return [name for name, _ in _DATASETS.values()]
