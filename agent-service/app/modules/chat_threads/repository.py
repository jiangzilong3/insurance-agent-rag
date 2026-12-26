"""会话模块的数据访问层：只负责数据库读写。"""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import ChatThread


class ChatThreadRepository:
    """会话仓库：增、删、查（列表 / 单个）。"""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def add(self, chat_thread: ChatThread) -> None:
        """把对象登记到会话中（此时还没发 SQL）。

        说明：session.add() 是同步方法、无返回值，这里不需要 async；
        真正的 INSERT 发生在 flush/commit（由 service 的事务控制）。
        """
        self.session.add(chat_thread)

    async def delete(self, chat_thread: ChatThread) -> None:
        """标记删除会话（DELETE 语句在事务 flush/commit 时真正执行）。

        说明：session.delete 是同步方法，这里不强依赖返回值；
        service 层开启事务后调用，由事务统一提交/回滚。
        """
        await self.session.delete(chat_thread)

    async def list_by_user(self, user_id: int) -> list[ChatThread]:
        """查询某个用户的全部会话，最近更新的排在最前。"""
        result = await self.session.scalars(
            select(ChatThread)
            .where(ChatThread.user_id == user_id)
            .order_by(
                ChatThread.updated_at.desc(),  # 主排序：最近更新优先
                ChatThread.created_at.desc(),  # 次排序：同一时间戳时按创建时间兜底
            )
        )
        return list(result.all())

    async def find_owned(
        self,
        thread_id: UUID,
        user_id: int,
    ) -> ChatThread | None:
        """查询“属于该用户”的会话，查不到返回 None。

        把 user_id 一起拼进条件，越权访问在 SQL 层就变成“查不到”，
        比查出来再判断更安全（也避免泄露记录是否存在）。
        """
        return await self.session.scalar(
            select(ChatThread).where(
                ChatThread.id == thread_id,
                ChatThread.user_id == user_id,
            )
        )
