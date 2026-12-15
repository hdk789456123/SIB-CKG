"""
研究工作流的契约层（Contracts Layer）。

本模块是研究聊天工作流（Research Workflow）的核心契约定义文件，包含：
1. 数据传输对象（DTO）：在工作流各节点之间传递的中间状态结构化表示
2. 端口协议（Port Protocols）：定义各服务的接口规范，实现依赖倒置
3. 追踪辅助函数：用于构建和管理工作流执行追踪记录

工作流节点执行顺序：
  START → load_memory → planner → retrieve → evidence_gate → mcp → answer → verify → finalize → remember_memory → END

设计原则：
  - 所有 DTO 使用 @dataclass(slots=True) 以获得更好的内存效率和访问速度
  - 端口定义使用 typing.Protocol 实现结构化子类型（鸭子类型的静态检查版本）
  - 端口方法全部使用 keyword-only 参数（*）强制命名调用，提高可读性
"""
from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from langchain_core.documents import Document

from backend.domain.chat import ResearchAnswer, TaskType
from backend.domain.citation import Citation
from backend.domain.trust import ClaimVerdict, TrustReport

# ============================================================================
# 研究计划草稿 - 规划阶段的输出
# ============================================================================

class ResearchPlanDraft(Protocol):
    """
    研究计划草稿的结构化协议。

    由 Planner 节点生成，描述 LLM 对用户查询的执行计划。
    作为 Protocol 定义，任何具有相同属性的类都满足此接口（结构化子类型）。

    属性:
        task_type: 任务类型枚举，取值为 fact_qa / comparison / summary / report，
                   决定后续节点的执行策略和输出格式。
        sub_tasks: 子任务列表，将复杂查询拆解为多个可独立检索的子问题。
                   例如 ["查询 LFP 正极材料的比容量", "对比 NCM 和 LFP 的循环寿命"]。
        retrieval_focus: 检索焦点列表，指导检索模块应关注的数据来源类型。
                         例如 ["local", "web", "external"]，其中 "web"/"external"/"mcp"
                         会触发 MCP 外部工具调用。
        expected_output_format: 期望的输出格式标识，如 "answer"、"comparison"、"summary" 等，
                                影响 Answerer 的 prompt 模板选择。
        entities: 从查询中抽取的关键实体列表（如材料名称、电池型号等），
                  用于图谱检索（GraphRAG）和向量检索的关键词扩展。
    """
    task_type: TaskType
    sub_tasks: list[str]
    retrieval_focus: list[str]
    expected_output_format: str
    entities: list[str]


# ============================================================================
# 追踪（Trace）辅助函数 - 记录工作流执行过程
# ============================================================================

def trace_payload(name: str, detail: str, status: str = "completed") -> dict[str, str]:
    """
    构建单条追踪记录。

    追踪记录用于记录工作流每个节点的执行情况，最终会传递给前端展示执行进度。

    参数:
        name:   节点/步骤名称，如 "planner"、"retrieve"、"verify" 等。
        detail: 执行详情描述，如 "task_type=fact_qa, focus=local,web"。
        status: 执行状态，默认为 "completed"，也可为 "running"、"failed" 等。

    返回:
        标准化的追踪字典，格式为 {"name": ..., "detail": ..., "status": ...}。
    """
    return {"name": name, "detail": detail, "status": status}


def normalize_trace_payloads(items: Sequence[object] | None) -> list[dict[str, str]]:
    """
    将异构的追踪数据统一为标准格式。

    工作流状态中的 traces 字段可能包含字典、None 等多种类型，
    本函数将其统一过滤并转换为标准的 trace_payload 字典列表。

    参数:
        items: 原始追踪记录序列，可能为 None 或包含字典的列表。
               非字典类型的元素会被静默忽略。

    返回:
        标准化后的追踪记录列表。
    """
    normalized: list[dict[str, str]] = []
    for item in items or []:
        if isinstance(item, dict):
            normalized.append(
                trace_payload(
                    str(item.get("name", "")),
                    str(item.get("detail", "")),
                    str(item.get("status", "completed")),
                )
            )
    return normalized


def append_trace(
    existing: Sequence[object] | None,
    *,
    name: str,
    detail: str,
    status: str = "completed",
) -> list[dict[str, str]]:
    """
    在已有追踪记录列表末尾追加一条新记录。

    每个工作流节点执行完毕后调用此函数，将自身的执行信息追加到 traces 中，
    实现执行链路的完整记录。

    参数:
        existing: 现有的追踪记录（来自 state["traces"]），可能为 None。
        name:     当前节点名称。
        detail:   当前节点的执行详情。
        status:   执行状态，默认 "completed"。

    返回:
        包含所有历史追踪 + 新追踪的完整列表。

    示例:
        >>> append_trace(None, name="planner", detail="task_type=fact_qa")
        [{"name": "planner", "detail": "task_type=fact_qa", "status": "completed"}]
    """
    return [*normalize_trace_payloads(existing), trace_payload(name, detail, status)]


def plan_payload_from_draft(plan: ResearchPlanDraft) -> dict[str, Any]:
    """
    将研究计划草稿转换为可序列化的字典，用于流式事件推送。

    在 Planner 节点中，通过 LangGraph 的 StreamWriter 将计划信息
    以 {"event": "plan", "data": ...} 的格式推送给前端。

    参数:
        plan: 研究计划草稿对象，需满足 ResearchPlanDraft 协议。

    返回:
        可 JSON 序列化的字典，包含 task_type（字符串值）、sub_tasks、
        retrieval_focus、expected_output_format 和 entities。
    """
    return {
        "task_type": plan.task_type.value,
        "sub_tasks": list(plan.sub_tasks),
        "retrieval_focus": list(plan.retrieval_focus),
        "expected_output_format": plan.expected_output_format,
        "entities": list(plan.entities),
    }


# ============================================================================
# 检索上下文 - 检索阶段的输出
# ============================================================================

@dataclass(slots=True)
class RetrievedContext:
    """
    检索上下文，封装从各个检索通道获取的所有上下文信息。

    由 Retrieve 节点生成，传递给 Answerer 和 Verifier 使用。
    整合了向量检索、图谱检索（GraphRAG）、结构化数据提取等多种检索来源的结果。

    属性:
        documents: 检索到的 LangChain Document 列表，是主要的检索结果。
                   每个 Document 包含 page_content（文本内容）和 metadata（元数据）。
        retrieved_by_tool: 按检索工具分组的文档映射。
                           key 为工具名（如 "vector_search"、"graph_rag"），
                           value 为该工具检索到的文档列表。
                           用于在答案中标注来源和进行证据溯源。
        extracted_records: 从结构化数据源（如数据库、表格）提取的记录列表。
                           每条记录为一个字典，包含结构化的键值对数据。
        citations: 引用信息列表，记录每条检索结果的来源（文件名、页码、章节等），
                   最终会嵌入到 ResearchAnswer 中供前端展示。
        graph_rag: 图谱增强检索（GraphRAG）的上下文信息。
                   包含实体、社区摘要和图上下文等，用于增强 LLM 对领域关系的理解。
                   为 None 表示未执行图谱检索。
    """
    documents: list[Document] = field(default_factory=list)
    retrieved_by_tool: dict[str, list[Document]] = field(default_factory=dict)
    extracted_records: list[dict[str, Any]] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    graph_rag: GraphRAGContext | None = None


# ============================================================================
# 图谱增强检索（GraphRAG）上下文
# ============================================================================

@dataclass(slots=True)
class GraphRAGContext:
    """
    图谱增强检索上下文，封装从知识图谱中检索到的结构化信息。

    GraphRAG 通过知识图谱的实体关系和社区结构来增强检索质量，
    特别适用于需要理解实体间关系的复杂查询（如材料对比、工艺参数关联等）。

    属性:
        entities: 从知识图谱中检索到的相关实体名称列表。
                  例如 ["LiFePO4", "磷酸铁锂", "橄榄石结构"]。
        community_summaries: 社区摘要列表，每个摘要描述一个实体社区的语义概要。
                            社区检测算法（如 Leiden）将图谱聚类后生成的摘要，
                            帮助 LLM 理解实体之间的宏观关系。
        graph_context: 图谱上下文的完整文本表示，包含实体关系路径和属性信息，
                       可直接拼入 LLM prompt 中作为背景知识。
        evidence_documents: 原始图谱证据及其溯源元数据；不把社区摘要自动视为论文引用。
    """
    entities: list[str] = field(default_factory=list)
    community_summaries: list[str] = field(default_factory=list)
    graph_context: str = ""
    evidence_documents: list[Document] = field(default_factory=list, compare=False, repr=False)

    def is_empty(self) -> bool:
        """
        判断图谱上下文是否为空（无有效信息）。

        检查逻辑：entities 和 community_summaries 中至少有一个非空字符串元素，
        或者 graph_context 去除空白后非空，否则视为空。

        用途:
            在 Finalize 节点中判断是否需要将 graph_rag 信息包含在最终答案中。
        """
        has_entities = any(isinstance(value, str) and value.strip() for value in self.entities)
        has_summaries = any(isinstance(value, str) and value.strip() for value in self.community_summaries)
        has_evidence = any(document.page_content.strip() for document in self.evidence_documents)
        return not (has_entities or has_summaries or self.graph_context.strip() or has_evidence)

    def to_payload(self) -> dict[str, Any]:
        """
        转换为可序列化的字典，用于嵌入到 ResearchAnswer 或前端事件中。

        返回:
            包含 entities、community_summaries 和 graph_context 的字典。
        """
        payload: dict[str, Any] = {
            "entities": list(self.entities),
            "community_summaries": list(self.community_summaries),
            "graph_context": self.graph_context,
        }
        if self.evidence_documents:
            payload["evidence_documents"] = [
                {"page_content": document.page_content, "metadata": dict(document.metadata)}
                for document in self.evidence_documents
            ]
        return payload


# ============================================================================
# 答案草稿 - 生成阶段的输出
# ============================================================================

@dataclass(slots=True)
class AnswerDraft:
    """
    答案草稿，封装 LLM 生成的原始答案（验证前）。

    由 Answerer 节点生成，后续会经过 Verifier 节点进行可信度验证和可能的修订。

    属性:
        text: LLM 生成的答案原文（纯文本或 Markdown 格式）。
              这是最终展示给用户的主要回答内容。
        result: 结构化的结果字典，根据 task_type 不同包含不同的 key。
                例如 fact_qa 可能包含 {"answer": "..."}，
                comparison 可能包含 {"comparison": "...", "table": [...]}，
                summary 可能包含 {"summary": "..."}。
    """
    text: str
    result: dict[str, Any]


# ============================================================================
# 修正性 RAG（Corrective RAG）上下文
# ============================================================================

@dataclass(slots=True)
class CRAGContext:
    """
    修正性 RAG（Corrective RAG）上下文，记录 CRAG 验证器的决策结果。

    CRAG 是一种自适应检索增强策略：先评估初始检索文档的质量，
    如果文档质量不足（如相关性低、覆盖度不够），则触发补充检索或外部搜索。

    属性:
        decision: CRAG 的决策结果字符串。
                  常见取值：
                  - "correct"：原始检索文档质量足够，无需修正
                  - "refine"：需要精炼/补充检索
                  - "external"：需要调用外部数据源（如 MCP/Web）
        refined_docs_count: 经过精炼后新增/保留的文档数量。
                            为 0 表示未执行精炼或精炼无结果。
    """
    decision: str = ""
    refined_docs_count: int = 0

    def is_empty(self) -> bool:
        """判断 CRAG 上下文是否为空（未执行 CRAG 或无决策结果）。"""
        return not self.decision.strip()

    def to_payload(self) -> dict[str, Any]:
        """
        转换为可序列化的字典，用于嵌入到 ResearchAnswer 中。

        返回:
            包含 decision 和 refined_docs_count 的字典。
        """
        return {
            "decision": self.decision,
            "refined_docs_count": self.refined_docs_count,
        }


# ============================================================================
# Self-RAG 反思结果
# ============================================================================

@dataclass(slots=True)
class SelfRAGReflection:
    """
    Self-RAG 反思结果，记录对答案中每个声明（claim）的自我审查。

    Self-RAG 是一种让 LLM 对自身生成内容进行自我反思和修正的机制：
    对答案中的每个事实性声明，检查是否有检索证据支持，
    并决定是否保留、修改或删除该声明。

    属性:
        claim: 答案中的具体声明文本。
               例如 "LFP 正极材料的理论比容量为 170 mAh/g"。
        is_supported: 该声明是否有检索到的证据支持。
                      True 表示至少有一条检索文档能佐证该声明。
        reasoning: 判断理由，解释为何认为该声明有/无证据支持。
                   例如 "文档 [3] 第 2 节明确提到了 170 mAh/g 的理论容量"。
        action: 对该声明的处理动作。
                常见取值：
                - "keep"：保留该声明（有充分证据支持）
                - "revise"：修改该声明（部分支持但需要修正措辞）
                - "remove"：删除该声明（无证据支持且无法验证）
    """
    claim: str
    is_supported: bool
    reasoning: str = ""
    action: str = "keep"

    def to_payload(self) -> dict[str, Any]:
        """
        转换为可序列化的字典，用于嵌入到 ResearchAnswer 中。

        返回:
            包含 claim、is_supported、reasoning 和 action 的字典。
        """
        return {
            "claim": self.claim,
            "is_supported": self.is_supported,
            "reasoning": self.reasoning,
            "action": self.action,
        }


# ============================================================================
# 验证结果 - 验证阶段的输出
# ============================================================================

@dataclass(slots=True)
class VerificationOutcome:
    """
    验证结果，封装 Verifier 节点对答案进行多维度验证后的全部输出。

    Verifier 会综合使用多种验证策略对答案进行审查：
    1. TrustReport：基于证据覆盖度和来源可信度的整体可信度评估
    2. CRAG：修正性 RAG，判断检索文档质量并可能触发补充检索
    3. Self-RAG：逐声明自我反思，检查每个事实是否有证据支持
    4. LLM-Judge：使用独立的 LLM 作为评审，对关键声明进行裁决

    属性:
        trust_report: 可信度报告，包含答案是否被证据支持、证据重叠度、
                      唯一来源数、置信度评分和逐声明裁决结果。
                      为 None 表示未执行信任评估。
        revised_answer: 修订后的答案草稿。
                        如果验证过程中发现需要修改答案（如删除无证据支持的声明），
                        则此处包含修订后的版本；为 None 表示答案未被修改。
        refined_retrieved: 精炼后的检索上下文。
                           如果 CRAG 触发了补充检索，则此处包含新的检索结果；
                           为 None 表示未执行检索精炼。
        crag: 修正性 RAG 的上下文信息，记录 CRAG 的决策和精炼结果。
              为 None 表示未执行 CRAG 验证。
        self_rag: Self-RAG 反思结果列表，每个元素对应答案中的一个声明。
                  空列表表示未执行 Self-RAG 验证。
        llm_judge: LLM 评审裁决列表，每个 ClaimVerdict 包含声明文本、
                   裁决结果（如 "supported"/"unsupported"）和推理过程。
                   空列表表示未执行 LLM-Judge 评审。
    """
    trust_report: TrustReport | None = None
    revised_answer: AnswerDraft | None = None
    refined_retrieved: RetrievedContext | None = None
    crag: CRAGContext | None = None
    self_rag: list[SelfRAGReflection] = field(default_factory=list)
    llm_judge: list[ClaimVerdict] = field(default_factory=list)


# ============================================================================
# 长期记忆上下文 - 记忆加载阶段的输出
# ============================================================================

@dataclass(slots=True)
class LoadedMemoryContext:
    """
    长期记忆上下文，封装从记忆系统加载的用户历史交互信息。

    由 load_memory 节点在流程开始时加载，用于为 LLM 提供用户的
    历史偏好、之前的对话摘要等长期记忆信息，实现个性化回答。

    属性:
        memories: 记忆条目列表，每条记忆为一个字典，通常包含：
                  - "content": 记忆内容文本
                  - "timestamp": 记忆创建时间
                  - "source": 记忆来源（如 "conversation_summary"）
                  用于在 Finalize 节点中展示或进一步处理。
        prompt_text: 格式化后的记忆提示文本，可直接拼入 LLM 的 system prompt 中。
                     例如 "用户之前询问过 LFP 材料的电化学性能，偏好详细的数据对比..."。
                     空字符串表示无可用记忆。
    """
    memories: list[dict[str, object]] = field(default_factory=list)
    prompt_text: str = ""


# ============================================================================
# 端口协议（Port Protocols）- 服务接口定义
# ============================================================================
# 以下 Protocol 类定义了工作流各节点的依赖接口（端口），
# 遵循六边形架构（Hexagonal Architecture）/ 端口-适配器模式。
# 工作流节点仅依赖这些抽象端口，具体实现（适配器）在 infrastructure 层提供，
# 实现了业务逻辑与基础设施的解耦，便于测试和替换。
# ============================================================================

class PlannerPort(Protocol):
    """
    规划器端口，定义将用户查询分解为结构化研究计划的能力。

    实现示例: LLMPlanner（使用大语言模型分析查询意图并生成执行计划）。
    调用节点: planner 节点。
    """
    def plan(self, *, query: str, messages: list[Any]) -> ResearchPlanDraft:
        """
        根据用户查询和对话历史生成研究计划。

        参数:
            query: 用户的原始查询文本。
            messages: LangChain 消息列表，包含历史对话上下文，
                      用于理解多轮对话中的指代和上下文依赖。

        返回:
            满足 ResearchPlanDraft 协议的计划对象。
        """
        ...


class RetrieverPort(Protocol):
    """
    检索器端口，定义根据研究计划检索相关文档的能力。

    实现示例: VectorStoreRetriever（基于向量数据库的语义检索）、
              HybridRetriever（混合关键词 + 语义检索）。
    调用节点: retrieve 节点。
    """
    def retrieve(
        self,
        *,
        query: str,
        plan: ResearchPlanDraft,
        mode: str | None = None,
    ) -> RetrievedContext:
        """
        根据查询和计划执行多通道检索。

        参数:
            query: 用户查询文本，用于向量相似度匹配。
            plan:  研究计划草稿，提供 entities（实体列表）和 retrieval_focus（检索焦点），
                   指导检索策略和范围。
            mode:  检索模式（可选），如 "default"、"aggressive" 等，
                   控制检索的召回量和精度权衡。

        返回:
            封装了所有检索结果的 RetrievedContext 对象。
        """
        ...


class AnswererPort(Protocol):
    """
    回答器端口，定义基于检索上下文生成答案的能力。

    实现示例: LLMAnswerer（使用大语言模型 + RAG prompt 生成带引用的答案）。
    调用节点: answer 节点。
    """
    def answer(
        self,
        *,
        query: str,
        plan: ResearchPlanDraft,
        retrieved: RetrievedContext,
        messages: list[Any],
        memory_context: str = "",
        evidence_policy: dict[str, Any] | None = None,
        mcp_observations: list[dict[str, Any]] | None = None,
        on_token: Callable[[str], None] | None = None,
    ) -> AnswerDraft:
        """
        基于检索上下文和用户查询生成答案。

        参数:
            query: 用户查询文本。
            plan:  研究计划草稿，提供 task_type 和 expected_output_format 等信息。
            retrieved: 检索上下文，包含文档、引用和图谱信息，作为答案的事实依据。
            messages: 对话历史消息列表，用于保持上下文连贯性。
            memory_context: 长期记忆提示文本（可选），来自 LoadedMemoryContext.prompt_text，
                            注入到 prompt 中实现个性化回答。
            evidence_policy: 证据策略配置（可选），由 evidence_gate 节点生成，
                             控制答案生成时的证据约束（如是否允许无证据回答）。
            mcp_observations: MCP 外部工具观测结果列表（可选），
                              来自外部数据源的补充信息。
            on_token: 流式输出回调函数（可选），每生成一个 token 时调用，
                      用于向前端实时推送生成进度。

        返回:
            包含答案原文和结构化结果的 AnswerDraft 对象。
        """
        ...


class VerifierPort(Protocol):
    """
    验证器端口，定义对生成答案进行多维度可信度验证的能力。

    实现示例: CompositeVerifier（组合 TrustEvaluator + CRAGVerifier + SelfRAGVerifier）。
    调用节点: verify 节点。
    """
    def verify(
        self,
        *,
        query: str,
        answer: AnswerDraft,
        retrieved: RetrievedContext,
        plan: ResearchPlanDraft,
        mode: str | None = None,
        mcp_observations: list[dict[str, Any]] | None = None,
        allow_refinement: bool = True,
    ) -> VerificationOutcome:
        """
        对答案进行多维度验证，评估可信度并可能修订答案。

        参数:
            query: 用户查询文本，用于评估答案的相关性。
            answer: 待验证的答案草稿。
            retrieved: 检索上下文，作为验证的证据基础。
            plan:  研究计划草稿，提供 task_type 等信息指导验证策略。
            mode:  验证模式（可选），控制验证的严格程度。
            mcp_observations: MCP 外部工具观测结果（可选），
                              可作为额外的验证证据来源。
            allow_refinement: False 时仅评估当前答案及证据，不重检索或调用 Self-RAG 改写。

        返回:
            包含信任报告、可能的修订答案、CRAG/Self-RAG/LLM-Judge 结果的
            VerificationOutcome 对象。
        """
        ...


class MCPPort(Protocol):
    """
    MCP（Model Context Protocol）端口，定义从外部工具/数据源收集信息的能力。

    MCP 是一种标准化的外部工具调用协议，用于连接 LLM 与外部数据源
    （如 Web 搜索、API 调用、数据库查询等）。

    实现示例: MCPRuntime（通过 MCP 服务器调用注册的外部工具）。
    调用节点: mcp 节点（仅在 retrieval_focus 包含 "web"/"external"/"mcp" 时触发）。
    """
    def collect(self, *, query: str, retrieval_focus: list[str]) -> Sequence[object]:
        """
        从外部工具收集与查询相关的观测数据。

        参数:
            query: 用户查询文本，用于构造外部搜索请求。
            retrieval_focus: 检索焦点列表，用于筛选应调用哪些外部工具。

        返回:
            观测结果序列，每个元素可以是字典、Pydantic 模型或具有
            to_payload() 方法的对象，在 mcp 节点中会被统一归一化。
        """
        ...


class MemoryPort(Protocol):
    """
    记忆端口，定义用户长期记忆的加载和持久化能力。

    长期记忆系统用于跨会话保存用户的交互历史和偏好，
    使系统能够在后续对话中提供个性化的回答。

    实现示例: LangGraphMemory（基于 LangGraph 的记忆管理服务）。
    调用节点: load_memory 节点（加载）和 remember_memory 节点（保存）。
    """
    def load_for_prompt(self, *, user_id: str) -> LoadedMemoryContext:
        """
        加载指定用户的长期记忆，用于构建 prompt 上下文。

        参数:
            user_id: 用户唯一标识符。

        返回:
            包含记忆条目列表和格式化提示文本的 LoadedMemoryContext 对象。
        """
        ...

    def remember_answer(
        self,
        *,
        user_id: str,
        query: str,
        answer: ResearchAnswer,
        trust_report: TrustReport | None,
    ) -> None:
        """
        将本次问答结果持久化到长期记忆中。

        在 finalize 节点之后调用，保存用户的查询和系统的回答，
        供后续对话的 load_for_prompt 使用。

        参数:
            user_id: 用户唯一标识符。
            query: 用户的查询文本。
            answer: 最终的研究答案对象，包含完整的回答、引用和追踪信息。
            trust_report: 可信度报告（可选），记录答案的可信度评估结果，
                          可用于记忆的优先级排序和检索权重调整。
        """
        ...
