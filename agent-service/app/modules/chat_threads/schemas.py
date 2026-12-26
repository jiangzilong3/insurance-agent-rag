"""会话模块的 DTO：请求体与响应体的形状定义。"""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class ChatThreadCreate(BaseModel):
    """创建/重命名会话的请求体。"""

    title: str = Field(default="新会话", min_length=1, max_length=200)  # 长度限制同时约束 DB 与校验

    # 去掉 title 前后空格（mode="before" 表示在类型校验之前执行）
    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        """入参清洗：防止 "   " 这种纯空格标题通过 min_length 校验。"""
        return value.strip()


class ChatThreadResponse(BaseModel):
    """会话响应体：只暴露前端需要的字段。"""

    id: UUID  # 会话 ID（UUID 会序列化成字符串）
    title: str  # 会话标题
    created_at: datetime  # 创建时间
    updated_at: datetime  # 更新时间（列表按它倒序）


from typing import Any, Literal

from pydantic import BaseModel


class ChatMessageResponse(BaseModel):
    """历史消息"""

    role: Literal["user", "assistant"]
    content: str
    # 前端 normalizeHistoryMessages 读取 additional_info（引用来源/推荐产品等），没有则为 None
    additional_info: Any | None = None


class ChatHistoryResponse(BaseModel):
    """会话历史响应"""

    thread_id: UUID
    messages: list[ChatMessageResponse]
    # 前端期望该字段存在（人工确认中断卡片用），暂未实现时返回 None 避免前端拿到 undefined
    interrupt: Any | None = None