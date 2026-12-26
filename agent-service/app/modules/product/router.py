"""产品模块的接口层：只做参数解析、依赖注入与响应声明。"""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from app.modules.product.schemas import ProductResponse
from app.modules.product.service import ProductService

# prefix 统一前缀，tags 决定 /docs 里的分组名
router = APIRouter(prefix="/api/v1/products", tags=["products"])


async def get_product_service(
    session: AsyncSession = Depends(get_session),
) -> ProductService:
    """FastAPI 依赖：每个请求注入一个独立的 session，并据此构造 service。"""
    return ProductService(session)


@router.get("", response_model=list[ProductResponse])
async def list_products(
    category: str | None = None,  # 查询参数 ?category=medical，None 表示不过滤
    service: ProductService = Depends(get_product_service),  # 依赖注入，FastAPI 自动调用
) -> list[ProductResponse]:
    """产品列表接口：GET /api/v1/products?category=xxx。"""
    return await service.list_products(category)


@router.get("/candidates", response_model=list[ProductResponse])
async def list_candidates(
    categories: Annotated[list[str], Query(min_length=1)],  # 必填：至少传一个险种，可传多个
    premium_min: Annotated[Decimal | None, Query(gt=0)] = None,  # 可选：必须大于 0
    limit_per_category: Annotated[int, Query(ge=1, le=10)] = 5,  # 每类最多返回数，限制 1~10
    service: ProductService = Depends(get_product_service),
) -> list[ProductResponse]:
    """候选产品接口：GET /api/v1/products/candidates。

    示例：/api/v1/products/candidates?categories=medical&categories=critical_illness&premium_min=2000&limit_per_category=5
    """
    return await service.list_candidates(
        categories=categories,
        premium_min=premium_min,
        limit_per_category=limit_per_category,
    )
