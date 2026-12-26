"""产品模块的数据访问层：只负责拼 SQL，不写业务规则。"""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.product.models import Product


class ProductRepository:
    """产品查询仓库。

    约定：只做“取数据/存数据”，不校验业务、不抛 HTTP 异常，方便被多个 service 复用。
    """

    def __init__(self, session: AsyncSession):
        # 会话由上层（service）传入，保证同一请求内共用一个事务
        self.session = session

    async def find_by_category(
        self,
        category: str | None = None,
    ) -> list[Product]:
        """按分类查询产品列表；category 为空则查全部。

        返回 ORM 对象列表，序列化成 API 响应的工作交给 schemas 完成。
        """
        # 1. 组装查询条件
        # 1.1 默认只查询 active 状态的产品（下架产品不对外展示）
        conditions = [Product.status == "active"]
        # 1.2 如果有 category，则追加分类过滤
        if category:
            conditions.append(Product.category == category)

        # 2. 查询产品列表：scalars 用于取“单个实体列”，避免拿到 Row 元组
        products = await self.session.scalars(
            select(Product)
            .where(*conditions)  # 条件用 * 展开
            .order_by(Product.id.asc())  # 固定排序，保证分页/展示顺序稳定
        )
        return list(products.all())

    async def find_limited_by_category(
        self,
        category: str,
        premium_min: Decimal | None,
        limit: int,
    ) -> list[Product]:
        """按分类查询候选产品，可限制最低保费上限与每类返回数量。

        参数说明：
        - category：险种分类，必填；
        - premium_min：只返回最低保费低于该值的产品，None 表示不限；
        - limit：本分类最多返回条数。
        """
        conditions = [
            Product.status == "active",
            Product.category == category,
        ]
        if premium_min is not None:
            # 最低保费小于传入值；NULL 产品会被过滤掉（NULL < x 结果为 NULL）
            conditions.append(Product.min_premium < premium_min)

        products = await self.session.scalars(
            select(Product)
            .where(*conditions)
            .order_by(
                Product.min_premium.asc().nullslast(),  # 保费由低到高，空值排最后
                Product.id.asc(),  # 同保费按 ID 稳定排序
            )
            .limit(limit)
        )
        return list(products.all())
