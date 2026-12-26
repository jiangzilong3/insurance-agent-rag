"""会话模块的业务异常定义。"""

from app.core.exceptions import ApplicationError


class ChatThreadNotFoundError(ApplicationError):
    """会话不存在或不属于当前用户。

    只覆盖三个类属性即可，异常响应由 app/main.py 的全局处理器统一输出。
    注意：业务上返回 404 更合适，这里沿用 400（避免与“参数错误”混淆可改成 404）。
    """

    status_code = 400
    code = "CHAT_THREAD_NOT_FOUND"
    message = "会话不存在或不属于当前用户"
