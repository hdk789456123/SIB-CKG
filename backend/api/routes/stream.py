# ============================================================================
# 模块：backend/api/routes/stream.py
# 职责：定义流式聊天 API 端点（SSE - Server-Sent Events）
# 功能：
#   1. 提供 POST /chat/stream 端点，支持实时流式输出研究答案
#   2. 将应用层的事件流转换为 SSE 协议格式
#   3. 处理依赖注入和请求参数转换
#   4. 实现防御性错误处理，确保 SSE 连接的稳定性
#
# 架构位置：
#   - 位于基础设施层（Infrastructure Layer）的 API 路由
#   - 依赖应用层的服务（ResearchChatService）
#   - 被前端通过 EventSource API 调用
#
# 技术栈：
#   - FastAPI: Web 框架
#   - SSE (Server-Sent Events): 单向实时通信协议
#   - 依赖注入（Dependency Injection）: 服务获取
#
# SSE 协议说明：
#   - 基于 HTTP 长连接，服务器可以持续推送事件
#   - 格式：event: <事件名>\ndata: <JSON数据>\n\n
#   - 前端使用 EventSource API 接收
#   - 比 WebSocket 更简单，适合单向数据流
# ============================================================================

from __future__ import annotations

from typing import Annotated

# [1] FastAPI 核心组件：
#     - APIRouter: 路由分组工具，用于模块化组织端点
#     - Depends: 依赖注入装饰器，自动管理服务生命周期
from fastapi import APIRouter, Depends

# [2] 流式响应类型：
#     StreamingResponse 是 FastAPI 提供的特殊响应类型
#     它接受一个生成器函数，逐个产出数据块发送给客户端
#     适用于 SSE、大文件下载等场景
from fastapi.responses import StreamingResponse

# [3] 依赖注入函数：获取研究聊天服务实例
#     get_research_chat_service 从 DI 容器中创建或复用服务
#     返回 ResearchChatService 实例，已配置好工作流和错误处理策略
from backend.api.deps import get_research_chat_service

# [4] API 请求模式：聊天请求的 Pydantic 模型
#     ChatRequest 定义了前端传入的参数结构：
#       - query: 用户查询文本（必需，最小长度 1）
#       - mode: 运行模式（可选）
#       - history: 对话历史列表
#       - session_id: 会话 ID（用于状态持久化）
#       - user_id: 用户 ID（用于个性化记忆）
from backend.api.schemas.chat import ChatRequest

# [5] 安全常量：通用错误消息
#     GENERIC_ERROR_MESSAGE 是生产环境的默认错误提示
#     用于避免泄露敏感的系统内部信息
#     典型值："请求处理失败，请稍后重试。"
from backend.api.security import GENERIC_ERROR_MESSAGE

# [6] 应用层 DTO：研究聊天请求
#     ResearchChatRequest 是应用层的请求模型
#     与 API 层的 ChatRequest 结构相同，但属于不同的分层
#     这样设计是为了保持分层架构的清晰性
from backend.application.research_chat.dto import ResearchChatRequest

# [7] 表现层转换器：SSE 帧格式化函数
#     to_sse_frame 将应用层事件转换为 SSE 协议格式的字符串
#     例如：event: token\ndata: {"text": "研"}\n\n
from backend.application.research_chat.presenter import to_sse_frame

# [8] 应用层服务：研究聊天服务
#     ResearchChatService 封装了工作流的执行逻辑
#     提供 stream() 方法返回事件迭代器
from backend.application.research_chat.service import ResearchChatService

# [9] 创建路由器实例
#     prefix="/chat": 所有路由都以 /chat 为前缀
#     tags=["stream"]: OpenAPI 文档中的标签分组
#     最终端点路径：POST /chat/stream
router = APIRouter(prefix="/chat", tags=["stream"])


# [10] 流式聊天端点：POST /chat/stream
#      这是前端实时展示研究答案的核心接口
#
#      参数：
#        - request: ChatRequest，FastAPI 自动从请求体解析并验证
#        - service: ResearchChatService，通过依赖注入获取
#
#      返回：
#        - StreamingResponse: SSE 格式的流式响应
#
#      请求示例：
#        POST /chat/stream
#        Content-Type: application/json
#
#        {
#          "query": "磷酸铁锂正极材料的最新进展是什么？",
#          "session_id": "sess_123",
#          "user_id": "user_456",
#          "history": [
#            {"role": "user", "content": "你好"},
#            {"role": "assistant", "content": "你好！有什么可以帮助你的？"}
#          ]
#        }
#
#      响应示例（SSE 格式）：
#        event: plan
#        data: {"task_type":"research","sub_tasks":["检索文献","分析趋势"],"retrieval_focus":["最新进展"],"expected_output_format":"markdown","entities":["磷酸铁锂"]}
#
#        event: token
#        data: {"text":"近"}
#
#        event: token
#        data: {"text":"年"}
#
#        event: done
#        data: {"task_type":"research","plan":{...},"result":{...},"citations":[...],"trust_report":{...},"traces":[...]}
#
#      前端使用示例：
#        const eventSource = new EventSource('/chat/stream', {
#          // 注意：EventSource 只支持 GET，实际需要使用 fetch + ReadableStream
#        });
#
#        // 或使用 fetch API：
#        const response = await fetch('/chat/stream', {
#          method: 'POST',
#          headers: {'Content-Type': 'application/json'},
#          body: JSON.stringify(request)
#        });
#
#        const reader = response.body.getReader();
#        const decoder = new TextDecoder();
#        while (true) {
#          const {done, value} = await reader.read();
#          if (done) break;
#          const chunk = decoder.decode(value);
#          // 解析 SSE 格式的数据
#        }
@router.post("/stream", summary="Stream phase-2 research workflow events")
def chat_stream(
        request: ChatRequest,
        service: Annotated[ResearchChatService, Depends(get_research_chat_service)],
) -> StreamingResponse:
    """
    [11] 端点文档字符串

    稳定的、前端兼容的 SSE 端点，用于 phase-2 工作流。

    Phase-2 指的是第二代研究工作流，包含：
      - 记忆加载与保存
      - 智能规划与任务分解
      - 多阶段检索（向量 + GraphRAG）
      - 证据门控与 MCP 兜底
      - 答案生成与自我验证
      - 信任评估与引用追踪

    此端点保证与前端的事件处理逻辑兼容，事件顺序和格式稳定。
    """

    # [12] 请求模型转换：API 层 → 应用层
    #      ChatRequest (API Schema) → ResearchChatRequest (Application DTO)
    #
    #      为什么需要转换？
    #        - 保持分层架构的清晰性
    #        - API 层可能包含额外的验证逻辑或字段
    #        - 应用层不依赖 FastAPI 的 Pydantic 模型
    #
    #      转换过程：
    #        1. request.model_dump(): 将 Pydantic 模型转为字典
    #        2. ResearchChatRequest.model_validate(): 从字典创建应用层模型
    #
    #      注意：两个模型结构相同，所以可以直接转换
    #      如果未来结构不同，需要在这里做字段映射
    application_request = ResearchChatRequest.model_validate(request.model_dump())

    # [13] 生成器函数：逐个产出 SSE 帧
    #      这是 StreamingResponse 的核心，负责将事件流转换为 SSE 格式
    #
    #      生成器的优势：
    #        - 惰性求值：不需要一次性加载所有数据到内存
    #        - 实时推送：每产生一个事件就立即发送给客户端
    #        - 资源高效：适合长时间运行的任务
    #
    #      工作流程：
    #        1. 调用 service.stream() 获取事件迭代器
    #        2. 遍历每个事件
    #        3. 使用 to_sse_frame() 转换为 SSE 格式字符串
    #        4. yield 发送给客户端
    def generate():
        try:
            # [14] 启动服务层的流式执行
            #      service.stream() 返回 Iterator[StreamEvent]
            #      事件类型包括：
            #        - PlanEvent: 研究计划（任务分解、检索焦点）
            #        - TokenEvent: LLM 生成的文本片段（打字机效果）
            #        - DoneEvent: 最终答案（包含引用、信任报告等）
            #        - ErrorEvent: 错误信息
            #
            #      事件顺序：
            #        PlanEvent → [TokenEvent × N] → DoneEvent
            #        或
            #        ErrorEvent（如果发生错误）
            for event in service.stream(application_request):
                # [15] 转换为 SSE 帧格式
                #      to_sse_frame() 根据事件类型生成不同的 SSE 字符串：
                #
                #      PlanEvent:
                #        event: plan
                #        data: {"task_type":"research","sub_tasks":[...],...}
                #
                #      TokenEvent:
                #        event: token
                #        data: {"text":"研"}
                #
                #      DoneEvent:
                #        event: done
                #        data: {"task_type":"research","plan":{...},...}
                #
                #      ErrorEvent:
                #        event: error
                #        data: {"message":"请求处理失败，请稍后重试。"}
                #
                #      SSE 协议要求：
                #        - 每个事件以 \n\n 结尾
                #        - data 字段必须是 JSON 字符串
                #        - event 字段标识事件类型
                yield to_sse_frame(event)

        # [16] 防御性异常处理：捕获所有未预期的异常
        #      pragma: no cover 告诉测试覆盖率工具忽略此分支
        #      因为这是最后的防线，正常情况下不应该触发
        #
        #      可能的异常情况：
        #        - service.stream() 抛出未捕获的异常
        #        - to_sse_frame() 序列化失败
        #        - 网络中断导致的 IO 错误
        #        - 内存不足等系统级错误
        except Exception:  # pragma: no cover - defensive SSE fallback
            # [17] 导入错误事件类
            #      在异常处理块中导入，避免循环导入问题
            #      虽然可以在文件顶部导入，但这样更明确地表达了意图
            from backend.application.research_chat.events import ErrorEvent

            # [18] 产出通用错误事件
            #      使用 GENERIC_ERROR_MESSAGE 而不是详细错误信息
            #      原因：
            #        - 安全性：避免泄露堆栈跟踪、数据库结构等敏感信息
            #        - 用户体验：友好的提示比技术错误更有用
            #        - 一致性：所有未知错误都返回相同的消息
            #
            #      注意：这里仍然使用 to_sse_frame() 确保格式正确
            #      前端可以统一解析所有 SSE 帧，无需特殊处理错误
            yield to_sse_frame(ErrorEvent(message=GENERIC_ERROR_MESSAGE))

    # [19] 创建流式响应对象
    #      StreamingResponse 是 FastAPI 提供的 SSE 支持类
    #
    #      参数：
    #        - generate(): 生成器函数，逐个产出 SSE 帧字符串
    #        - media_type: MIME 类型，告诉浏览器这是 SSE 流
    #        - headers: 自定义 HTTP 头，控制缓存和缓冲行为
    return StreamingResponse(
        # [20] 生成器：事件流的来源
        #      FastAPI 会异步调用 generate()，逐个读取 yield 的值
        #      并立即发送给客户端，实现实时推送
        generate(),

        # [21] MIME 类型：标识为 SSE 协议
        #      "text/event-stream" 是 SSE 的标准 MIME 类型
        #      浏览器识别后会建立持久连接并等待事件
        media_type="text/event-stream",

        # [22] 响应头：控制缓存和缓冲行为
        headers={
            # [23] 禁用缓存
            #      "no-cache" 告诉浏览器和中间代理不要缓存此响应
            #      对于实时数据流至关重要，避免客户端收到旧数据
            #
            #      注意：这与 HTTP 缓存不同，SSE 本身就是实时的
            #      但某些代理服务器可能会尝试缓存，此头部防止这种情况
            "Cache-Control": "no-cache",

            # [24] 禁用 Nginx 缓冲
            #      "X-Accel-Buffering: no" 是 Nginx 特定的头部
            #      告诉 Nginx 不要缓冲响应，立即转发给客户端
            #
            #      为什么需要这个？
            #        - Nginx 默认会缓冲响应，累积一定大小后才发送
            #        - 这会导致 SSE 事件的延迟，失去实时性
            #        - 设置为 "no" 后，Nginx 会立即转发每个数据块
            #
            #      部署建议：
            #        - 如果使用 Nginx 作为反向代理，必须设置此头部
            #        - 其他代理服务器可能有类似的配置
            #        - 开发环境（直接运行 FastAPI）不受影响
            "X-Accel-Buffering": "no",
        },
    )
