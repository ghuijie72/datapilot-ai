from __future__ import annotations

import logging
import re
from typing import Any

import pandas as pd
from fastapi import HTTPException

from backend.app.core.config import settings
from backend.app.services.datasets import DatasetValidationError, parse_file

logger = logging.getLogger(__name__)
METRIC_COLUMNS = (
    "first_orders",
    "orders_2_in_7d",
    "orders_3_in_7d",
    "orders_3_in_15d",
)
REQUIRED_COLUMNS = ("date", "country", "channel", *METRIC_COLUMNS)
MONITOR_DF: pd.DataFrame | None = None
MONITOR_FILENAME: str | None = None
MONITOR_SOURCE: dict[str, Any] | None = None


def _normalize(frame: pd.DataFrame) -> pd.DataFrame:
    missing = [column for column in REQUIRED_COLUMNS if column not in frame.columns]
    if missing:
        raise DatasetValidationError("缺少必需字段：" + "、".join(missing))

    result = frame.loc[:, REQUIRED_COLUMNS].copy()
    result["date"] = pd.to_datetime(result["date"], errors="coerce").dt.normalize()
    if result["date"].isna().any():
        raise DatasetValidationError("date 字段包含无效日期，请使用 YYYY-MM-DD 格式。")
    for column in METRIC_COLUMNS:
        result[column] = pd.to_numeric(result[column], errors="coerce")
        if (
            result[column].isna().any()
            or (result[column] < 0).any()
            or (result[column] % 1 != 0).any()
        ):
            raise DatasetValidationError(f"{column} 字段必须是非负整数。")
        result[column] = result[column].astype("int64")
    for column in ("country", "channel"):
        result[column] = result[column].astype("string").str.strip()
        if result[column].isna().any() or result[column].eq("").any():
            raise DatasetValidationError(f"{column} 字段不能有空值。")
    return result


def load_upload(filename: str, content: bytes) -> pd.DataFrame:
    return _normalize(parse_file(filename, content))


def metrics(frame: pd.DataFrame) -> dict[str, Any]:
    totals = {column: int(frame[column].sum()) for column in METRIC_COLUMNS}
    first_orders = totals["first_orders"]
    return {
        **totals,
        "rate_2_in_7d": totals["orders_2_in_7d"] / first_orders * 100 if first_orders else None,
        "rate_3_in_7d": totals["orders_3_in_7d"] / first_orders * 100 if first_orders else None,
        "rate_3_in_15d": totals["orders_3_in_15d"] / first_orders * 100 if first_orders else None,
    }


def group_metrics(frame: pd.DataFrame, columns: list[str]) -> list[dict[str, Any]]:
    if frame.empty:
        return []
    grouped = (
        frame.groupby(columns, dropna=False, sort=True)[list(METRIC_COLUMNS)].sum().reset_index()
    )
    output = []
    for row in grouped.to_dict(orient="records"):
        entry = {
            name: value.isoformat() if isinstance(value, pd.Timestamp) else str(value)
            for name, value in row.items()
            if name not in METRIC_COLUMNS
        }
        entry.update(metrics(pd.DataFrame([row])))
        output.append(entry)
    return output


def set_source(frame: pd.DataFrame, filename: str, source: dict[str, Any]) -> None:
    global MONITOR_DF, MONITOR_FILENAME, MONITOR_SOURCE
    MONITOR_DF = frame
    MONITOR_FILENAME = filename
    MONITOR_SOURCE = source


def upload_metadata(frame: pd.DataFrame) -> dict[str, Any]:
    return {
        "filename": MONITOR_FILENAME,
        "source": MONITOR_SOURCE,
        "rows": int(len(frame)),
        "date_min": frame["date"].min().strftime("%Y-%m-%d"),
        "date_max": frame["date"].max().strftime("%Y-%m-%d"),
        "countries": sorted(frame["country"].unique().tolist()),
        "channels": sorted(frame["channel"].unique().tolist()),
        "metrics": list(METRIC_COLUMNS),
    }


def source_status() -> dict[str, Any]:
    return {
        "database_configured": bool(settings.monitor_database_url and settings.monitor_sql_query),
        "active_source": MONITOR_SOURCE,
    }


def connect_sql() -> pd.DataFrame:
    if not settings.monitor_database_url or not settings.monitor_sql_query:
        raise HTTPException(
            400,
            "尚未配置数据集连接。请在项目根目录 .env 中设置 "
            "MONITOR_DATABASE_URL 和 MONITOR_SQL_QUERY。",
        )
    query = settings.monitor_sql_query.strip()
    normalized = re.sub(r"^\s*(?:--[^\n]*\n|/\*.*?\*/\s*)*", "", query, flags=re.DOTALL).lower()
    if not (normalized.startswith("select") or normalized.startswith("with")) or ";" in query:
        raise HTTPException(400, "仅允许配置单条 SELECT 或 WITH 查询，且不允许语句分隔符。")
    if re.search(
        r"\b(insert|update|delete|merge|alter|drop|create|replace|truncate|grant|revoke|call|execute)\b",
        normalized,
    ):
        raise HTTPException(400, "数据集查询中检测到非只读 SQL 操作。")
    try:
        from sqlalchemy import create_engine, text

        engine = create_engine(settings.monitor_database_url, pool_pre_ping=True)
        try:
            with engine.connect() as connection:
                raw = pd.read_sql_query(text(query), connection)
        finally:
            engine.dispose()
        return _normalize(raw)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Configured monitor data source connection failed")
        raise HTTPException(502, "数据集连接或查询失败，请检查服务端日志和只读连接配置。") from exc


def filtered_result(
    date_start: str | None,
    date_end: str | None,
    country: str,
    channel: str,
) -> dict[str, Any]:
    if MONITOR_DF is None:
        raise HTTPException(404, "尚未加载区域复购数据。请上传 CSV/Excel，或连接已配置的数据集。")
    frame = MONITOR_DF
    minimum = frame["date"].min().normalize()
    maximum = frame["date"].max().normalize()
    try:
        start = pd.Timestamp(date_start).normalize() if date_start else minimum
        end = pd.Timestamp(date_end).normalize() if date_end else maximum
    except (TypeError, ValueError) as exc:
        raise HTTPException(400, "日期格式错误，请使用 YYYY-MM-DD。") from exc
    if pd.isna(start) or pd.isna(end):
        raise HTTPException(400, "日期格式错误，请使用 YYYY-MM-DD。")
    if start > end:
        raise HTTPException(400, "开始日期不能晚于结束日期。")
    selected = frame[(frame["date"] >= start) & (frame["date"] <= end)]
    if country and country != "ALL":
        selected = selected[selected["country"] == country]
    if channel and channel != "ALL":
        selected = selected[selected["channel"] == channel]
    daily = []
    for date, part in selected.groupby("date", sort=True):
        daily.append({"date": date.strftime("%Y-%m-%d"), **metrics(part)})
    return {
        "filename": MONITOR_FILENAME,
        "source": MONITOR_SOURCE,
        "date_min": minimum.strftime("%Y-%m-%d"),
        "date_max": maximum.strftime("%Y-%m-%d"),
        "filters": {
            "date_start": start.strftime("%Y-%m-%d"),
            "date_end": end.strftime("%Y-%m-%d"),
            "country": country or "ALL",
            "channel": channel or "ALL",
        },
        "totals": metrics(selected),
        "by_country": group_metrics(selected, ["country"]),
        "by_channel": group_metrics(selected, ["channel"]),
        "by_country_channel": group_metrics(selected, ["country", "channel"]),
        "daily": daily,
        "row_count": int(len(selected)),
    }
