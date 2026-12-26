"""配置模块：从项目根目录的 .env 读取配置，并聚合成统一的 settings 对象。"""

from pathlib import Path

from pydantic import Field, PostgresDsn, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

# 以当前文件为基准向上找两级父目录，即项目根目录（app/core/config.py → app/core → app → 根）
APP_ROOT = Path(__file__).resolve().parents[2]


class EnvSettings(BaseSettings):
    """公共 settings：统一指定 .env 位置，避免每个子类重复配置。"""

    model_config = SettingsConfigDict(
        env_file=(APP_ROOT / ".env",),  # 用绝对路径读取，避免工作目录不同导致读不到配置
        env_file_encoding="utf-8",
        extra="ignore",  # settings 中未定义的字段被忽略（允许 .env 里有其他工具的变量）
    )


class AppSettings(EnvSettings):
    """应用相关设置。"""

    name: str = Field(alias="APP_NAME")  # 应用名，会显示在 /docs 标题
    host: str = Field(alias="APP_HOST", default="127.0.0.1")  # 0.0.0.0 表示允许局域网访问
    port: int = Field(alias="APP_PORT", default=8001)
    debug: bool = Field(alias="APP_DEBUG", default=True, description="是否开启FastAPI的DEBUG模式")


class DatabaseSettings(EnvSettings):
    """数据库相关设置。"""

    host: str = Field(alias="DB_HOST", default="localhost")
    port: int = Field(alias="DB_PORT", default=5432)
    name: str = Field(alias="DB_NAME", default="insurance")
    user: str = Field(alias="DB_USER", default="insurance")
    password: str = Field(alias="DB_PASSWORD", default="")  # 必填，真实密码只放 .env，不写进代码
    echo: bool = Field(alias="DB_ECHO", default=False)  # 是否打印 SQL，调试时临时打开
    pool_size: int = Field(alias="DB_POOL_SIZE", default=5)  # 连接池常驻连接数
    max_overflow: int = Field(alias="DB_MAX_OVERFLOW", default=10)  # 池满后允许的临时连接数
    pool_recycle: int = Field(alias="DB_POOL_RECYCLE", default=1800)  # 连接存活秒数，到期重建

    # 普通方法（不能加 @property/@computed_field：它需要 scheme 参数，作为属性访问会缺参报错）
    def build_url(self, scheme: str) -> str:
        return PostgresDsn.build(
            scheme=scheme,
            host=self.host,
            port=self.port,
            username=self.user,
            password=self.password,
            path=self.name,
        ).encoded_string()

    @computed_field
    @property
    def url(self) -> str:
        return self.build_url("postgresql+asyncpg")

    @computed_field
    @property
    def checkpoint_url(self) -> str:
        return self.build_url("postgresql")


class LLMSettings(EnvSettings):
    """模型相关配置（当前使用阿里云百炼的 OpenAI 兼容接口）。"""

    api_key: str = Field(alias="DASHSCOPE_API_KEY")  # 必填，百炼的 sk- 开头 key
    base_url: str = Field(alias="DASHSCOPE_BASE_URL")  # 必填，兼容接口地址（.../compatible-mode/v1）
    chat_model: str = Field(alias="CHAT_MODEL", default="glm-5.4")  # 百炼上实际可用的模型名


class LoggingSettings(EnvSettings):
    """日志相关配置。"""

    level: str = Field(alias="LOGGING_LEVEL", default="INFO")  # 可选：DEBUG、INFO、WARNING、ERROR、CRITICAL

class RAGSettings(EnvSettings):
    """RAG相关配置"""
    mineru_token: str = Field(alias="MINERU_TOKEN")
    milvus_host: str = Field(alias="MILVUS_HOST", default="127.0.0.1")
    milvus_port: int = Field(alias="MILVUS_PORT", default=19530)
    embedding_model: str = Field(alias="EMBEDDING_MODEL", default="text-embedding-v4")  # 百炼向量模型
    optimize_model: str = Field(alias="RAG_OPTIMIZE_MODEL", default="qwen4-max")  # Markdown 优化模型

    @computed_field
    @property
    def milvus_url(self) -> str:
        return f"http://{self.milvus_host}:{self.milvus_port}"

class Settings(BaseSettings):
    """配置聚合根：把各分组配置挂到命名空间下，使用时写 settings.db.host 更直观。"""

    app: AppSettings = Field(default_factory=AppSettings)
    db: DatabaseSettings = Field(default_factory=DatabaseSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    rag: RAGSettings = Field(default_factory=RAGSettings)


# 项目启动即初始化（模块级单例）：各模块只需 from app.core.config import settings
settings = Settings()


