# ============================================================================
# 模块：backend/workflows/research/state.py
# 职责：定义研究工作流的状态模型（State Schema）
# 功能：
#   1. 继承 LangGraph 的 MessagesState，支持消息历史管理
#   2. 定义研究过程中的所有状态字段
#   3. 作为工作流节点之间传递数据的契约
#
# LangGraph State 概念：
#   - State 是工作流的"内存"，在所有节点间共享
#   - 每个节点可以读取和修改 State
#   - State 的结构决定了工作流的数据流
#   - 类似 Redux Store 或 React State
# ============================================================================

# [1] 类型注解导入：确保 Python 3.7+ 的向前兼容性
from __future__ import annotations

# [2] 任意类型注解：用于灵活的数据结构
#     常见用途：dict[str, Any] 表示键为字符串、值为任意类型的字典
from typing import Any

# [3] 导入 LangGraph 的消息状态基类
#     MessagesState 提供了 messages 字段的默认实现
#     messages: list[AnyMessage] - 存储对话历史（HumanMessage、AIMessage 等）
#     这是 LangGraph 内置的状态类，专为聊天应用优化
from langgraph.graph import MessagesState

# [4] 导入领域层的研究答案模型
#     ResearchAnswer 包含最终生成的答案、引用、信任报告等
from backend.domain.chat import ResearchAnswer

# [5] 导入工作流契约层的数据传输对象（DTO）
#     这些是中间状态的结构化表示，用于节点间传递数据
from backend.workflows.research.contracts import (
    AnswerDraft,  # 答案草稿（生成后、验证前）
    ResearchPlanDraft,  # 研究计划草稿（LLM 生成的执行计划）
    RetrievedContext,  # 检索上下文（从向量数据库检索的文档）
)


# ============================================================================
# 核心类：研究工作流状态
# ============================================================================
class ResearchGraphState(MessagesState):
    """
    [6] 研究工作流的状态定义

    继承关系：
      ResearchGraphState → MessagesState → TypedDict

    设计理念：
      - 使用 TypedDict 提供类型安全
      - 继承 MessagesState 获得消息管理能力
      - 所有字段在工作流执行过程中可被节点读写

    工作流程中的状态流转：
      START → load_memory → planner → retrieve → evidence_gate → mcp → answer → verify → finalize → remember_memory → END
                ↓              ↓         ↓          ↓             ↓       ↓       ↓       ↓          ↓
              加载记忆       生成计划   检索文档   证据门控       MCP    生成答案  验证    整合      保存记忆

    使用示例：
      state: ResearchGraphState = {
          "query": "钠离子电池正极材料有哪些？",
          "messages": [HumanMessage(content="...")],
          "plan_draft": {...},
          "retrieved_context": {...},
          "final_answer": ResearchAnswer(...),
          ...
      }
    """

    # ==========================================================================
    # 第一组：请求上下文（Request Context）
    # 这些字段在 workfow 启动时初始化，贯穿整个执行过程
    # ==========================================================================

    # [7] 用户查询字符串
    #     来源：前端传入的 ChatRequest.query
    #     用途：所有节点的核心输入，用于规划、检索、生成
    #     示例："钠离子电池正极材料有哪些？"
    query: str

    # [8] 运行模式（可选）
    #     可能的值：
    #       - "fast": 快速模式（跳过某些验证步骤）
    #       - "thorough": 详细模式（执行完整流程）
    #       - None: 使用默认模式
    #     用途：控制工作流的执行深度
    mode: str | None

    # [9] 对话历史（原始格式）
    #     结构：list[dict[str, str]]
    #     示例：[
    #       {"role": "user", "content": "什么是钠离子电池？"},
    #       {"role": "assistant", "content": "钠离子电池是一种..."}
    #     ]
    #     用途：保持多轮对话的上下文连续性
    history: list[dict[str, str]]

    # [10] 会话 ID
    #      来源：前端传入或自动生成
    #      用途：
    #        - LangGraph Checkpointer 用它来隔离不同会话的状态
    #        - MySQL 中长期记忆的关联键
    #      示例："session_abc123" 或 "anonymous"
    session_id: str

    # [11] 用户 ID
    #      来源：认证中间件或匿名标识
    #      用途：
    #        - 长期记忆的归属标识
    #        - 个性化推荐的基础
    #      示例："user_xyz789" 或 "anonymous"
    user_id: str

    # [12] 长期记忆列表
    #      结构：list[dict[str, object]]
    #      内容：从 MySQL 加载的历史对话摘要、用户偏好等
    #      示例：[
    #        {"topic": "钠离子电池", "summary": "用户对正极材料感兴趣", "timestamp": "..."}
    #      ]
    #      用途：为当前对话提供历史背景
    long_term_memories: list[dict[str, object]]

    # [13] 长期记忆上下文（文本格式）
    #      来源：将 long_term_memories 转换为 LLM 可读的文本
    #      示例："用户在之前询问过钠离子电池的基本原理..."
    #      用途：拼接到 prompt 中，让 LLM 了解用户背景
    long_term_context: str

    # ==========================================================================
    # 第二组：工作流中间状态（Workflow Intermediate States）
    # 这些字段在工作流执行过程中逐步填充，代表各阶段的产出
    # ==========================================================================

    # [14] 研究计划草稿
    #      类型：ResearchPlanDraft（Pydantic 模型）
    #      来源：planner 节点调用 LLM 生成
    #      内容：任务分解、执行步骤、关注点
    #      示例：{
    #        "task_type": "factual",
    #        "steps": ["检索分类", "检索性能", "总结主流材料"],
    #        "focus_areas": ["层状氧化物", "聚阴离子化合物"]
    #      }
    #      用途：指导后续的检索和生成策略
    plan_draft: ResearchPlanDraft | None

    # [15] 检索上下文
    #      类型：RetrievedContext（Pydantic 模型）
    #      来源：retrieve 节点从向量数据库检索
    #      内容：相关文档、片段、元数据
    #      示例：{
    #        "documents": [
    #          {"content": "层状氧化物具有高比容量...", "source": "paper_001.pdf", "score": 0.92},
    #          ...
    #        ],
    #        "total_count": 4,
    #        "mode": "hybrid"
    #      }
    #      用途：为答案生成提供事实依据
    retrieved_context: RetrievedContext | None

    # [16] 答案草稿
    #      类型：AnswerDraft（Pydantic 模型）
    #      来源：answer 节点基于检索结果生成
    #      内容：初步生成的答案（未经过验证）
    #      示例：{
    #        "content": "钠离子电池正极材料主要包括...",
    #        "raw_citations": [...],
    #        "generation_model": "gpt-4.1-mini"
    #      }
    #      用途：传递给 verify 节点进行质量检查
    answer_draft: AnswerDraft | None

    # [17] MCP 观察结果列表
    #      结构：list[dict[str, Any]]
    #      来源：mcp 节点调用外部工具（如搜索引擎、计算器等）
    #      内容：工具执行的输出、错误信息
    #      示例：[
    #        {"tool": "web_search", "query": "最新钠离子电池进展", "result": "..."},
    #        {"tool": "calculator", "expression": "0.85 * 100", "result": "85"}
    #      ]
    #      用途：补充检索未能覆盖的实时信息
    mcp_observations: list[dict[str, Any]]

    # [18] 证据策略
    #      结构：dict[str, Any] | None
    #      来源：evidence_gate / mcp 节点
    #      内容：本地证据是否足够、是否需要 MCP、是否允许 LLM 回答
    #      用途：在 answer 节点前控制“有证据才答”的硬保护
    evidence_policy: dict[str, Any] | None

    # [18b] 纠错检索（计划 v2 R4）：证据不足时改写后的检索查询及历史
    #       retrieval_query 为空时 retrieve 使用原始 query；rewritten_queries 限制改写轮数
    retrieval_query: str | None
    rewritten_queries: list[str]

    # R4 单次答案重写的计数和逐轮裁决；与检索查询改写相互独立。
    answer_retry: dict[str, Any] | None
    verification_attempts: list[dict[str, Any]]
    retry_failure: dict[str, Any] | None

    # [19] 信任报告
    #      结构：dict[str, Any]
    #      来源：verify 节点对答案进行质量评估
    #      内容：置信度分数、引用质量、幻觉风险等
    #      示例：{
    #        "confidence_score": 0.85,
    #        "citation_quality": "high",
    #        "hallucination_risk": "low",
    #        "verification_details": [...]
    #      }
    #      用途：帮助前端展示答案的可信度
    trust_report: dict[str, Any] | None

    # [19] 最终答案
    #      类型：ResearchAnswer（Pydantic 模型）
    #      来源：finalize 节点整合所有信息后生成
    #      内容：经过验证、格式化、带引用的完整答案
    #      示例：ResearchAnswer(
    #        content="钠离子电池正极材料主要包括...",
    #        citations=[{"source": "paper_001.pdf", "page": 5}],
    #        trust_report={"confidence_score": 0.85},
    #        traces=[...]
    #      )
    #      用途：返回给前端的最终结果
    final_answer: ResearchAnswer | None

    # ==========================================================================
    # 第三组：辅助追踪字段（Auxiliary Tracking Fields）
    # 这些字段用于调试、分析和前端展示，不影响核心逻辑
    # ==========================================================================

    # [20] 任务类型
    #      可能的值：
    #        - "factual": 事实性问题（如"什么是 X？"）
    #        - "analytical": 分析性问题（如"比较 X 和 Y"）
    #        - "creative": 创造性问题（如"设计一个方案"）
    #      来源：planner 节点分类
    #      用途：前端根据类型展示不同的 UI（如图表、对比表格）
    task_type: str

    # [21] 研究计划（结构化）
    #      结构：dict[str, Any]
    #      来源：plan_draft 的序列化版本
    #      内容：完整的计划树、子任务、依赖关系
    #      用途：前端展示研究进度条、步骤分解
    plan: dict[str, Any]

    # [22] 执行结果汇总
    #      结构：dict[str, Any]
    #      来源：各节点执行结果的聚合
    #      内容：成功/失败状态、耗时统计、关键指标
    #      示例：{
    #        "status": "success",
    #        "duration_seconds": 5.2,
    #        "nodes_executed": ["planner", "retrieve", "answer", "verify"],
    #        "documents_retrieved": 4
    #      }
    #      用途：性能监控和问题诊断
    result: dict[str, Any]

    # [23] 引用列表
    #      结构：list[dict[str, Any]]
    #      来源：从 retrieved_context 和 answer_draft 提取
    #      内容：所有引用的文献、页码、URL
    #      示例：[
    #        {"source": "paper_001.pdf", "page": 5, "text": "..."},
    #        {"source": "https://example.com", "title": "..."}
    #      ]
    #      用途：前端展示参考文献列表，支持点击跳转
    citations: list[dict[str, Any]]

    # [24] 执行轨迹
    #      结构：list[dict[str, Any]]
    #      来源：每个节点执行时记录的时间戳、输入、输出
    #      内容：完整的执行日志
    #      示例：[
    #        {"node": "planner", "start": 1234567890.1, "end": 1234567891.2, "input": {...}},
    #        {"node": "retrieve", "start": 1234567891.3, "end": 1234567892.5, "output": {...}}
    #      ]
    #      用途：LangSmith 追踪、性能分析、问题排查
    traces: list[dict[str, Any]]

    # [25] GraphRAG 结果（可选）
    #      结构：dict[str, Any]
    #      来源：如果启用图检索，从知识图谱提取的社区信息
    #      内容：相关节点、边、社区摘要
    #      示例：{
    #        "communities": [{"id": 1, "summary": "层状氧化物相关材料群"}],
    #        "relevant_nodes": ["node_123", "node_456"]
    #      }
    #      用途：增强检索的语义理解能力
    graph_rag: dict[str, Any] | None

    # [26] CRAG 结果（可选）
    #      结构：dict[str, Any]
    #      来源：Corrective RAG 执行结果
    #      内容：相关性判断、纠正操作、重新检索结果
    #      示例：{
    #        "relevance_score": 0.75,
    #        "action": "correct",  # correct / keep / discard
    #        "corrected_documents": [...]
    #      }
    #      用途：提高检索质量，过滤不相关文档
    crag: dict[str, Any] | None

    # [27] Self-RAG 反思记录（可选）
    #      结构：list[dict[str, Any]]
    #      来源：Self-RAG 多轮反思过程
    #      内容：每轮的自我评估、改进建议、修正后的答案
    #      示例：[
    #        {
    #          "round": 1,
    #          "self_evaluation": "答案缺少引用",
    #          "improvement": "添加更多文献支持",
    #          "revised_answer": "..."
    #        }
    #      ]
    #      用途：展示 AI 的自我修正过程，提高透明度
    self_rag: list[dict[str, Any]] | None

    # [28] LLM Judge 评估结果（可选）
    #      结构：list[dict[str, Any]]
    #      来源：使用 LLM 作为裁判对答案进行评估
    #      内容：多个维度的评分、评语
    #      示例：[
    #        {
    #          "judge_model": "gpt-4.1-mini",
    #          "criteria": "accuracy",
    #          "score": 0.9,
    #          "comment": "答案准确，有充分引用"
    #        }
    #      ]
    #      用途：自动化质量评估，替代人工审核
    llm_judge: list[dict[str, Any]] | None
