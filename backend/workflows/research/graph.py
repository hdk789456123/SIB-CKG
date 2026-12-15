# ============================================================================
# 模块：backend/workflows/research/graph.py
# 职责：定义研究工作流程的图结构（LangGraph Workflow）
# 功能：
#   1. 编排完整的研究流程：记忆加载 → 规划 → 检索 → 证据门控 → MCP → 生成 → 验证 → 整合 → 记忆保存
#   2. 管理状态在各节点间的传递
#   3. 提供同步调用（invoke）和流式输出（stream）两种执行模式
#   4. 支持检查点持久化（Checkpointer）实现断点续传
#
# LangGraph 核心概念：
#   - StateGraph: 有向图，节点是处理函数，边是数据流
#   - Node: 图中的处理单元，读取/修改 State
#   - Edge: 节点间的连接，决定执行顺序
#   - Checkpointer: 状态持久化机制，支持暂停/恢复
# ============================================================================

# [1] 类型注解导入：确保 Python 3.7+ 的向前兼容性
from __future__ import annotations

# [2] 迭代器类型：用于 stream 方法的返回类型注解
#     Iterator[tuple[str, Any]] 表示逐个产出 (模式, 数据) 元组
from collections.abc import Iterator

# [3] 通用类型注解：
#     - Any: 任意类型，用于灵活的数据结构
#     - cast: 类型转换函数，告诉类型检查器某个变量的实际类型
from typing import Any, cast

# [4] LangChain 消息类：人类消息
#     HumanMessage 代表用户输入的消息
#     用于构建对话历史
from langchain.messages import HumanMessage

# [5] LangChain 核心消息类型：任意消息
#     AnyMessage 是所有消息类型的联合类型
#     包括：HumanMessage, AIMessage, SystemMessage, ToolMessage 等
from langchain_core.messages import AnyMessage

# [6] LangGraph 图结构常量：
#     - START: 图的起始节点标记
#     - END: 图的结束节点标记
#     - StateGraph: 状态图构建器，用于定义工作流
from langgraph.graph import END, START, StateGraph

# [7] 应用层 DTO：研究聊天请求
#     ResearchChatRequest 包含前端传入的所有参数
#     包括：query, history, session_id, user_id, mode 等
from backend.application.research_chat.dto import ResearchChatRequest

# [8] 领域模型：研究答案
#     ResearchAnswer 是最终输出的结构化答案
#     包含：content, citations, trust_report, traces 等
from backend.domain.chat import ResearchAnswer

# [9] 领域模型：信任报告
#     TrustReport 包含答案的质量评估信息
#     用于 verify 节点输出
from backend.domain.trust import TrustReport

# [10] AI 基础设施：消息转换工具
#      history_to_messages 将字典格式的对话历史转换为 LangChain 消息对象
from backend.infrastructure.ai.messages import history_to_messages

# [11] 工作流契约：端口接口定义（Port Interfaces）
#      这些是依赖注入的抽象接口，遵循端口-适配器模式
#      - PlannerPort: 规划器接口（生成研究计划）
#      - RetrieverPort: 检索器接口（从向量数据库检索文档）
#      - AnswererPort: 答案生成器接口（基于上下文生成答案）
#      - VerifierPort: 验证器接口（评估答案质量）
#      - MemoryPort: 记忆管理接口（加载/保存长期记忆）
#      - MCPPort: MCP 协议接口（调用外部工具）
#      - EvidencePolicySettings: 无证据策略配置，控制 evidence_gate 与 mcp 节点行为
#      - LoadedMemoryContext: 加载的记忆上下文数据结构
from backend.workflows.research.contracts import (
    AnswererPort,
    LoadedMemoryContext,
    MCPPort,
    MemoryPort,
    PlannerPort,
    RetrieverPort,
    VerifierPort,
)

# [12] 工作流节点工厂函数：
#      每个 make_*_node 函数返回一个符合 LangGraph 签名的节点函数
#      节点函数签名：def node(state: ResearchGraphState) -> dict[str, Any]
#      - make_load_memory_node: 创建记忆加载节点
#      - make_planner_node: 创建研究规划节点
#      - make_retrieve_node: 创建文档检索节点
#      - make_evidence_gate_node: 创建证据门控节点，判断是否需要 MCP 兜底
#      - make_mcp_node: 创建回答前 MCP 兜底节点
#      - make_answer_node: 创建答案生成节点
#      - make_verify_node: 创建答案验证节点
#      - make_finalize_node: 创建结果整合节点
#      - make_remember_memory_node: 创建记忆保存节点
from backend.workflows.research.nodes.answer import make_answer_node
from backend.workflows.research.nodes.answer_retry import (
    make_answer_retry_node,
    needs_answer_retry,
    needs_retry_verification,
)
from backend.workflows.research.nodes.evidence_gate import make_evidence_gate_node
from backend.workflows.research.nodes.finalize import make_finalize_node
from backend.workflows.research.nodes.graph_query import GraphQueryPort, make_graph_query_node
from backend.workflows.research.nodes.mcp import make_mcp_node
from backend.workflows.research.nodes.memory import make_load_memory_node, make_remember_memory_node
from backend.workflows.research.nodes.planner import make_planner_node
from backend.workflows.research.nodes.retrieve import make_retrieve_node
from backend.workflows.research.nodes.rewrite import (
    QueryRewriterPort,
    make_rewrite_node,
    needs_rewrite,
)
from backend.workflows.research.nodes.verify import make_verify_node, supports_assessment_only
from backend.workflows.research.policies.evidence import EvidencePolicySettings

# [13] 工作流状态定义：
#      ResearchGraphState 定义了图中传递的所有状态字段
#      详见 state.py 的详细注解
from backend.workflows.research.state import ResearchGraphState


# ============================================================================
# 空对象模式（Null Object Pattern）：默认实现
# ============================================================================
# [14] 空记忆运行时：当 memory 未配置时的降级实现
#      设计目的：
#        - 避免在代码中频繁检查 if memory is not None
#        - 提供无操作的默认行为
#        - 符合开闭原则（Open-Closed Principle）
class _NoopMemoryRuntime:
    """
    [15] 空记忆运行时实现

    行为：
      - load_for_prompt: 返回空的记忆上下文
      - remember_answer: 不执行任何操作

    使用场景：
      - 开发环境不需要持久化记忆
      - 测试环境中隔离记忆依赖
      - 生产环境中 MEMORY_ENABLED=false
    """

    # [16] 加载记忆（空实现）
    #      参数：user_id - 用户标识
    #      返回：空的 LoadedMemoryContext 对象
    #      效果：long_term_memories 和 long_term_context 保持为空
    def load_for_prompt(self, *, user_id: str) -> LoadedMemoryContext:
        return LoadedMemoryContext()

    # [17] 保存记忆（空实现）
    #      参数：
    #        - user_id: 用户标识
    #        - query: 用户查询
    #        - answer: 生成的答案
    #        - trust_report: 信任报告（可选）
    #      返回：None（不执行任何操作）
    #      效果：答案不会被保存到 MySQL
    def remember_answer(
            self,
            *,
            user_id: str,
            query: str,
            answer: ResearchAnswer,
            trust_report: TrustReport | None,
    ) -> None:
        return None


# [18] 空 MCP 运行时：当 MCP 未配置时的降级实现
#      设计目的：
#        - 允许工作流在没有外部工具时正常运行
#        - mcp_observations 保持为空列表
class _NoopMCPRuntime:
    """
    [19] 空 MCP 运行时实现

    行为：
      - enabled = False: 标记 MCP 功能未启用
      - collect: 返回空列表，不调用任何外部工具

    使用场景：
      - 开发环境不需要外部工具
      - MCP_ENABLED=false 时
      - 没有配置 mcp_servers.json
    """

    # [20] MCP 启用标志
    #      固定为 False，表示此实现不提供任何 MCP 功能
    enabled = False

    # [21] 收集工具观察结果（空实现）
    #      参数：
    #        - query: 用户查询
    #        - retrieval_focus: 检索焦点列表（如 ["最新进展", "性能对比"]）
    #      返回：空列表 []
    #      效果：mcp_observations 字段保持为空
    def collect(self, *, query: str, retrieval_focus: list[str]) -> list[object]:
        return []


# ============================================================================
# 核心类：研究工作流
# ============================================================================
class ResearchWorkflow:
    """
    [22] 研究工作流编排器

    职责：
      - 编译 LangGraph 状态图
      - 管理工作流执行（同步/流式）
      - 提取最终答案

    工作流程（9个节点）：
      START → load_memory → planner → retrieve → evidence_gate → mcp → answer → verify → finalize → remember_memory → END

    依赖注入：
      - 通过构造函数注入所有端口（Ports）
      - 通过 evidence_policy_settings 注入无证据策略
      - 使用空对象模式处理可选依赖
      - 支持检查点持久化

    使用示例：
      workflow = ResearchWorkflow(
          planner=planner_service,
          retriever=retrieval_service,
          answerer=answer_service,
          verifier=verification_service,
          memory=memory_runtime,
          mcp_runtime=mcp_runtime,
          evidence_policy_settings=evidence_policy_settings,
          checkpointer=checkpointer_factory.build()
      )

      # 同步调用
      answer = workflow.invoke(request)

      # 流式调用
      for mode, data in workflow.stream(request):
          if mode == "token":
              print(data["text"], end="")
    """

    # [23] 构造函数：注入所有依赖
    #      使用关键字参数（keyword-only）提高可读性
    #      参数：
    #        - planner: 规划器服务（必需）
    #        - retriever: 检索器服务（必需）
    #        - answerer: 答案生成器服务（必需）
    #        - verifier: 验证器服务（必需）
    #        - memory: 记忆管理服务（可选，默认使用空对象）
    #        - mcp_runtime: MCP 运行时（可选，默认使用空对象）
    #        - evidence_policy_settings: 无证据策略配置，控制是否 MCP 兜底/拒答/低可信回答
    #        - checkpointer: LangGraph 检查点（可选，用于状态持久化）
    def __init__(
            self,
            *,
            planner: PlannerPort,
            retriever: RetrieverPort,
            answerer: AnswererPort,
            verifier: VerifierPort,
            memory: MemoryPort | None = None,
            mcp_runtime: MCPPort | None = None,
            evidence_policy_settings: EvidencePolicySettings | None = None,
            checkpointer: Any | None = None,
            query_rewriter: QueryRewriterPort | None = None,
            max_rewrites: int = 2,
            graph_query_tool: GraphQueryPort | None = None,
            answer_retry_enabled: bool = False,
    ) -> None:
        # [24] 存储必需的服务依赖
        self._planner = planner
        self._retriever = retriever
        self._answerer = answerer
        self._verifier = verifier

        # [25] 存储可选依赖（使用空对象模式）
        #      如果 memory / mcp_runtime 传入 None，则使用空实现，避免条件判断
        #      evidence_policy_settings 会被同时传给 evidence_gate 和 mcp：
        #        - evidence_gate: 判断本地证据是否足够、是否需要回答前 MCP 兜底
        #        - mcp: 获取外部证据后，用同一份配置重新计算 evidence_policy
        self._memory = memory or _NoopMemoryRuntime()
        self._mcp_runtime = mcp_runtime or _NoopMCPRuntime()
        self._evidence_policy_settings = evidence_policy_settings or EvidencePolicySettings()
        # 计划 v2 R4：纠错检索（可选）。未注入 rewriter 时保持原有线性流程，行为完全不变。
        self._query_rewriter = query_rewriter
        self._max_rewrites = max_rewrites
        # 计划 v2 R4：定量问题的知识图谱查询工具（可选；未注入时无此节点）
        self._graph_query_tool = graph_query_tool
        # Decide compatibility before compiling the graph so legacy verifiers never get
        # a dormant rewrite node they cannot safely support.
        self._answer_retry_enabled = answer_retry_enabled and supports_assessment_only(verifier)

        # [26] 编译工作流图
        #      这会创建所有节点并连接边，返回可执行的图对象
        self._graph = self._compile(checkpointer=checkpointer)

    # [27] 编译工作流图：定义节点和边
    #      这是 LangGraph 的核心配置方法
    #      参数：
    #        - checkpointer: 状态持久化工具（如 MySQLCheckpointer）
    #      返回：编译后的可执行图对象
    def _compile(self, *, checkpointer: Any | None = None):
        # [28] 创建状态图构建器
        #      指定状态类型为 ResearchGraphState
        builder = StateGraph(ResearchGraphState)

        # [29] 添加节点：将节点函数注册到图中
        #      每个节点是一个函数，接收 State，返回 State 的更新部分
        #      节点执行顺序由边（edge）决定，而非添加顺序

        # 节点1：加载长期记忆
        builder.add_node("load_memory", make_load_memory_node(self._memory))

        # 节点2：生成研究计划（LLM 调用）
        builder.add_node("planner", make_planner_node(self._planner))

        # 节点3：从向量数据库检索相关文档
        builder.add_node("retrieve", make_retrieve_node(self._retriever))

        # 节点4：判断本地证据是否足够，决定是否需要 MCP 兜底
        builder.add_node("evidence_gate", make_evidence_gate_node(self._evidence_policy_settings))

        # 节点5：回答前 MCP 兜底（节点内部按证据策略决定是否跳过）
        builder.add_node(
            "mcp",
            make_mcp_node(
                self._mcp_runtime,
                evidence_policy_settings=self._evidence_policy_settings,
            ),
        )

        # 节点6：基于本地证据和可用外部证据生成答案草稿（LLM 调用）
        builder.add_node("answer", make_answer_node(self._answerer))

        # 节点7：验证答案质量（自我反思、引用检查）
        builder.add_node("verify", make_verify_node(
            self._verifier, allow_refinement=not self._answer_retry_enabled,
            track_attempts=self._answer_retry_enabled,
        ))

        # 节点8：整合所有信息，生成最终答案
        builder.add_node("finalize", make_finalize_node())

        # 节点9：将问答对保存到长期记忆
        builder.add_node("remember_memory", make_remember_memory_node(self._memory))

        # [30] 添加边：定义节点间的执行顺序
        #      边是有向的，从源节点指向目标节点
        #      LangGraph 会按照边的顺序依次执行节点

        # 起点 → 加载记忆
        builder.add_edge(START, "load_memory")

        # 加载记忆 → 生成计划
        builder.add_edge("load_memory", "planner")

        # 生成计划 → 检索文档
        builder.add_edge("planner", "retrieve")

        # 检索文档 → 证据门控
        if self._graph_query_tool is not None:
            # 定量问题：检索后追加知识图谱查询结果，再统一进入证据门控
            builder.add_node("graph_query", make_graph_query_node(self._graph_query_tool))
            builder.add_edge("retrieve", "graph_query")
            builder.add_edge("graph_query", "evidence_gate")
        else:
            builder.add_edge("retrieve", "evidence_gate")

        # 证据门控 → 回答前 MCP 兜底（节点内部按策略决定是否跳过）
        # 计划 v2 R4：注入 query_rewriter 后，本地证据不足时先改写查询重检索（最多 max_rewrites 轮），
        # 仍不足再进入 MCP 兜底 / 拒答路径（受 CRAG 启发的纠错检索）。
        if self._query_rewriter is not None:
            builder.add_node("rewrite_query", make_rewrite_node(self._query_rewriter))
            max_rewrites = self._max_rewrites
            builder.add_conditional_edges(
                "evidence_gate",
                lambda state: "rewrite_query" if needs_rewrite(state, max_attempts=max_rewrites) else "mcp",
                {"rewrite_query": "rewrite_query", "mcp": "mcp"},
            )
            builder.add_edge("rewrite_query", "retrieve")
        else:
            builder.add_edge("evidence_gate", "mcp")

        # MCP 兜底 → 生成答案
        builder.add_edge("mcp", "answer")

        # 生成答案 → 验证质量
        builder.add_edge("answer", "verify")

        # 验证质量 → 整合结果
        if self._answer_retry_enabled:
            # The retry branch is acyclic: second verification always proceeds to finalize.
            builder.add_node("rewrite_answer", make_answer_retry_node(self._answerer))
            builder.add_node("verify_retry", make_verify_node(
                self._verifier, allow_refinement=False, track_attempts=True, phase="rewrite",
            ))
            builder.add_conditional_edges(
                "verify", lambda state: "rewrite_answer" if needs_answer_retry(state) else "finalize",
                {"rewrite_answer": "rewrite_answer", "finalize": "finalize"},
            )
            builder.add_conditional_edges(
                "rewrite_answer", lambda state: "verify_retry" if needs_retry_verification(state) else "finalize",
                {"verify_retry": "verify_retry", "finalize": "finalize"},
            )
            builder.add_edge("verify_retry", "finalize")
        else:
            builder.add_edge("verify", "finalize")

        # 整合结果 → 保存记忆
        builder.add_edge("finalize", "remember_memory")

        # 保存记忆 → 终点
        builder.add_edge("remember_memory", END)

        # [31] 编译图：将定义转换为可执行对象
        #      如果提供了 checkpointer，图会支持状态持久化
        #      返回：CompiledStateGraph 对象，可调用 invoke/stream
        return builder.compile(checkpointer=checkpointer)

    # [32] 构建初始状态：将请求转换为工作流状态
    #      这是工作流执行的起点
    #      参数：request - 前端传入的研究聊天请求
    #      返回：完整的 ResearchGraphState 字典
    def _initial_state(self, request: ResearchChatRequest) -> ResearchGraphState:
        # [33] 转换对话历史为字典格式
        #      request.history 是 Pydantic 模型列表
        #      model_dump() 将其转换为 dict，便于序列化
        history = [message.model_dump() for message in request.history]

        # [34] 将字典历史转换为 LangChain 消息对象
        #      history_to_messages 返回 list[AnyMessage]
        #      cast 告诉类型检查器这是正确的类型
        messages = cast(list[AnyMessage], history_to_messages(history))

        # [35] 将当前查询追加到消息列表
        #      这样 LLM 可以看到完整的对话上下文
        messages.append(HumanMessage(content=request.query))

        # [36] 构建初始状态字典
        #      所有字段都在 state.py 中有详细定义
        state: ResearchGraphState = {
            # 请求上下文
            "query": request.query,  # 用户查询
            "mode": request.mode,  # 运行模式
            "history": history,  # 对话历史（字典格式）
            "messages": messages,  # 对话历史（LangChain 消息格式）
            "session_id": request.session_id,  # 会话 ID
            "user_id": request.user_id,  # 用户 ID

            # 记忆相关（初始为空，由 load_memory 节点填充）
            "long_term_memories": [],  # 长期记忆列表
            "long_term_context": "",  # 记忆上下文文本

            # 工作流中间状态（初始为 None，由各节点逐步填充）
            "plan_draft": None,  # 研究计划草稿
            "retrieved_context": None,  # 检索上下文
            "answer_draft": None,  # 答案草稿
            "mcp_observations": [],  # MCP 工具观察结果
            "evidence_policy": None,  # 证据策略
            "trust_report": None,  # 信任报告
            "final_answer": None,  # 最终答案

            # 辅助追踪字段（初始为空，用于前端展示和调试）
            "task_type": "",  # 任务类型
            "plan": {},  # 研究计划（结构化）
            "result": {},  # 执行结果汇总
            "citations": [],  # 引用列表
            "traces": [],  # 执行轨迹
            "graph_rag": None,  # GraphRAG 结果
            "crag": None,  # CRAG 结果
            "self_rag": None,  # Self-RAG 反思记录
            "llm_judge": None,  # LLM Judge 评估
        }
        if self._answer_retry_enabled:
            state.update(answer_retry=None, verification_attempts=[], retry_failure=None)
        return state

    # [37] 构建调用配置：设置 LangGraph 的执行参数
    #      参数：request - 研究聊天请求
    #      返回：配置字典，传递给 graph.invoke/stream
    def _invoke_config(self, request: ResearchChatRequest) -> dict[str, object]:
        # [38] 配置线程 ID
        #      thread_id 用于隔离不同会话的状态
        #      如果 request.session_id 为空，使用 "anonymous"
        #      checkpointer 会用 thread_id 作为主键存储状态
        return {"configurable": {"thread_id": request.session_id or "anonymous"}}

    # [39] 执行工作流并返回完整状态
    #      这是内部方法，供 invoke 和外部调试使用
    #      参数：request - 研究聊天请求
    #      返回：执行完成后的完整状态字典
    def invoke_state(self, request: ResearchChatRequest) -> dict[str, Any]:
        # [40] 调用 LangGraph 的 invoke 方法
        #      这会同步执行所有节点，直到 END
        #      参数：
        #        - 初始状态：由 _initial_state 构建
        #        - 配置：包含 thread_id 等参数
        state = self._graph.invoke(
            self._initial_state(request),
            config=self._invoke_config(request),
        )

        # [41] 验证返回类型
        #      正常情况下 state 应该是 dict
        #      如果类型不对，说明工作流配置有误
        if not isinstance(state, dict):
            raise ValueError("Workflow did not produce a dict state.")

        # [42] 返回完整状态
        #      包含所有字段的最终值
        return state

    # [43] 执行工作流并返回最终答案（主要入口）
    #      这是外部调用的主要方法（见 service.py:33）
    #      参数：request - 研究聊天请求
    #      返回：ResearchAnswer 对象
    def invoke(self, request: ResearchChatRequest) -> ResearchAnswer:
        # [44] 执行工作流获取完整状态
        state = self.invoke_state(request)

        # [45] 从状态中提取最终答案
        return self.answer_from_state(state)

    # [46] 流式执行工作流（用于实时输出）
    #      这是 /chat/stream 端点的核心方法
    #      参数：request - 研究聊天请求
    #      返回：Iterator[tuple[str, Any]]，逐个产出 (模式, 数据)
    #
    #      流式模式：
    #        - "custom": 自定义事件（如 plan, token）
    #        - "values": 状态值更新
    #
    #      使用示例：
    #        for mode, data in workflow.stream(request):
    #            if mode == "custom" and data.get("event") == "token":
    #                yield data["text"]  # 实时输出 token
    def stream(self, request: ResearchChatRequest) -> Iterator[tuple[str, Any]]:
        # [47] 调用 LangGraph 的 stream 方法
        #      这会逐个节点执行，并在每个节点后产出结果
        #      参数：
        #        - 初始状态：由 _initial_state 构建
        #        - 配置：包含 thread_id 等参数
        #        - stream_mode: 指定产出模式
        #          - "custom": 节点通过 SendEvent 产出的自定义事件
        #          - "values": 每次状态更新后的完整状态
        for chunk in self._graph.stream(
                self._initial_state(request),
                config=self._invoke_config(request),
                stream_mode=["custom", "values"],
        ):
            # [48] 过滤有效数据块
            #      chunk 可能是多种类型，只处理 tuple 且长度为 2 的情况
            #      tuple 格式：(mode: str, data: Any)
            if isinstance(chunk, tuple) and len(chunk) == 2:
                # [49] 产出数据块给调用者
                #      yield 使函数成为生成器，支持惰性求值
                yield chunk

    # [50] 从状态中提取最终答案
    #      这是一个工具方法，处理不同类型的 payload
    #      参数：state - 工作流执行后的完整状态
    #      返回：ResearchAnswer 对象
    #      异常：如果 final_answer 不存在或格式错误，抛出 ValueError
    def answer_from_state(self, state: dict[str, Any]) -> ResearchAnswer:
        # [51] 获取 final_answer 字段
        payload = state.get("final_answer")

        # [52] 情况1：payload 已经是 ResearchAnswer 对象
        #      直接返回，无需转换
        if isinstance(payload, ResearchAnswer):
            return payload

        # [53] 情况2：payload 是字典（序列化格式）
        #      使用 Pydantic 的 model_validate 反序列化
        if isinstance(payload, dict):
            return ResearchAnswer.model_validate(payload)

        # [54] 情况3：payload 不存在或格式错误
        #      这通常意味着工作流执行失败或节点未正确设置 final_answer
        raise ValueError("Workflow did not produce a final_answer.")
