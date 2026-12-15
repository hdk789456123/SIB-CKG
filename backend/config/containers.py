# 1. 导入类型注解支持，确保向前兼容性
from __future__ import annotations

# 2. 导入日志模块，用于记录容器初始化和错误信息
import logging

# 3. 导入 cached_property 装饰器，实现属性的懒加载和缓存
from functools import cached_property

# 4-12. 导入应用层服务（Application Layer Services）
# 这些是业务逻辑的核心服务，协调领域层和基础设施层
from backend.application.eval.service import EvalService
from backend.application.export.service import ExportService
from backend.application.graph.service import GraphService
from backend.application.image_search.service import ImageSearchService
from backend.application.memory.service import MemoryService
from backend.application.research_chat.service import ResearchChatService
from backend.application.tasks.service import TasksService

# 13. 导入应用配置类，包含所有系统配置项
from backend.config.settings import AppSettings

# 38. 导入研究工作流图定义
from backend.config.v2_features import V2FeatureSettings

# 14-19. 导入 AI 模型注册表
# 这些注册表负责管理和创建不同类型的 AI 模型实例
from backend.infrastructure.ai.chat_models import ChatModelRegistry
from backend.infrastructure.ai.embeddings import (
    EmbeddingRegistry,
    RerankerRegistry,
    VisionModelRegistry,
)

# 20-21. 导入评估相关的网关和运行时状态
from backend.infrastructure.eval.gateway import RagasEvalGateway
from backend.infrastructure.eval.runtime import EvalRuntimeState

# 22. 导入图数据库网关，用于知识图谱操作
from backend.infrastructure.graph.legacy_gateway import GraphGateway

# 23. 导入图像搜索网关
from backend.infrastructure.image_search import NativeImageSearchGateway

# 24. 导入 MCP（Model Context Protocol）运行时
from backend.infrastructure.integrations.mcp import MCPRuntime

# 25-27. 导入持久化相关组件
# 包括检查点工厂、内存仓库和持久化运行时
from backend.infrastructure.persistence.checkpoint import LangGraphMySQLCheckpointerFactory
from backend.infrastructure.persistence.memory_repository import MySQLMemoryRepository
from backend.infrastructure.persistence.runtime import PersistentMemoryRuntime

# 28-35. 导入研究工作流相关的服务和适配器
from backend.infrastructure.research import PlannerService
from backend.infrastructure.research.answering import AnswerService
from backend.infrastructure.research.retrieval import RetrievalService
from backend.infrastructure.research.verification import (
    RegistryJudgeAdapter,
    RegistrySelfRAGAdapter,
    VerificationService,
)

# 36-37. 导入检索和验证的运行时配置
from backend.infrastructure.retrieval import RetrievalRuntimeSettings
from backend.infrastructure.tools.factory import build_graph_query_tool, build_query_rewriter
from backend.infrastructure.verification.runtime import VerificationRuntimeSettings
from backend.workflows.research.graph import ResearchWorkflow
from backend.workflows.research.policies.evidence import EvidencePolicySettings

# 39-40. 初始化日志记录器
logger = logging.getLogger(__name__)


# 41. 依赖注入容器类
# 职责：集中管理所有服务的生命周期和依赖关系
# 优势：单例模式、懒加载、依赖解耦、易于测试
class Container:
    # 42. 构造函数：接收可选的配置对象
    # 如果未提供配置，则创建默认的 AppSettings 实例
    def __init__(
        self, settings: AppSettings | None = None, *, v2_features: V2FeatureSettings | None = None
    ) -> None:
        self.settings = settings or AppSettings()
        self._v2_features = v2_features

    @cached_property
    def v2_features(self) -> V2FeatureSettings:
        return self._v2_features if self._v2_features is not None else V2FeatureSettings()

    # 43. @cached_property 装饰器说明：
    # - 第一次访问时计算属性值并缓存
    # - 后续访问直接返回缓存值，不再重新计算
    # - 适合昂贵的初始化操作或单例服务

    # 44. 聊天模型注册表
    # 负责创建和管理不同提供商的 LLM 聊天模型（如 OpenAI、Anthropic 等）
    @cached_property
    def chat_model_registry(self) -> ChatModelRegistry:
        return ChatModelRegistry(self.settings)

    # 45. 嵌入模型注册表
    # 负责创建文本嵌入模型，用于将文本转换为向量
    @cached_property
    def embedding_registry(self) -> EmbeddingRegistry:
        return EmbeddingRegistry(self.settings)

    # 46. 重排序模型注册表
    # 负责创建重排序模型，用于优化检索结果的相关性排序
    @cached_property
    def reranker_registry(self) -> RerankerRegistry:
        return RerankerRegistry(self.settings)

    # 47. 视觉模型注册表
    # 负责创建视觉语言模型（VLM），用于图像理解和多模态任务
    @cached_property
    def vision_model_registry(self) -> VisionModelRegistry:
        return VisionModelRegistry(self.settings)

    # 48. 规划服务
    # 负责任务分解和研究计划生成，依赖聊天模型注册表
    @cached_property
    def planner_service(self) -> PlannerService:
        return PlannerService(self.chat_model_registry)

    # 49. LangGraph 检查点工厂（用于工作流状态持久化）
    # 负责创建 MySQL 检查点，保存和恢复工作流执行状态
    @cached_property
    def checkpointer_factory(self) -> LangGraphMySQLCheckpointerFactory:
        return LangGraphMySQLCheckpointerFactory(self.settings)

    # 50. 记忆检查点工厂（专用于长期记忆的状态持久化）
    # 与 checkpointer_factory 类似，但专门用于记忆模块
    @cached_property
    def memory_checkpointer_factory(self) -> LangGraphMySQLCheckpointerFactory:
        return LangGraphMySQLCheckpointerFactory(self.settings)

    # 51. 记忆仓库
    # 负责长期记忆的 CRUD 操作，使用 MySQL 存储
    @cached_property
    def memory_repository(self) -> MySQLMemoryRepository:
        return MySQLMemoryRepository(self.settings)

    # 52. 记忆运行时
    # 协调记忆的检查点和仓库，提供完整的记忆管理功能
    @cached_property
    def memory_runtime(self) -> PersistentMemoryRuntime:
        return PersistentMemoryRuntime(
            self.settings,
            self.memory_checkpointer_factory,
            self.memory_repository,
        )

    # 53. 记忆服务（应用层）
    # 封装记忆的业务逻辑，对外提供统一的记忆操作接口
    @cached_property
    def memory_service(self) -> MemoryService:
        return MemoryService(self.memory_repository, self.memory_runtime)

    # 54. 检索运行时配置
    # 从应用设置构建检索系统的运行时配置
    # 整合了嵌入、重排序和视觉模型注册表
    @cached_property
    def retrieval_runtime(self) -> RetrievalRuntimeSettings:
        return RetrievalRuntimeSettings.from_app_settings(
            self.settings,
            embedding_registry=self.embedding_registry,
            reranker_registry=self.reranker_registry,
            vision_model_registry=self.vision_model_registry,
        )

    # 55. 检索服务
    # 提供文档检索功能，支持向量检索、BM25、混合检索等模式
    @cached_property
    def retrieval_service(self) -> RetrievalService:
        return RetrievalService(self.retrieval_runtime)

    # 56. 验证运行时配置
    # 构建验证系统的运行时配置，包括 Self-RAG、CRAG 等策略
    @cached_property
    def verification_runtime(self) -> VerificationRuntimeSettings:
        return VerificationRuntimeSettings.from_app_settings(self.settings)

    @cached_property
    def evidence_policy_settings(self) -> EvidencePolicySettings:
        return EvidencePolicySettings.from_app_settings(self.settings)

    # 57. 答案生成服务
    # 负责基于检索结果生成最终答案
    # 根据配置决定是否启用 LLM（provider="none" 时禁用）
    @cached_property
    def answer_service(self) -> AnswerService:
        provider = (self.settings.chat_primary_provider or "").strip().lower()
        enable_llm = provider != "none"
        return AnswerService(self.chat_model_registry, enable_llm=enable_llm)

    # 58. 验证服务
    # 整合检索、判断和 Self-RAG 功能，对答案进行质量验证
    # 使用适配器模式将注册表转换为验证接口
    @cached_property
    def verification_service(self) -> VerificationService:
        return VerificationService(
            runtime=self.verification_runtime,
            retriever=self.retrieval_service,
            judge=RegistryJudgeAdapter(self.chat_model_registry),
            self_rag=RegistrySelfRAGAdapter(self.chat_model_registry),
        )

    # 59. 研究工作流（核心组件）
    # 编排完整的研究流程：记忆加载 → 规划 → 检索 → 证据门控 → MCP → 回答 → 验证 → 整合 → 记忆保存
    # evidence_policy_settings 会注入到工作流，控制“本地证据不足时是否 MCP 兜底、是否拒答或低可信回答”
    # 包含容错机制：如果检查点构建失败，降级为无状态工作流
    @cached_property
    def research_workflow(self) -> ResearchWorkflow:
        checkpointer = None
        try:
            checkpointer = self.checkpointer_factory.build()
        except Exception:
            logger.exception("Failed to build LangGraph checkpointer; falling back to stateless workflow")

        return ResearchWorkflow(
            planner=self.planner_service,
            retriever=self.retrieval_service,
            answerer=self.answer_service,
            verifier=self.verification_service,
            memory=self.memory_runtime,
            mcp_runtime=self.mcp_runtime,
            evidence_policy_settings=self.evidence_policy_settings,
            checkpointer=checkpointer,
            # 计划 v2 可选扩展：由 CORRECTIVE_RETRIEVAL_ENABLED / GRAPH_QUERY_ENABLED 控制，默认关闭
            query_rewriter=build_query_rewriter(self.v2_features, self.chat_model_registry),
            max_rewrites=self.v2_features.max_rewrites,
            graph_query_tool=build_graph_query_tool(self.v2_features, self.settings),
            answer_retry_enabled=self.v2_features.answer_retry_enabled,
        )

    # 60. 研究聊天服务（私有缓存属性）
    # 封装研究工作流，提供聊天式交互接口
    # 前缀下划线表示内部使用，不直接对外暴露
    @cached_property
    def _research_chat_service(self) -> ResearchChatService:
        return ResearchChatService(
            self.research_workflow,
            expose_error_details=self.settings.expose_error_details,
        )

    # 61. 构建研究聊天服务的公共方法
    # 返回缓存的单例实例，确保全局只有一个聊天服务
    def build_research_chat_service(self) -> ResearchChatService:
        return self._research_chat_service

    # 62. MCP 运行时
    # Model Context Protocol 运行时，支持与外部工具和服务集成
    @cached_property
    def mcp_runtime(self) -> MCPRuntime:
        return MCPRuntime(self.settings)

    # 63. 图数据库网关
    # 提供知识图谱的底层访问接口，基于项目根目录定位数据文件
    @cached_property
    def graph_gateway(self) -> GraphGateway:
        return GraphGateway(self.settings.project_root)

    # 64. 图服务（应用层）
    # 封装知识图谱的业务逻辑，如社区检测、节点查询等
    @cached_property
    def graph_service(self) -> GraphService:
        return GraphService(
            processed_dir=self.retrieval_runtime.processed_dir,
            gateway=self.graph_gateway,
        )

    # 65. 评估运行时状态
    # 跟踪评估任务的执行状态（运行中、已完成等）
    @cached_property
    def eval_runtime(self) -> EvalRuntimeState:
        return EvalRuntimeState()

    # 66. 评估网关
    # 使用 Ragas 框架进行 RAG 系统的质量评估
    # 依赖检索运行时和研究工作流
    @cached_property
    def eval_gateway(self) -> RagasEvalGateway:
        return RagasEvalGateway(self.settings, self.retrieval_runtime, self.research_workflow)

    # 67. 评估服务（应用层）
    # 封装评估的业务逻辑，提供评估任务的管理接口
    @cached_property
    def eval_service(self) -> EvalService:
        return EvalService(runtime=self.eval_runtime, gateway=self.eval_gateway)

    # 68. 导出服务
    # 负责数据处理结果的导出功能（如 CSV、JSONL 等格式）
    @cached_property
    def export_service(self) -> ExportService:
        return ExportService(processed_dir=self.retrieval_runtime.processed_dir)

    # 69. 图像搜索网关
    # 提供本地图像索引的搜索功能
    @cached_property
    def image_search_gateway(self) -> NativeImageSearchGateway:
        return NativeImageSearchGateway()

    # 70. 图像搜索服务（应用层）
    # 封装图像搜索的业务逻辑，整合检索运行时和网关
    @cached_property
    def image_search_service(self) -> ImageSearchService:
        return ImageSearchService(
            runtime=self.retrieval_runtime,
            gateway=self.image_search_gateway,
        )

    # 71. 任务服务
    # 管理异步任务的执行和状态跟踪
    # 依赖研究聊天服务来执行具体的研究任务
    @cached_property
    def tasks_service(self) -> TasksService:
        return TasksService(chat_service=self.build_research_chat_service())
