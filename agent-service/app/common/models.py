"""所有 ORM 模型的公共基础：声明式基类 + 通用时间戳混入类。"""

from datetime import datetime

from sqlalchemy import DateTime, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


# SQLAlchemy 的声明式基类，所有数据库表模型都必须继承它
class Base(DeclarativeBase):
    """声明式基类：统一 __repr__，方便日志里直接打印模型对象。"""

    def __repr__(self) -> str:
        """通用 repr：输出形如 Product({'id': 1, 'name': '百万医疗'})，时间字段格式化。"""
        cls_name = self.__class__.__name__
        attrs = {}
        # vars(self) 取实例属性；带下划线的内部属性（如 _sa_instance_state）跳过
        for key, val in vars(self).items():
            if key.startswith("_"):
                continue
            # datetime 直接打印格式难看，统一转成 "年-月-日 时:分:秒"
            if isinstance(val, datetime):
                attrs[key] = val.strftime("%Y-%m-%d %H:%M:%S")
            else:
                attrs[key] = val
        return f"{cls_name}({attrs})"


# 通用的创建时间【混入类】：其它模型继承后自动拥有 created_at 字段，无需重复定义
class CreateAtMixin:
    """混入类：提供创建时间字段。"""

    # func.now() 由数据库在插入时生成服务器时间（PostgreSQL 的 NOW()），与机器本地时间无关
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),  # 带时区的时间戳，避免跨时区展示错乱
        server_default=func.now(),  # INSERT 时若未赋值，数据库自动填当前时间
    )


# 通用的更新时间【混入类】
class UpdateAtMixin:
    """混入类：提供更新时间字段。"""

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),  # 首次插入时填当前时间
        onupdate=func.now(),  # 每次 UPDATE 时由 SQLAlchemy 自动刷新
    )
