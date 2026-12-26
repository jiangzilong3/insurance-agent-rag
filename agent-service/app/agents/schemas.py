"""Agent 运行时上下文等 Schema 定义。"""

from dataclasses import dataclass


@dataclass
class InsuranceAgentContext:
    """保险顾问 Agent 的运行时上下文。

    在 create_agent(..., context_schema=InsuranceAgentContext) 注册，
    调用 Agent 时通过 context={"user_id": ...} 传入，工具函数里用
    Runtime[InsuranceAgentContext] 注入后读取 runtime.context.user_id。
    """

    user_id: int

from dataclasses import dataclass
from typing import Literal

from langgraph.graph import MessagesState
from pydantic import BaseModel, Field

# 路由意图常量
Intent = Literal[
    "chitchat",
    "recommendation_plan",
    "claim",
    "human_handoff",
    "fallback",
]


class RouteResult(BaseModel):
    """意图识别结果"""

    intent: Intent = Field(description="本轮消息应该进入的工作流")
    reason: str = Field(description="判断该意图的理由")


class InsuranceAgentState(MessagesState):
    """保险顾问主Graph状态"""

    previous_workflow: Intent
    active_workflow: Intent


from typing import Annotated, Any


AdditionalInfo = dict[str, Any]


def merge_additional_info(
    left: dict[str, AdditionalInfo],
    right: dict[str, AdditionalInfo],
) -> dict[str, AdditionalInfo]:
    """按照AI消息id合并引用信息"""
    if not left:
        return right
    return left.update(right)

class InsuranceAgentState(MessagesState):
    """保险顾问主Graph状态"""

    active_workflow: Intent     # 本轮对话激活的工作流
    previous_workflow: Intent   # 上一轮对话激活的工作流
    additional_info: Annotated[ # 记录AI回答中的引用来源信息
        dict[str, AdditionalInfo],
        merge_additional_info
    ]