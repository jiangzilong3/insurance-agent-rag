"""应用业务异常基类：统一承载 HTTP 状态码、错误码与提示语。"""


class ApplicationError(Exception):
    """应用业务异常基类。

    子类只需覆盖这三个类属性即可被全局异常处理器（app/main.py 里的
    handle_application_error）统一转成 JSON 响应，无需在路由里写 try/except。
    """

    status_code: int = 500  # 默认状态码（未预期的服务端错误）
    code: str = "APPLICATION_ERROR"  # 默认异常 code，前端可用于分支判断
    message: str = "服务器内部错误"  # 默认异常提示，可直接展示给用户
