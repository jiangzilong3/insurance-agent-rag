"""日志模块：把标准库 logging 与 structlog 组合，输出便于阅读的彩色控制台日志。

注意：本文件名不能叫 logging.py，否则会遮蔽标准库 logging，导致 import logging 拿到自己。
"""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog


def configure_logging(level: str = "INFO") -> None:
    """配置彩色控制台日志（进程内只需调用一次，通常在应用入口处）。"""

    log_level = _log_level(level)

    # ---------- 1. 先配置 Python 标准 logging ----------
    root_logger = logging.getLogger()  # 根 logger，第三方库的日志最终都会冒泡到这里
    root_logger.setLevel(log_level)
    root_logger.handlers.clear()  # 清掉默认 handler，避免日志重复输出

    console_handler = logging.StreamHandler(sys.stdout)  # 输出到标准输出，容器日志更易采集
    console_handler.setLevel(log_level)
    console_handler.setFormatter(
        logging.Formatter("%(message)s")  # 只留 message：字段由 structlog 自己拼好
    )

    root_logger.addHandler(console_handler)

    # ---------- 2. 再配置 structlog 的处理链 ----------
    # 处理链按顺序执行：先合并上下文、加字段，最后由 ConsoleRenderer 渲染成文本
    processors: list[Any] = [
        # 合并 request_id、conversation_id 等上下文变量（用 contextvars 传递）
        structlog.contextvars.merge_contextvars,
        # 添加 Logger 名称
        structlog.stdlib.add_logger_name,
        # 添加日志级别
        structlog.stdlib.add_log_level,
        # 添加时间（utc=False 表示用本地时间）
        structlog.processors.TimeStamper(fmt="%Y-%m-%d %H:%M:%S", utc=False),
        # 允许 logger.info("x=%s", v) 这种占位符写法
        structlog.stdlib.PositionalArgumentsFormatter(),
        # 渲染 stack_info=True 时的堆栈
        structlog.processors.StackInfoRenderer(),
        # 渲染异常堆栈（exc_info 存在时自动附加 traceback）
        structlog.processors.format_exc_info,
        # 彩色控制台渲染（最后一步必须是渲染器）
        structlog.dev.ConsoleRenderer(colors=True),
    ]

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,  # 与标准 logging 协作的 Logger 包装类
        logger_factory=structlog.stdlib.LoggerFactory(),  # 复用标准库的 logger 实例
        cache_logger_on_first_use=True,  # 缓存配置结果，提升性能
    )

    # ---------- 3. 控制第三方库日志噪音 ----------
    logging.getLogger("sqlalchemy.engine").setLevel(
        logging.INFO if log_level == logging.DEBUG else logging.WARNING  # 只在调试时才看 SQL
    )

    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def get_logger(name: str) -> structlog.stdlib.BoundLogger:
    """获取 structlog 日志器；name 一般传 __name__，日志里会显示模块名。"""
    return structlog.get_logger(name)


def _log_level(level: str) -> int:
    """把字符串日志级别（如 "info"）转成 logging 常量；非法值退回 INFO。"""
    return getattr(logging, level.strip().upper(), logging.INFO)
