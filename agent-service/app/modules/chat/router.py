"""对话模块的接口层：把用户消息转发给保险顾问 Agent，并返回 AI 回复。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request
from fastapi.sse import EventSourceResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from .schemas import ChatRequest
from .service import ChatService

# 统一前缀 + /docs 分组；POST /api/v1/chat 即完整路径
router = APIRouter(prefix="/api/v1/chat", tags=["与AI对话接口"])


def get_chat_service(
    request: Request,  # 用 Request 拿 app.state（lifespan 里初始化好的 agent）
    session: AsyncSession = Depends(get_session),  # 每个请求独立的数据库会话
) -> ChatService:
    """依赖：构造 ChatService，并把应用级的 Agent 实例注入进去。

    Agent 在 lifespan 启动阶段创建（app.state.agent），这里只取用不重建，
    因为 create_agent + checkpointer 的初始化成本高，不能每个请求来一遍。
    """
    # 1. 从应用状态取已初始化的 Agent（含 Postgres checkpointer）
    agent = request.app.state.agent
    return ChatService(session, agent)


@router.post("", response_class=EventSourceResponse)
async def chat(
    request: ChatRequest,  # 请求体：thread_id（UUID）+ message（非空字符串）
    user_id: Annotated[int, Header(alias="x-user-id")],  # 从请求头 x-user-id 取当前用户
    service: ChatService = Depends(get_chat_service),
):
    #Generator 不断生成内容，形成动态列表
    async for sse in service.chat_stream(user_id, request):
        yield sse
