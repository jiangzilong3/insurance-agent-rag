"""产品模块的 DTO：约束接口的输入输出形状，与 ORM 模型解耦。"""

from decimal import Decimal

from app.common.schemas import BaseSchema


class ProductResponse(BaseSchema):
    """保险产品响应结果。

    只声明需要对外暴露的字段（避免泄露内部字段）；字段名与 ORM 一致时，
    可直接由 response_model 从 ORM 对象序列化。金额统一用 Decimal，避免浮点误差。
    """

    id: int  # 产品 ID
    name: str  # 产品名称
    clause_name: str  # 条款名称
    category: str  # 险种分类
    insurer: str  # 承保公司
    image_url: str  # 图片地址
    description: str  # 产品描述
    min_premium: Decimal | None  # 最低保费，可空
    max_premium: Decimal | None  # 最高保费，可空
    target_group: str | None  # 适合人群，可空
    highlights: list[str]  # 产品亮点
    status: str  # 上下架状态
