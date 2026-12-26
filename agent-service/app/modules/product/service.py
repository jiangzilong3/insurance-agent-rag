"""产品模块的业务层：组合仓储、承载业务规则。"""

from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.product.models import Product
from app.modules.product.repository import ProductRepository


class ProductService:
    """产品业务服务。

    分层约定：router → service → repository；service 持有 session 和 repository，
    router 只调用 service，不直接碰数据库。
    """

    def __init__(self, session: AsyncSession):
        self.session = session
        # 仓储复用同一个 session，保证事务一致
        self.repository = ProductRepository(session)

    async def list_products(
        self,
        category: str | None = None,
    ) -> list[Product]:
        """查询产品列表。

        这里返回的是 ORM 对象，由 router 的 response_model=list[ProductResponse]
        自动完成 schema 序列化（ProductResponse 继承 BaseSchema 时可直接读属性）。
        """
        return await self.repository.find_by_category(category)

    async def list_candidates(
        self,
        categories: list[str],
        premium_min: Decimal | None,
        limit_per_category: int,
    ) -> list[Product]:
        """按险种 + 保费条件筛选候选保险产品。

        业务流程：对传入的险种去重（dict.fromkeys 保序）后，逐类调用仓储查询，
        每类最多 limit_per_category 条，最后汇总到同一个列表返回。
        """
        candidate_products: list[Product] = []

        for category in dict.fromkeys(categories):
            products = await self.repository.find_limited_by_category(
                category=category,
                premium_min=premium_min,
                limit=limit_per_category,
            )
            candidate_products.extend(products)

        return candidate_products
