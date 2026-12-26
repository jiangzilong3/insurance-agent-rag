"""会话模块的接口层：定义路径、依赖注入与响应模型。"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Response, status, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from .schemas import ChatThreadCreate, ChatThreadResponse, ChatHistoryResponse
from .service import ChatThreadService

# 统一前缀 + 文档分组；prefix 会拼到每个接口路径前面
router = APIRouter(prefix="/api/v1/chat-threads", tags=["会话管理的接口"])


def get_service(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> ChatThreadService:
    """依赖：每个请求一个 session，从 app.state 取共享 Agent，构造对应的 service。"""
    agent = request.app.state.agent
    return ChatThreadService(session, agent)


@router.post("", response_model=ChatThreadResponse)
async def create_chat_thread(
    request: ChatThreadCreate,  # 请求体，由 Pydantic 校验（title 长度、去空格）
    user_id: Annotated[int, Header(alias="x-user-id")],  # 从请求头 x-user-id 取用户身份
    service: ChatThreadService = Depends(get_service),
):
    """创建会话：POST /api/v1/chat-threads。"""
    return await service.add(user_id, request.title)


@router.get("", response_model=list[ChatThreadResponse])
async def list_chat_threads(
    user_id: Annotated[int, Header(alias="x-user-id")],
    service: ChatThreadService = Depends(get_service),
):
    """查询当前用户的会话列表：GET /api/v1/chat-threads。"""
    return await service.list_by_user(user_id)


@router.patch("/{thread_id}", response_model=ChatThreadResponse)
async def rename(
    thread_id: UUID,  # 声明 UUID：非法格式由 FastAPI 直接返回 422，并与 service 的类型对齐
    request: ChatThreadCreate,
    user_id: Annotated[int, Header(alias="x-user-id")],
    service: ChatThreadService = Depends(get_service),
):
    """重命名会话：PATCH /api/v1/chat-threads/{thread_id}。"""
    return await service.rename(thread_id, user_id, request.title)


@router.delete(
    "/{thread_id}",
    status_code=status.HTTP_204_NO_CONTENT,  # 删除成功不返回 body，用 204 表达
)
async def delete_chat_thread(
    thread_id: UUID,  # 声明 UUID，非法格式会被 FastAPI 直接拦下返回 422
    user_id: Annotated[int, Header(alias="x-user-id")],
    service: ChatThreadService = Depends(get_service),
) -> Response:
    """删除指定会话：DELETE /api/v1/chat-threads/{thread_id}。"""
    await service.delete(thread_id, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)




@router.get("/{thread_id}/messages", response_model=ChatHistoryResponse)
async def get_chat_history(
    thread_id: UUID,
    user_id: Annotated[int, Header(alias="x-user-id")],
    service: ChatThreadService = Depends(get_service),
):
    """查询指定会话的历史消息"""

    return await service.get_chat_history(thread_id, user_id)