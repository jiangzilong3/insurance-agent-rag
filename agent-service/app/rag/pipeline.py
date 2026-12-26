import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

from langchain.chat_models import init_chat_model
from langchain_core.documents import Document
from langchain_milvus import Milvus
from langchain_text_splitters import (
    MarkdownHeaderTextSplitter,
    RecursiveCharacterTextSplitter,
)
from mineru import MinerU

from app.core.config import APP_ROOT, settings
from app.infra.database import AsyncSessionFactory
from app.modules.product.models import Product
from app.rag.models import ParentChunk
from app.rag.repository import ParentChunkRepository
from app.core.logging import get_logger
logger = get_logger(__name__)


MARKDOWN_OPTIMIZATION_PROMPT = """
下面这份 Markdown 文档是从保险条款 PDF 解析得来，由于 PDF 中的各个小节是以表格形式存在，所以解析时出现错乱。你分析内容，帮我转为格式正确的 Markdown，特别是标题编号要正确。
- 标题等级要从 1 级标题开始，逐层增加，目录和文档名不计入标题等级。
- 输出结果中不要包含正文开始之前的部分。
- 输出结果只包含 Markdown 正文，不要解释或代码围栏。
- 不要修改保险条款。
""".strip()


class RAGPipeline:

    def __init__(self, vector_store: Milvus) -> None:
        self._vector_store = vector_store

        # 1.初始化文档解析工具
        self._mineru = MinerU(settings.rag.mineru_token)

        # 条款 Markdown 优化专用模型（默认 glm-5.4）
        # glm-5.4 强制开启思考模式，不能传 thinking=disabled（会 400）；
        # 仅在 qwen 系列时关闭 thinking；同时给足 max_tokens（思考+正文都要占额度）
        model_kwargs: dict = {
            "model": settings.rag.optimize_model,
            "model_provider": "openai",
            "api_key": settings.llm.api_key,
            "base_url": settings.llm.base_url,
            "max_tokens": 16000,
            "timeout": 120,  # 单段请求超时（秒），避免网络/睡眠后请求无限挂起
        }
        if settings.rag.optimize_model.startswith("qwen"):
            model_kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
        self._model = init_chat_model(**model_kwargs)

        # 2.初始化文档切分工具
        self._markdown_splitter = MarkdownHeaderTextSplitter(
            headers_to_split_on=[
                ("#", "h1"),
                ("##", "h2"),
                ("###", "h3"),
                ("####", "h4"),
            ],
            strip_headers=True,
        )
        self._child_splitter = RecursiveCharacterTextSplitter(
            chunk_size=500,
            chunk_overlap=50,
            separators=["\n\n", "\n", "。", "；", ";", "，", ","],
            keep_separator="end",
        )
        logger.info("RAG Pipeline 初始化完成✅️")

    async def ingest(self, product: Product) -> None:
        # 1.解析并优化保险条款
        markdown = self._parse_and_optimize(product.clause_name)

        # 2.切分父块和子块
        parent_chunks, child_chunks = self._chunk(markdown, product)
        if not parent_chunks or not child_chunks:
            raise ValueError(
                f"产品 id={product.id} 条款切分结果为空（markdown 长度 {len(markdown)}），"
                "请检查条款解析与优化结果"
            )

        # 3.子块存入Milvus
        self._save_child_chunks(product.id, child_chunks)

        # 4.父块存入PostgreSQL
        await self._save_parent_chunks(product.id, parent_chunks)
        logger.info(
            "产品 id=%s 入库完成：父块 %d 个，子块 %d 个",
            product.id, len(parent_chunks), len(child_chunks),
        )

    def _parse_and_optimize(self, clause_name: str) -> str:
        # 1.使用MinerU解析PDF
        file_path = Path(APP_ROOT / "data" / "raw" / "kb" / clause_name)
        if not file_path.exists():
            raise FileNotFoundError(f"条款文件不存在: {file_path}")
        result = self._mineru.extract(str(file_path))
        raw_markdown = (result.markdown or "").strip()
        if not raw_markdown:
            raise ValueError(f"条款 {clause_name} 经 MinerU 解析后内容为空")

        # 2.长文档分段：整篇一次输出容易超 max_tokens 被截断，按段落/小节切段后逐段优化
        chunks = self._split_for_optimization(raw_markdown)
        logger.info(
            "条款 %s 解析得到 %d 字符，切分为 %d 段送模型优化",
            clause_name, len(raw_markdown), len(chunks),
        )
        # 3.并发优化各段（glm 单段较慢，串行 22 段要很久；保持顺序返回）
        with ThreadPoolExecutor(max_workers=4) as executor:
            futures = [
                executor.submit(self._optimize_chunk, clause_name, index, len(chunks), chunk)
                for index, chunk in enumerate(chunks, start=1)
            ]
            optimized = [future.result() for future in futures]

        return "\n\n".join(optimized)

    def _optimize_chunk(self, clause_name: str, index: int, total: int, chunk: str) -> str:
        """优化单个分段；异常或空结果时回退原始文本（不抛异常，保证整体能完成）。"""
        try:
            response = self._model.invoke(
                [
                    {"role": "system", "content": MARKDOWN_OPTIMIZATION_PROMPT},
                    {"role": "user", "content": chunk},
                ]
            )
            content = response.content if isinstance(response.content, str) else str(response.content)
            content = content.strip()
            finish_reason = response.response_metadata.get("finish_reason")
        except Exception as exc:  # 超时/网络断开等：回退原始文本，不中断整个产品
            logger.warning(
                "条款 %s 第 %d/%d 段 Markdown 优化调用异常，回退使用原始文本: %s",
                clause_name, index, total, exc,
            )
            return chunk
        if not content:
            # glm-5.4 强制思考时偶发把 max_tokens 全耗在 reasoning 上（finish_reason=length），
            # 此时正文为空；回退使用 MinerU 原始段落，避免整篇知识库构建失败
            logger.warning(
                "条款 %s 第 %d/%d 段 Markdown 优化结果为空（finish_reason=%s），回退使用原始文本",
                clause_name, index, total, finish_reason,
            )
            return chunk
        logger.info("条款 %s 优化进度 %d/%d 段完成（输出 %d 字符）", clause_name, index, total, len(content))
        return content

    @staticmethod
    def _split_for_optimization(markdown: str, max_chars: int = 4000) -> list[str]:
        """把长 Markdown 按段落切成不超过 max_chars 的片段（优先保留小节/段落完整）。

        说明：标题行与正文之间用换行连接，按空行切分后每段仍是完整段落；
        超长段落再在换行或字符边界硬切，最后贪心合并成不超过 max_chars 的块。
        """
        pieces: list[str] = []
        for paragraph in re.split(r"\n{2,}", markdown):
            paragraph = paragraph.strip()
            if not paragraph:
                continue
            while len(paragraph) > max_chars:
                cut = paragraph.rfind("\n", 0, max_chars)
                if cut <= 0:
                    cut = max_chars
                piece = paragraph[:cut].strip()
                if piece:
                    pieces.append(piece)
                paragraph = paragraph[cut:].strip()
            if paragraph:
                pieces.append(paragraph)

        chunks: list[str] = []
        buffer = ""
        for piece in pieces:
            candidate = f"{buffer}\n\n{piece}" if buffer else piece
            if buffer and len(candidate) > max_chars:
                chunks.append(buffer)
                buffer = piece
            else:
                buffer = candidate
        if buffer:
            chunks.append(buffer)
        return chunks

    def _chunk(
        self,
        markdown: str,
        product: Product,
    ) -> tuple[list[ParentChunk], list[Document]]:
        # 1.按照Markdown标题切分父块
        sections = self._markdown_splitter.split_text(markdown)
        parent_chunks: list[ParentChunk] = []
        child_chunks: list[Document] = []

        # 2.遍历父块，继续切分子块
        for section in sections:
            section_path = list(section.metadata.values())
            parent = ParentChunk(
                id=uuid4(),
                product_id=product.id,
                clause_name=product.clause_name,
                section_path=section_path,
                content=section.page_content,
            )
            parent_chunks.append(parent)

            # 子块通过parent_id关联父块
            section.metadata = {
                "product_id": product.id,
                "parent_id": str(parent.id),
            }
            children = self._child_splitter.split_documents([section])

            # 把章节路径拼接到子块正文中，补充语义上下文
            section_header = "\n".join(section_path) + "\n"
            for child in children:
                child.page_content = section_header + child.page_content
            child_chunks.extend(children)

        return parent_chunks, child_chunks

    def _save_child_chunks(
        self,
        product_id: int,
        child_chunks: list[Document],
    ) -> None:
        # Collection存在时，先删除该产品的旧子块
        if self._vector_store.client.has_collection(
            self._vector_store.collection_name
        ):
            self._vector_store.delete(expr=f"product_id == {product_id}")
        # 再新增子块
        self._vector_store.add_documents(child_chunks)

    async def _save_parent_chunks(
        self,
        product_id: int,
        parent_chunks: list[ParentChunk],
    ) -> None:
        async with AsyncSessionFactory() as session:
            async with session.begin():
                repository = ParentChunkRepository(session)
                # 删除旧父块
                await repository.delete_by_product_id(product_id)
                # 添加新父块
                repository.add_all(parent_chunks)

    def close(self):
        """关闭mineru连接"""

        self._mineru.close()
