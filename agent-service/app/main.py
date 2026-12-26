"""应用入口：创建 FastAPI 实例、注册路由与全局异常处理器、定义应用生命周期。"""
import sys
from contextlib import asynccontextmanager
from urllib.request import Request  # 注意：这里误导入了 urllib 的 Request，后面会被 fastapi.Request 覆盖

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.modules.chat_threads.exceptions import ChatThreadNotFoundError
from app.modules.product.router import router as product_router
from fastapi import FastAPI, Request  # 注意：FastAPI/Request 与上面重复导入，可合并成一行
from fastapi.responses import JSONResponse  # 注意：与 starlette 的 JSONResponse 是同一个类，重复了

from app.core.exceptions import ApplicationError
from app.agents.insurance_advisor import init_insurance_agent
from app.modules.chat.router import router as chat_router

from app.agents.orchestrator import init_insurance_orchestrator

# 初始化日志系统（要在任何业务代码之前执行，保证后续日志格式统一）
configure_logging(settings.logging.level)
# 当前模块的日志器，__name__ 即 "app.main"；日志名字段会显示为 app.main
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时检查数据库连通性，关闭时释放连接池。

    - yield 之前：启动阶段（startup）
    - yield 之后：关闭阶段（shutdown），放在 finally 里保证异常时也能执行清理
    """
    logger.info(f"【{settings.app.name}】应用启动中...")
    # 延迟导入：避免模块被导入时就创建数据库引擎（import 阶段不产生副作用）
    from app.infra.database import check_database, close_database
    from app.infra.checkpointor import init_checkpointer, close_checkpointer
    from app.rag import close_rag  # 导入模块就会初始化

    try:
        # 启动前先探活，数据库不通则直接启动失败，避免带病运行
        await check_database()
        # 接住返回的 AsyncPostgresSaver 实例（之前丢弃了返回值，误把模块对象传进去）
        checkpointer = await init_checkpointer()
        # 3.初始化保险顾问Agent
        app.state.agent = init_insurance_orchestrator(checkpointer)
        yield
    finally:
        logger.info("应用关闭中...")
        # 4.关闭RAG资源
        close_rag()
        await close_database()
        await close_checkpointer()


# 创建应用实例：title 显示在 /docs 顶部，lifespan 挂载生命周期回调
app = FastAPI(
    title=settings.app.name,
    debug=settings.app.debug,
    lifespan=lifespan,
)


@app.exception_handler(ApplicationError)
async def handle_application_error(
    request: Request,
    exc: ApplicationError,  # 捕获到的异常（用自定义基类注册，所有业务子类异常都会匹配到）
) -> JSONResponse:
    """业务异常统一出口：把异常自带的状态码/错误码/提示转成 JSON 响应。

    各业务异常（如 ChatThreadNotFoundError）只需定义 status_code、code、message，
    无需在路由里写 try/except。
    """
    return JSONResponse(
        status_code=exc.status_code,  # 异常中自带 status
        content={
            "code": exc.code,  # 异常中自带 code
            "message": exc.message,  # 异常中自带 message
        },
    )


# 注册业务路由（产品模块）
app.include_router(product_router)

# 注册路由（会话模块）：放在这里导入，是为了避免应用创建之前就引入依赖
from app.modules.chat_threads.router import router as chat_thread_router
from app.modules.chat.router import router as chat_router

app.include_router(chat_thread_router)

app.include_router(chat_router)

@app.get("/health", summary="健康检测接口")
async def health_check() -> dict[str, str]:
    """存活探针：只证明进程活着，不检查数据库（数据库状态由 lifespan 负责）。"""
    logger.info("执行健康检查")
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.app.host,
        port=settings.app.port,
        reload=False,
        loop= "asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto",
    )


# 统一处理异常信息：捕获 ChatThreadNotFoundError，返回对应的状态码和错误信息
# 说明：Starlette 按异常的 MRO 逐级查找处理器，所以「精确类型」优先于「基类 ApplicationError」的处理器
@app.exception_handler(ChatThreadNotFoundError)
def handle_exception(request: Request, exc: Exception):
    """会话不存在专用处理器：额外打印请求路径便于排查。

    注意：业务上更推荐返回 404（400 会让人误以为是参数格式错误）。
    """
    logger.error(f"处理异常, 请求路径: {request.url}, 异常信息: {exc}")
    return JSONResponse(
        status_code=400,
        content={
            "code": "CHAT_THREAD_NOT_FOUND",
            "message": "会话不存在或者不属于当前用户",
        },
    )
