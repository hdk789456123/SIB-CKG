# ============================================================================
# 模块：backend/application/research_chat/service.py
# 职责：研究聊天应用服务层（Application Service）
# 功能：
#   1. 封装研究工作流的执行逻辑
#   2. 提供同步调用（run）和流式输出（stream）两种接口
#   3. 统一处理异常并转换为友好的错误事件
#   4. 作为 API 路由与工作流之间的适配层
#
# 架构位置：
#   - 位于应用层（Application Layer）
#   - 依赖领域层的工作流编排器（ResearchWorkflow）
#   - 被基础设施层的 API 路由调用
#
# 设计模式：
#   - 服务层模式（Service Pattern）：封装业务逻辑
#   - 适配器模式（Adapter Pattern）：将工作流输出适配为 API 所需格式
#   - 责任链模式（Chain of Responsibility）：流式事件的处理链
# ============================================================================

from __future__ import annotations

import logging
from collections.abc import Iterator

# [1] 安全工具：公共错误消息生成
#     public_error_message 根据配置决定暴露详细错误还是通用提示
#     用于生产环境的安全防护，避免泄露敏感信息
from backend.api.security import public_error_message

# [2] 数据传输对象（DTO）：请求和响应模型
#     ResearchChatRequest: 前端传入的研究聊天请求
#       - query: 用户查询文本
#       - mode: 运行模式（可选）
#       - history: 对话历史列表
#       - session_id: 会话 ID（用于状态持久化）
#       - user_id: 用户 ID（用于个性化记忆）
#     ResearchChatResult: 同步调用的返回结果
#       - answer: 结构化的研究答案（ResearchAnswer）
from backend.application.research_chat.dto import ResearchChatRequest, ResearchChatResult

# [3] 流式事件定义：SSE（Server-Sent Events）协议的消息类型
#     DoneEvent: 完成事件，包含最终答案
#     ErrorEvent: 错误事件，包含错误消息
#     PlanEvent: 计划事件，展示研究计划的生成过程
#     PlanPayload: 计划事件的载荷，包含任务分解、检索焦点等
#     StreamEvent: 所有流式事件的联合类型（Union Type）
#     TokenEvent: Token 事件，用于实时输出 LLM 生成的文本片段
from backend.application.research_chat.events import (
    DoneEvent,
    ErrorEvent,
    PlanEvent,
    PlanPayload,
    StreamEvent,
    TokenEvent,
)

# [4] 工作流编排器：核心业务逻辑
#     ResearchWorkflow 是 LangGraph 编译后的可执行图
#     负责编排完整的研究流程：记忆加载 → 规划 → 检索 → 证据门控 → MCP → 生成 → 验证 → 整合 → 记忆保存
from backend.workflows.research.graph import ResearchWorkflow

# [5] 日志记录器：用于记录服务层的运行状态
#     logger 遵循 Python 标准 logging 模块的命名规范
#     使用 __name__ 确保日志层级与模块路径一致
logger = logging.getLogger(__name__)


class ResearchChatService:
    """
    [6] 研究聊天服务类

    职责：
      - 封装 ResearchWorkflow 的执行逻辑
      - 提供统一的同步/流式接口给 API 层
      - 处理异常情况并转换为标准化的错误响应

    依赖注入：
      - workflow: 研究工作流实例（必需）
      - expose_error_details: 是否暴露详细错误信息（可选，默认 False）

    使用场景：
      - API 路由中注入此服务处理 /chat 和 /chat/stream 端点
      - 单元测试中可 mock workflow 进行隔离测试

    示例：
      service = ResearchChatService(workflow=workflow, expose_error_details=True)

      # 同步调用
      result = service.run(request)

      # 流式调用
      for event in service.stream(request):
          if event.event == "token":
              yield event.text
    """

    # [7] 构造函数：初始化服务实例
    #     参数：
    #       - workflow: ResearchWorkflow 实例，负责执行研究工作流
    #       - expose_error_details: 布尔值，控制错误信息的详细程度
    #         - True: 暴露完整的异常堆栈（开发/测试环境）
    #         - False: 仅返回通用错误提示（生产环境，防止信息泄露）
    def __init__(self, workflow: ResearchWorkflow, *, expose_error_details: bool = False) -> None:
        # [8] 存储工作流实例
        #     使用私有属性 _workflow 遵循封装原则
        self._workflow = workflow

        # [9] 存储错误详情暴露标志
        #     使用关键字参数（keyword-only）提高可读性
        self._expose_error_details = expose_error_details

    # [10] 内部方法：创建错误事件
    #      将异常转换为标准化的 ErrorEvent 对象
    #      参数：exc - 捕获的异常对象
    #      返回：ErrorEvent 实例，包含安全的错误消息
    #      副作用：记录完整的异常堆栈到日志系统
    def _error_event(self, exc: Exception) -> ErrorEvent:
        # [11] 记录异常日志
        #      logger.exception 会自动包含堆栈跟踪信息
        #      便于开发人员调试和问题排查
        logger.exception("Research chat stream failed")

        # [12] 创建错误事件
        #      public_error_message 根据 expose_error_details 决定返回内容：
        #        - expose_error_details=True: 返回 str(exc) + 堆栈信息
        #        - expose_error_details=False: 返回通用提示"请求处理失败，请稍后重试。"
        return ErrorEvent(
            message=public_error_message(exc, expose_error_details=self._expose_error_details)
        )

    # [13] 同步执行方法：一次性返回完整答案
    #      这是简单的调用方式，适用于不需要实时反馈的场景
    #      参数：request - 研究聊天请求对象
    #      返回：ResearchChatResult，包含结构化的研究答案
    #      异常：如果工作流执行失败，异常会向上传播到调用者
    def run(self, request: ResearchChatRequest) -> ResearchChatResult:
        # [14] 调用工作流的同步执行方法
        #      workflow.invoke 会阻塞直到所有节点执行完毕
        #      返回 ResearchAnswer 对象（包含 content, citations, trust_report 等）
        answer = self._workflow.invoke(request)

        # [15] 包装为服务层响应对象
        #      ResearchChatResult 是简单的 DTO，只包含 answer 字段
        #      这样设计是为了保持 API 层的灵活性（未来可能添加其他字段）
        return ResearchChatResult(answer=answer)

    # [16] 流式执行方法：逐步产出事件
    #      这是 SSE（Server-Sent Events）的核心实现
    #      参数：request - 研究聊天请求对象
    #      返回：Iterator[StreamEvent]，逐个产出不同类型的事件
    #
    #      事件类型及顺序：
    #        1. PlanEvent: 研究计划生成后立即产出（展示任务分解）
    #        2. TokenEvent: LLM 生成答案时实时产出每个 token（打字机效果）
    #        3. DoneEvent: 工作流完成后产出最终答案
    #        4. ErrorEvent: 任何阶段出错时产出错误信息
    #
    #      使用示例（FastAPI 端点）：
    #        @app.get("/chat/stream")
    #        async def stream_chat(request: ResearchChatRequest):
    #            return EventSourceResponse(
    #                service.stream(request),
    #                media_type="text/event-stream"
    #            )
    def stream(self, request: ResearchChatRequest) -> Iterator[StreamEvent]:
        # [17] 初始化最终状态变量
        #      final_state 用于存储工作流执行完成后的完整状态
        #      初始值为 None，在循环中由 "values" 模式的数据块更新
        final_state: dict[str, object] | None = None

        try:
            # [18] 启动工作流流式执行
            #      workflow.stream 返回一个迭代器，逐个产出 (mode, data) 元组
            #      mode 有两种：
            #        - "custom": 节点通过 SendEvent 主动产出的自定义事件
            #        - "values": 每次状态更新后的完整状态快照
            for chunk in self._workflow.stream(request):
                # [19] 数据块格式验证
                #      只处理符合预期的 tuple 格式 (mode, data)
                #      其他格式的数据块直接跳过（防御性编程）
                if not isinstance(chunk, tuple) or len(chunk) != 2:
                    continue

                # [20] 解包数据块
                #      mode: 字符串，标识数据类型（"custom" 或 "values"）
                #      data: 任意类型，实际的数据内容
                mode, data = chunk

                # [21] 处理自定义事件（custom mode）
                #      这些事件由工作流节点主动发送，用于实时反馈
                if mode == "custom" and isinstance(data, dict):
                    # [22] 提取事件名称
                    #      event_name 可能是 "plan", "token", "progress" 等
                    event_name = data.get("event")

                    # [23] 处理计划事件
                    #      当 planner 节点生成研究计划后触发
                    #      前端可以展示任务分解、检索焦点等信息
                    if event_name == "plan":
                        # [24] 验证并解析计划载荷
                        #      PlanPayload.model_validate 确保数据结构符合预期
                        #      如果验证失败会抛出 ValidationError（会被外层 try 捕获）
                        payload = PlanPayload.model_validate(data.get("data", {}))

                        # [25] 产出计划事件
                        #      PlanEvent 包含完整的计划信息
                        #      前端收到后可以立即展示研究计划
                        yield PlanEvent(data=payload)

                    # [26] 处理 Token 事件
                    #      当 answer 节点的 LLM 流式输出时触发
                    #      实现打字机效果，提升用户体验
                    elif event_name == "token":
                        # [27] 提取 token 文本
                        #      使用 .get("text", "") 避免 KeyError
                        #      如果 text 为 None，转换为空字符串
                        token_text = data.get("text", "")

                        # [28] 产出 Token 事件
                        #      TokenEvent 包含单个 token 或一小段文本
                        #      前端可以实时追加显示
                        yield TokenEvent(text="" if token_text is None else str(token_text))

                # [29] 处理状态值更新（values mode）
                #      这些是 LangGraph 自动产出的状态快照
                #      用于获取工作流执行完成后的最终状态
                elif mode == "values" and isinstance(data, dict):
                    # [30] 检测最终答案
                    #      当 finalize 节点设置 final_answer 字段时
                    #      保存此时的完整状态供后续提取答案
                    if "final_answer" in data:
                        final_state = data

        # [31] 异常处理：工作流执行失败
        #      捕获所有异常，包括：
        #        - LLM API 调用失败
        #        - 向量数据库连接错误
        #        - 数据验证错误
        #        - 网络超时等
        except Exception as exc:
            # [32] 产出错误事件
            #      _error_event 会记录日志并生成安全的错误消息
            yield self._error_event(exc)

            # [33] 提前返回
            #      发生错误后不再继续处理，直接结束生成器
            return

        # [34] 验证最终状态是否存在
        #      如果 final_state 仍为 None，说明工作流异常终止
        #      可能的原因：
        #        - 工作流图中没有节点设置 final_answer
        #        - 所有节点都执行了但状态未正确传递
        if final_state is None:
            # [35] 产出缺失状态的错误事件
            #      根据 expose_error_details 决定错误消息的详细程度
            yield ErrorEvent(
                message="Workflow completed without a final result state."
                if self._expose_error_details
                else "请求处理失败，请稍后重试。"
            )

            # [36] 提前返回
            return

        # [37] 从最终状态提取答案
        #      这一步可能会失败，例如：
        #        - final_answer 字段格式不正确
        #        - Pydantic 验证失败
        #        - 缺少必需的字段
        try:
            # [38] 调用工作流的答案提取方法
            #      answer_from_state 会处理不同类型的 payload：
            #        - ResearchAnswer 对象：直接返回
            #        - dict: 使用 model_validate 反序列化
            #        - 其他：抛出 ValueError
            answer = self._workflow.answer_from_state(final_state)

        # [39] 异常处理：答案提取失败
        #      这通常意味着工作流状态损坏或节点实现有误
        except Exception as exc:
            # [40] 产出错误事件
            #      记录详细的异常信息供调试
            yield self._error_event(exc)

            # [41] 提前返回
            return

        # [42] 产出完成事件
        #      DoneEvent 包含最终的结构化答案
        #      这是流式输出的最后一个事件（除非后面还有错误）
        #
        #      ResearchAnswer 结构：
        #        - content: 答案正文（Markdown 格式）
        #        - citations: 引用列表（包含来源、页码等）
        #        - trust_report: 信任报告（质量评估分数）
        #        - traces: 执行轨迹（用于调试和审计）
        yield DoneEvent(response=answer)
