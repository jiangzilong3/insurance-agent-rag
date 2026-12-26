"""对话模块的业务层：校验会话归属 → 调用 Agent 流式生成 → 以 SSE 事件返回。"""

from collections.abc import AsyncIterator

from fastapi.sse import ServerSentEvent
from langchain_core.messages import HumanMessage, AIMessage
from langgraph.graph.state import CompiledStateGraph
from langgraph.stream import CustomTransformer
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.schemas import AdditionalInfo
from app.core.logging import get_logger
from app.modules.chat.schemas import ChatRequest
from app.modules.chat_threads.exceptions import ChatThreadNotFoundError
from app.modules.chat_threads.repository import ChatThreadRepository

logger = get_logger(__name__)


class ChatService:
    """对话业务服务。"""

    def __init__(self, session: AsyncSession, agent: CompiledStateGraph):
        # 仓储用同一个 session 校验会话归属；agent 是应用级单例（lifespan 中初始化）
        self.repository = ChatThreadRepository(session)
        self.agent = agent

    async def chat_stream(
        self,
        user_id: int,
        request: ChatRequest,
    ) -> AsyncIterator[ServerSentEvent]:
        """流式对话：返回一个异步生成器，逐块产出 SSE 事件。

        注意：函数体内有 yield，所以它是异步生成器函数，调用方拿到的是生成器对象，
        应直接迭代（async for）或交给 SSE 响应包装，不能 await 出字符串。
        """
        # 1. 校验会话是否属于当前用户（同时完成存在性与归属校验，越权一律 404/400）
        thread = await self.repository.find_owned(
            request.thread_id,
            user_id,
        )
        if thread is None:
            # 抛出业务异常，由全局异常处理器统一转成 JSON 响应
            raise ChatThreadNotFoundError

        # 2. 调用 Agent
        # 2.1 消息输入：本轮用户消息（LangGraph 的输入形状是 {"messages": [...]}）
        _input = {"messages": [HumanMessage(content=request.message)]}
        # 2.2 会话 ID：checkpointer 以 thread_id 为键存取历史消息，同一 thread 自动带上下文
        config = {"configurable": {"thread_id": str(request.thread_id)}}
        # 2.3 调用（v3 实验性流式协议）：await 后得到 AsyncGraphRunStream；
        #     stream.messages 是 v3 的消息投影通道，必须在异步模式下用 async for 读取
        stream = await self.agent.astream_events(
            _input,
            config,
            version="v3",
            transformers=[  CustomTransformer],
        )

        final_message_id: str | None = None
        additional_info: AdditionalInfo = {}

        # 3. 逐块产出 SSE 事件
        async for event in stream:
            method = event['method']
            # 判断事件类型，可以是messages、interrupts等等
            if method == 'messages':
                payload = event['params']['data']
                data = payload[0]
                # v3 原始事件里第二项是 metadata，含 langgraph_node；
                # route 节点的意图识别模型输出（RouteResult JSON）不是给用户的内容，跳过
                metadata = (
                    payload[1]
                    if isinstance(payload, tuple) and len(payload) > 1 and isinstance(payload[1], dict)
                    else {}
                )
                # route 节点有两类输出：
                # 1) 意图识别模型的流式片段（dict，RouteResult JSON）→ 跳过；
                # 2) 寒暄/固定回复的整条 AIMessage（isinstance AIMessage）→ 要发给前端
                if metadata.get('langgraph_node') == 'route' and not isinstance(data, AIMessage):
                    continue
                if isinstance(data, AIMessage):
                    yield ServerSentEvent(data=data.text, event="message")
                elif data.get('delta') and data['delta'].get('text'):
                    yield ServerSentEvent(data=data['delta'].get('text'), event="message")
                elif data.get('event') == 'message-start' and data.get('id'):
                    # 第一个消息片段会传递Message的id
                    final_message_id = data.get('id')

            if method == 'custom':
                data = event["params"]["data"]
                if isinstance(data, dict) and data.get("type") == "additional_info":
                    additional_info = data.get("data", {})
                    yield ServerSentEvent(data=additional_info, event="additional_info")

        if final_message_id and additional_info:
             # 将additional_info更新到state中
             await self.agent.aupdate_state(
                 config,
                 {"additional_info": {final_message_id: additional_info}}
                    )

        # 4. 结束标记：前端据此判断流已结束（区别于正常文本内容）
        yield ServerSentEvent(data="end", event="done")
