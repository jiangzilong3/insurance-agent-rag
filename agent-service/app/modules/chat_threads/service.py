"""会话模块的业务层：事务边界、归属校验都在这里完成。"""

from uuid import UUID

from langchain_core.messages import AIMessage, HumanMessage
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.modules.chat_threads.exceptions import ChatThreadNotFoundError
from app.modules.chat_threads.models import ChatThread
from app.modules.chat_threads.repository import ChatThreadRepository
from .schemas import ChatHistoryResponse, ChatMessageResponse

logger = get_logger(__name__)


class ChatThreadService:
    """会话业务服务。"""

    def __init__(self,
                 session: AsyncSession,
                 agent: CompiledStateGraph):
        self.session = session
        self.repository = ChatThreadRepository(session)
        self.agent = agent

    async def add(self, user_id: int, title: str) -> ChatThread:
        """创建会话。"""
        # 开启事务：代码块正常结束自动 commit，抛异常自动 rollback
        async with self.session.begin():
            # 创建 ORM 对象（id 由 default=uuid4 在 flush 时生成），再由 repository 登记
            chat_thread = ChatThread(user_id=user_id, title=title)
            await self.repository.add(chat_thread)
            return chat_thread

    async def list_by_user(self, user_id: int) -> list[ChatThread]:
        """查询当前用户的会话列表（纯读操作，无需显式事务）。"""
        return await self.repository.list_by_user(user_id)

    async def rename(
        self,
        thread_id: UUID,
        user_id: int,
        title: str,
    ) -> ChatThread:
        """重命名会话；会话不存在或不属于当前用户时抛业务异常。"""
        async with self.session.begin():
            # 1. 按 thread_id + user_id 查询，同时完成“存在性”和“归属”校验
            thread = await self.repository.find_owned(thread_id, user_id)
            if thread is None:
                # 查不到 = 不存在或不属于当前用户，抛异常交给全局处理器转成 JSON
                raise ChatThreadNotFoundError

            # 2. 直接改字段：ORM 会把它标记为 dirty，commit 时生成 UPDATE
            thread.title = title

            # 3. flush 立即执行 UPDATE，再 refresh 从数据库读回最新值（拿到新的 updated_at）
            await self.session.flush()
            await self.session.refresh(thread)

        return thread

    async def get_chat_history(self, thread_id: UUID, user_id: int):
        chat_thread = await self.repository.find_owned(thread_id, user_id)
        if chat_thread is None:
            raise ChatThreadNotFoundError
        # thread_id 统一转 str，和写入端（chat service 里 str(request.thread_id)）的键保持一致
        config = {"configurable": {"thread_id": str(thread_id)}}
        # 从 LangGraph checkpointer 读取该会话的状态快照（agent 是 CompiledStateGraph）
        state_snapshot = await self.agent.aget_state(config)
        additional_infos = state_snapshot.values.get("additional_info", {})

        # 3.封装历史消息
        messages = []
        # 4. 遍历messages, 判断类型,决定role
        for message in state_snapshot.values.get("messages",[]):
            # 判断类型,决定role
            if isinstance(message, HumanMessage):
                role = "user"
            elif isinstance(message, AIMessage):
                role = "assistant"
            else:
                continue
            if message.text:
                messages.append(
                    ChatMessageResponse(
                        role=role,
                        content=message.text,
                        additional_info=additional_infos.get(message.id),
                    )
                )

        return ChatHistoryResponse(thread_id=thread_id,messages=messages)

    async def delete(
        self,
        thread_id: UUID,
        user_id: int,
    ) -> None:
        """删除会话：清理业务元数据 + LangGraph checkpointer 里的对话存档。

        顺序说明：先在一个 SQLAlchemy 事务里删除业务表记录（可回滚），提交成功后再清理
        checkpointer（它在另一套 psycopg 连接、不参与该事务）；这样元数据删除失败时不会
        先把历史状态删掉，两边不一致的风险只落在“checkpointer 清理失败”这一侧，记日志即可。
        """
        async with self.session.begin():
            # 1. 校验会话归属（同时完成存在性校验，越权/不存在统一抛业务异常）
            thread = await self.repository.find_owned(thread_id, user_id)
            if thread is None:
                raise ChatThreadNotFoundError

            # 2. 删除会话元数据（DELETE 在事务提交时执行）
            await self.repository.delete(thread)

        # 3. 删除 checkpointer 中该 thread_id 的全部存档（checkpoints/blobs/writes）
        try:
            await self.agent.checkpointer.adelete_thread(str(thread_id))
        except Exception as exc:  # 清理失败不应让已经成功的删除请求变成 500
            logger.warning("清理 checkpointer 会话状态失败 thread_id=%s: %s", thread_id, exc)