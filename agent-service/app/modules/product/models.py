"""产品模块的 ORM 模型：映射数据库表 products。"""

from decimal import Decimal

from sqlalchemy import ARRAY, BigInteger, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin


class Product(Base, CreateAtMixin, UpdateAtMixin):
    """保险产品。

    继承 Base 获得声明式映射能力，继承两个 Mixin 获得 created_at / updated_at 字段。
    注意：Mapped[xxx] 的类型标注既是 IDE 提示，也是 SQLAlchemy 推导列类型的依据。
    """

    __tablename__ = "products"  # 实际表名

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)  # 主键，大整数
    name: Mapped[str] = mapped_column(String(200))  # 产品名称
    clause_name: Mapped[str] = mapped_column(String(300))  # 条款名称
    category: Mapped[str] = mapped_column(String(50))  # 险种分类，如 medical / accident
    insurer: Mapped[str] = mapped_column(String(120))  # 承保公司
    image_url: Mapped[str | None] = mapped_column(Text)  # 图片地址，可空
    description: Mapped[str | None] = mapped_column(Text)  # 产品描述，可空（长文本）
    min_premium: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))  # 最低保费，金额必须用 Numeric
    max_premium: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))  # 最高保费
    target_group: Mapped[str | None] = mapped_column(String(300))  # 适合人群
    highlights: Mapped[list[str] | None] = mapped_column(ARRAY(Text))  # 产品亮点，PostgreSQL 数组类型
    status: Mapped[str] = mapped_column(
        String(30),
        default="active",  # ORM 层插入时的默认值
        server_default="active",  # 数据库层默认值（直接写 SQL 插入时也生效）
    )
