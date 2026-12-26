"""数据库基础设施：创建异步引擎、Session 工厂，并提供依赖注入用的 get_session。"""

from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# 1. 数据库连接地址（来自 .env，由 config.py 拼接成 postgresql+asyncpg://...）
if not settings.db or not settings.db.url:
    raise RuntimeError("db.url未配置，初始化数据库失败！")
DATABASE_URL = settings.db.url

# 2. 创建异步数据库引擎（模块级单例，整个进程共用，切勿每个请求新建）
engine: AsyncEngine = create_async_engine(
    DATABASE_URL,
    echo=settings.db.echo,  # 是否打印 SQL 语句
    pool_size=settings.db.pool_size,  # 连接池中长期保留的连接数
    max_overflow=settings.db.max_overflow,  # 连接池满后，允许临时创建的额外连接数
    pool_recycle=settings.db.pool_recycle,  # 连接存活超过该时间后，在下次取出时重新创建
    pool_pre_ping=True,  # 从连接池取出连接时，先 ping 一下检查是否有效（防止使用已断开的连接）
)

# 3. 创建异步 Session 工厂：每次调用生成一个独立的会话（一个请求一个会话）
AsyncSessionFactory = async_sessionmaker(
    bind=engine,
    autoflush=False,  # 执行查询前不自动 flush，避免隐式写库
    expire_on_commit=False,  # commit 后保留 ORM 对象中的属性值，避免返回响应时再触发查询
)


# 4. 获取 Session 的工具：作为 FastAPI 依赖使用（Depends(get_session)）
async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """为每个 FastAPI 请求创建独立的 AsyncSession，请求结束自动关闭。

    说明：这里只负责创建/关闭会话，事务由 service 层用 `async with session.begin()` 控制。
    """
    async with AsyncSessionFactory() as session:
        yield session


# 5. 释放数据库连接池：在应用关闭（lifespan 的 finally）时调用
async def close_database() -> None:
    """关闭数据库引擎并释放连接池中的连接。应在应用关闭时调用。"""
    await engine.dispose()
    logger.info("数据库连接池已关闭~")


# 6. 数据库健康检查：应用启动时调用，不通则让启动直接失败
async def check_database() -> None:
    """执行 SELECT 1 验证数据库可用性。"""
    async with engine.connect() as connection:
        await connection.execute(text("SELECT 1"))
    logger.info("数据库连接池初始化成功~✅️")
