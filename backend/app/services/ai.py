from __future__ import annotations

import json
from typing import Any

import pandas as pd
from openai import OpenAI, OpenAIError

from backend.app.core.config import settings
from backend.app.services.analytics import AnalysisInputError, execute_tool
from backend.app.services.datasets import profile, sample

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "data_profile",
            "description": "检查数据行列数、缺失值、重复行和字段类型。",
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "describe_numeric",
            "description": "计算一个数值字段的描述统计。",
            "parameters": {
                "type": "object",
                "properties": {"column": {"type": "string"}},
                "required": ["column"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "group_aggregate",
            "description": "按一个或多个类别字段对数值字段进行聚合。",
            "parameters": {
                "type": "object",
                "properties": {
                    "group_by": {
                        "oneOf": [
                            {"type": "string"},
                            {"type": "array", "items": {"type": "string"}},
                        ]
                    },
                    "value_column": {"type": "string"},
                    "operation": {"type": "string", "enum": ["sum", "mean", "count", "min", "max"]},
                },
                "required": ["group_by", "value_column", "operation"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "correlation",
            "description": "计算多个数值字段之间的相关系数矩阵。",
            "parameters": {
                "type": "object",
                "properties": {"columns": {"type": "array", "items": {"type": "string"}}},
                "required": ["columns"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "filter_rows",
            "description": "按指定字段筛选记录并返回有限数量的结果。",
            "parameters": {
                "type": "object",
                "properties": {
                    "column": {"type": "string"},
                    "operator": {
                        "type": "string",
                        "enum": ["gt", "gte", "lt", "lte", "eq", "contains"],
                    },
                    "value": {},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                },
                "required": ["column", "operator", "value"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "value_counts",
            "description": "统计类别字段中各个值的频次。",
            "parameters": {
                "type": "object",
                "properties": {
                    "column": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                },
                "required": ["column"],
                "additionalProperties": False,
            },
        },
    },
]


class AIConfigurationError(RuntimeError):
    pass


class AIAnalysisError(RuntimeError):
    pass


def analyze(frame: pd.DataFrame, question: str) -> dict[str, Any]:
    if not settings.openai_api_key:
        raise AIConfigurationError(
            "尚未配置 OPENAI_API_KEY。请在项目根目录 .env 中设置后重启服务。"
        )
    if not question.strip():
        raise AIAnalysisError("问题内容不能为空。")

    client_options: dict[str, Any] = {"api_key": settings.openai_api_key}
    if settings.openai_base_url:
        client_options["base_url"] = settings.openai_base_url
    client = OpenAI(**client_options)
    columns = [str(column) for column in frame.columns[:50]]
    context = {
        "profile": profile(frame),
        "sample": sample(frame[columns], 8)["rows"],
        "columns_truncated": len(frame.columns) > 50,
    }
    messages = [
        {
            "role": "system",
            "content": (
                "你是数据分析助手。先使用受控工具计算，再用中文解释结果。"
                "只能依据工具输出和用户提供的数据，不得臆造数值；字段名需与数据一致。"
                "不得要求或执行任意 Python、SQL 或 shell 代码。"
            ),
        },
        {
            "role": "user",
            "content": (
                f"数据上下文：{json.dumps(context, ensure_ascii=False, default=str)}"
                f"\n\n问题：{question}"
            ),
        },
    ]
    tool_results: list[dict[str, Any]] = []
    chart = None
    wants_chart = any(word in question.lower() for word in ("图", "chart", "可视化"))
    try:
        for _ in range(6):
            completion = client.chat.completions.create(
                model=settings.openai_model,
                messages=messages,
                tools=TOOLS,
                tool_choice="auto",
                temperature=0.2,
            )
            message = completion.choices[0].message
            if not message.tool_calls:
                answer = (message.content or "").strip()
                if not answer:
                    raise AIAnalysisError("模型未返回分析内容，请重试。")
                return {
                    "answer": answer,
                    "mode": "llm_tool_calling",
                    "tool_results": tool_results,
                    "chart": chart,
                }

            messages.append(message)
            for tool_call in message.tool_calls:
                name = tool_call.function.name
                try:
                    arguments = json.loads(tool_call.function.arguments or "{}")
                except json.JSONDecodeError as exc:
                    raise AIAnalysisError("模型返回了无效的工具参数，请重试。") from exc
                if not isinstance(arguments, dict):
                    raise AIAnalysisError("模型返回了无效的工具参数，请重试。")
                try:
                    result = execute_tool(frame, name, arguments)
                except AnalysisInputError as exc:
                    result = {"error": str(exc)}
                if (
                    wants_chart
                    and name == "group_aggregate"
                    and isinstance(arguments.get("group_by"), str)
                    and isinstance(result.get("rows"), list)
                ):
                    chart_rows = result["rows"]
                    if chart_rows and all(
                        isinstance(row.get("value"), (int, float)) for row in chart_rows
                    ):
                        chart = {
                            "type": "bar",
                            "title": f"{arguments['value_column']} 按 {arguments['group_by']} 汇总",
                            "y": arguments["value_column"],
                            "data": [
                                {"x": str(row[arguments["group_by"]]), "y": row["value"]}
                                for row in chart_rows
                            ],
                        }
                tool_results.append({"tool": name, "arguments": arguments, "result": result})
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(result, ensure_ascii=False, default=str),
                    }
                )
    except OpenAIError as exc:
        raise AIAnalysisError(f"模型 API 请求失败：{exc.__class__.__name__}") from exc
    raise AIAnalysisError("模型调用分析工具次数超过限制，请缩小问题范围后重试。")
