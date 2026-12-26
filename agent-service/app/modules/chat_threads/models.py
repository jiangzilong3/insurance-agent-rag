"""会话模块的 ORM 模型：映射数据库表 chat_threads。"""

from uuid import UUID, uuid4

from sqlalchemy import BigInteger, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class ChatThread(Base, CreateAtMixin, UpdateAtMixin):
    """客服会话（一个会话 = 一段与 AI 的对话）。

    继承 Base 获得映射能力，继承 Mixin 获得 created_at / updated_at。
    """

    __tablename__ = "chat_threads"

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),  # PostgreSQL 原生 uuid 类型，取出时直接是 UUID 对象
        primary_key=True,
        default=uuid4,  # 应用侧生成 UUID，插入前就能拿到 ID（无需读回数据库）
    )
    user_id: Mapped[int] = mapped_column(BigInteger)  # 所属用户 ID，用于隔离数据
    title: Mapped[str] = mapped_column(
        String(200),
        default="新会话",  # ORM 层默认值
        server_default="新会话",  # 数据库层默认值
    )
