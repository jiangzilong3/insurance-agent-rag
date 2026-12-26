"""所有 Pydantic 模型的公共基类：统一配置 + 通用分页结构。"""

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

# 泛型参数 T：使用时由具体类型代入，如 PageResult[ProductResponse]
T = TypeVar("T")


# 数据校验的基类：业务 schema 统一继承它，保证行为一致
class BaseSchema(BaseModel):
    """Pydantic 基类：开启属性读取模式。"""

    # from_attributes=True 允许从对象属性（而非 dict）读取数据，
    # 因此可以直接 model_validate(ORM 对象)，只要字段名对得上即可，省去手动转换
    model_config = ConfigDict(from_attributes=True)


class PageResult(BaseModel, Generic[T]):
    """通用分页结果：items 的元素类型由泛型参数决定。

    用法：PageResult[ProductResponse] 表示“一页产品”。
    """

    items: list[T]  # 当前页数据（注意：写 list[T] 即可，无需从 typing 导入 List）
    page: int  # 当前页码，从 1 开始
    page_size: int  # 每页条数
    total: int  # 满足条件的总记录数，前端据此计算总页数
