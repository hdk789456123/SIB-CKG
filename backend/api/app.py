# 1. 导入类型注解支持，确保向前兼容性
from __future__ import annotations

# 2. 导入日志模块，用于记录应用启动、警告和错误信息
import logging

# 3. 导入 FastAPI 框架核心类，用于创建 Web 应用实例
from fastapi import FastAPI

# 4. 导入 CORS 中间件，用于处理跨域资源共享（允许前端访问后端 API）
from fastapi.middleware.cors import CORSMiddleware

# 5-16. 导入所有 API 路由模块
# 每个 router 对应一组相关的 API 端点，采用模块化设计便于维护
from backend.api.routes.chat import router as chat_router  # 聊天接口路由
from backend.api.routes.eval import router as eval_router  # 评估接口路由
from backend.api.routes.export import router as export_router  # 数据导出路由
from backend.api.routes.graph import router as graph_router  # 知识图谱路由
from backend.api.routes.health import router as health_router  # 健康检查路由
from backend.api.routes.image_search import router as image_search_router  # 图像搜索路由
from backend.api.routes.memory import router as memory_router  # 记忆管理路由
from backend.api.routes.stream import router as stream_router  # 流式响应路由
from backend.api.routes.tasks import router as tasks_router  # 任务管理路由

# 17. 导入 API 认证中间件，用于验证请求的合法性
from backend.api.security import api_auth_middleware

# 18. 导入依赖注入容器，管理服务实例的生命周期
from backend.config.containers import Container

# 19. 导入应用配置类，包含所有系统配置项
from backend.config.settings import AppSettings

# 20. 导入 LangSmith 追踪功能，用于监控和调试 LLM 调用
from backend.infrastructure.integrations.langsmith import enable_langsmith_tracing

# 21-22. 初始化日志记录器，使用当前模块名作为标识
logger = logging.getLogger(__name__)

# 23. 生产环境安全检查函数
# 目的：在生产环境中检测不安全的配置并发出警告
# 触发条件：仅在 deployment_environment 为 "prod" 或 "production" 时执行
def _warn_if_insecure_production_settings(settings: AppSettings) -> None:
    # 24. 获取并规范化部署环境名称
    environment = settings.deployment_environment.strip().lower()
    # 25. 如果不是生产环境，直接返回（不进行检查）
    if environment not in {"prod", "production"}:
        return

    # 26. 检查 MySQL 数据库配置安全性
    # 风险1：使用 root 用户（权限过高）
    # 风险2：密码为空（无认证）
    if settings.mysql_user.strip().lower() == "root" or not settings.mysql_pass:
        logger.warning(
            "Production environment uses insecure MySQL defaults; set MYSQL_USER and MYSQL_PASS."
        )
    
    # 27. 检查 API 认证是否启用
    # 生产环境必须启用认证，防止未授权访问
    if not settings.api_auth_enabled:
        logger.warning("Production environment has API_AUTH_ENABLED=false.")

# 28. FastAPI 应用工厂函数
# 职责：创建并配置完整的 FastAPI 应用实例
# 参数：settings - 可选的应用配置对象，如果未提供则使用默认配置
# 返回：配置好的 FastAPI 应用实例
def create_app(settings: AppSettings | None = None) -> FastAPI:
    # 29. 确定最终使用的配置对象
    # 优先使用传入的配置，否则创建默认的 AppSettings 实例
    app_settings = settings or AppSettings()
    
    # 30. 启用 LangSmith 追踪（如果配置中开启）
    # LangSmith 是 LangChain 的监控和调试平台，用于追踪 LLM 调用链
    enable_langsmith_tracing(app_settings)
    
    # 31. 执行生产环境安全检查
    # 如果是生产环境且配置不安全，会记录警告日志
    _warn_if_insecure_production_settings(app_settings)
    
    # 32. 创建 FastAPI 应用实例
    # 设置应用的元数据信息，这些信息会显示在自动生成的 API 文档中
    app = FastAPI(
        title=app_settings.app_name,  # 应用标题："SIB-CKG Backend"
        version=app_settings.app_version,  # 应用版本："0.5.0"
        description=(  # 应用描述，说明后端的技术栈和兼容的端点
            "Rebuilt backend aligned to the latest LangChain/LangGraph style with "
            "frontend-compatible /chat, /chat/stream, /memory, /memory/session/status, and /eval/ragas endpoints."
        ),
    )
    
    # 33. 创建依赖注入容器并注入到应用状态中
    # app.state 是 FastAPI 提供的存储空间，可在整个应用生命周期中访问
    # 所有路由处理器都可以通过 request.app.state.container 访问容器
    app.state.container = Container(app_settings)

    # 34. 注册 API 认证中间件
    # 使用装饰器方式注册 HTTP 中间件，在所有请求处理前执行
    @app.middleware("http")
    async def _api_auth(request, call_next):
        # 35. 调用认证中间件函数
        # request: 当前请求对象
        # call_next: 下一个中间件或路由处理器的调用函数
        # app_settings: 配置对象，包含认证开关和令牌等信息
        return await api_auth_middleware(request, call_next, app_settings)

    # 36. 注册 CORS 中间件
    # 允许前端应用（如运行在 localhost:3000 的 Next.js 应用）跨域访问后端 API
    app.add_middleware(
        CORSMiddleware,
        allow_origins=app_settings.cors_origins,  # 允许的源列表
        allow_credentials=True,  # 允许携带凭证（cookies、认证头等）
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],  # 允许的 HTTP 方法
        allow_headers=["Authorization", "Content-Type", "X-API-Key"],  # 允许的请求头
    )
    
    # 37-44. 注册所有路由模块
    # 按顺序将各个功能模块的路由注册到应用中
    # 路由注册顺序会影响 URL 匹配优先级（先注册的优先匹配）
    app.include_router(health_router)  # 健康检查：GET /health
    app.include_router(chat_router)  # 聊天接口：POST /chat
    app.include_router(stream_router)  # 流式聊天：POST /chat/stream
    app.include_router(memory_router)  # 记忆管理：/memory/*
    app.include_router(eval_router)  # 评估接口：/eval/*
    app.include_router(export_router)  # 数据导出：/export/*
    app.include_router(graph_router)  # 知识图谱：/graph/*
    app.include_router(image_search_router)  # 图像搜索：/image-search/*
    app.include_router(tasks_router)  # 任务管理：/tasks/*
    
    # 45. 返回配置完成的应用实例
    return app

# 46. 创建全局应用实例
# 使用默认配置创建 FastAPI 应用
# 这个实例会被 ASGI 服务器（如 Uvicorn）直接使用
# 命令：uvicorn backend.api.app:app --reload
app = create_app()
