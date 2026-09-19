# ============================================================================
# 模块：backend/api/security.py
# 职责：API 认证与安全控制
# 功能：
#   1. 基于令牌的 API 认证中间件
#   2. 支持 Bearer Token 和 X-API-Key 两种认证方式
#   3. 公开路径白名单管理
#   4. 安全的令牌比较（防止时序攻击）
#   5. 错误信息暴露控制
# ============================================================================

# [1] 类型注解导入：确保 Python 3.7+ 的向前兼容性
from __future__ import annotations

# [2] HMAC 模块：提供安全的消息认证码功能
#     关键用途：hmac.compare_digest() 实现恒定时间比较，防止时序攻击
import hmac

# [3] 日志模块：记录认证相关的警告、错误和安全事件
import logging

# [4] 类型提示导入：
#     - Awaitable: 异步可等待对象的类型注解
#     - Callable: 函数/可调用对象的类型注解
from collections.abc import Awaitable, Callable

# [5] FastAPI Request 对象：封装 HTTP 请求的所有信息
#     包含：headers、method、url、client、cookies 等
from fastapi import Request

# [6] 响应类导入：
#     - JSONResponse: 返回 JSON 格式的 HTTP 响应
#     - Response: 基础响应类，所有响应的基类
from fastapi.responses import JSONResponse, Response

# [7] 应用配置类：获取认证开关、令牌、环境等配置项
from backend.config.settings import AppSettings

# ============================================================================
# 日志器初始化
# ============================================================================
# [8] 创建模块级日志记录器
#     命名规范：使用 __name__ 确保日志层级结构清晰
#     示例输出：backend.api.security - WARNING - Production environment...
logger = logging.getLogger(__name__)

# ============================================================================
# 常量定义
# ============================================================================
# [9] 公开路径白名单：这些端点无需认证即可访问
#     设计考虑：
#       - /health: 健康检查端点，供负载均衡器、K8s probes、监控系统使用
#       - 如果启用认证但健康检查需要认证，会导致基础设施无法检测服务状态
PUBLIC_PATHS = {"/health"}

# [10] 通用错误消息：生产环境使用的模糊错误提示
#      安全原则：不向客户端暴露内部异常细节，防止信息泄露
#      适用场景：expose_error_details=False 时（生产环境）
GENERIC_ERROR_MESSAGE = "请求处理失败，请稍后重试。"


# ============================================================================
# 核心函数：授权验证
# ============================================================================
def is_authorized_request(request: Request, settings: AppSettings) -> bool:
    """
    [11] 验证请求是否携带有效的认证令牌

    支持的认证方式：
      方式1: Authorization Header (标准 OAuth2 Bearer Token)
             格式: Authorization: Bearer <token>

      方式2: X-API-Key Header (简化 API Key 认证)
             格式: X-API-Key: <token>

    安全特性：
      - 使用 hmac.compare_digest() 进行恒定时间比较
      - 防止时序攻击（timing attack）
      - 即使令牌错误，比较时间也保持一致

    参数：
        request: FastAPI 请求对象，从中提取认证头
        settings: 应用配置对象，包含预期的 api_auth_token

    返回：
        bool: True 表示认证成功，False 表示失败

    示例：
        >>> # 请求头: Authorization: Bearer secret123
        >>> is_authorized_request(request, settings)
        True

        >>> # 请求头: X-API-Key: secret123
        >>> is_authorized_request(request, settings)
        True

        >>> # 无认证头或令牌错误
        >>> is_authorized_request(request, settings)
        False
    """
    # [12] 提取配置的认证令牌并清理空白字符
    #      strip() 防止因配置文件中的空格导致匹配失败
    token = settings.api_auth_token.strip()

    # [13] 防御性检查：如果未配置令牌，直接拒绝
    #      这种情况通常意味着配置错误（启用了认证但未设置令牌）
    if not token:
        return False

    # [14] 从请求头中提取两种可能的认证凭证
    #      .get() 方法提供默认值，避免 KeyError
    auth_header = request.headers.get("authorization", "")  # 标准 Bearer Token
    x_api_key = request.headers.get("x-api-key", "")  # 自定义 API Key

    # [15] 执行安全的令牌比较（双重验证）
    #      逻辑：任一认证方式匹配即认为合法
    #
    #      比较1: auth_header == "Bearer {token}"
    #             例如: "Bearer secret123" == "Bearer secret123" ✓
    #
    #      比较2: x_api_key == token
    #             例如: "secret123" == "secret123" ✓
    #
    #      为什么使用 hmac.compare_digest() 而不是 == ?
    #        - == 运算符在第一个不匹配字符处立即返回（快失败）
    #        - 攻击者可以通过测量响应时间推断令牌的正确前缀
    #        - hmac.compare_digest() 始终比较所有字符（恒定时间）
    #        - 有效防止时序侧信道攻击
    return hmac.compare_digest(auth_header, f"Bearer {token}") or hmac.compare_digest(
        x_api_key,
        token,
    )


# ============================================================================
# 核心函数：认证中间件
# ============================================================================
async def api_auth_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
        settings: AppSettings,
) -> Response:
    """
    [16] API 认证中间件：在所有路由处理前执行认证检查

    中间件执行流程（三层过滤）：

    第一层 - 快速放行检查：
      ├─ 认证功能未启用 → 直接放行（开发环境）
      ├─ CORS 预检请求 → 直接放行（浏览器自动发送）
      └─ 公开路径访问 → 直接放行（如 /health）

    第二层 - 配置完整性检查：
      └─ 令牌为空 → 返回 503 错误（配置错误）

    第三层 - 令牌有效性检查：
      └─ 令牌无效 → 返回 401 错误（未授权）

    最终 - 认证成功：
      └─ 调用 call_next() 继续处理请求

    参数：
        request: 当前 HTTP 请求对象
        call_next: 下一个处理步骤的异步 callable
                   签名: Callable[[Request], Awaitable[Response]]
                   作用：将请求传递给后续中间件或路由处理器
        settings: 应用配置对象

    返回：
        Response: HTTP 响应对象
                  - 认证失败：JSONResponse (401/503)
                  - 认证成功：call_next() 的返回值

    中间件链示例：
        请求 → [认证中间件] → [CORS中间件] → [路由处理器] → 响应
               ↑ 这里拦截              ↑ 继续传递
    """
    # ==========================================================================
    # 第一层检查：快速放行条件（满足任一即可跳过认证）
    # ==========================================================================
    if (
            # [17] 条件1: 认证功能未启用
            #      典型场景：开发环境、本地测试
            #      配置：API_AUTH_ENABLED=false 或未设置
            not settings.api_auth_enabled

            # [18] 条件2: CORS 预检请求（OPTIONS 方法）
            #      背景：浏览器在跨域 POST/PUT/DELETE 前自动发送 OPTIONS 请求
            #      目的：询问服务器是否允许该跨域请求
            #      特点：不带认证头，不应被认证拦截
            or request.method == "OPTIONS"

            # [19] 条件3: 请求的是公开路径
            #      典型场景：健康检查、指标采集、就绪探针
            #      配置：PUBLIC_PATHS = {"/health"}
            or request.url.path in PUBLIC_PATHS
    ):
        # [20] 满足放行条件，直接将请求传递给下一个处理步骤
        #      注意：这里仍然调用 call_next()，而非直接返回响应
        #      原因：让后续的中间件和路由处理器正常执行
        return await call_next(request)

    # ==========================================================================
    # 第二层检查：配置完整性验证
    # ==========================================================================
    # [21] 检查：认证已启用，但令牌未配置（严重配置错误）
    #      触发条件：API_AUTH_ENABLED=true 但 API_AUTH_TOKEN 为空
    #      可能原因：
    #        - .env 文件中忘记设置 API_AUTH_TOKEN
    #        - 环境变量未正确加载
    #        - 部署脚本配置遗漏
    if not settings.api_auth_token.strip():
        # [22] 记录错误日志（便于运维排查）
        #      日志级别：ERROR（需要立即关注）
        logger.error("API_AUTH_ENABLED=true but API_AUTH_TOKEN is empty")

        # [23] 返回 503 Service Unavailable
        #      为什么是 503 而不是 401？
        #        - 401 表示"未授权"（客户端凭证错误）
        #        - 503 表示"服务不可用"（服务端配置错误）
        #        - 这里是服务端配置问题，不是客户端问题
        return JSONResponse(
            {"detail": "API authentication is not configured"},
            status_code=503,
        )

    # ==========================================================================
    # 第三层检查：令牌有效性验证
    # ==========================================================================
    # [24] 调用授权验证函数，检查请求中的令牌是否有效
    #      验证逻辑见 is_authorized_request() 函数
    if not is_authorized_request(request, settings):
        # [25] 令牌无效或缺失，返回 401 Unauthorized
        #      标准做法：告知客户端需要提供有效的认证凭证
        return JSONResponse(
            {"detail": "Unauthorized"},
            status_code=401,
            # [26] 添加 WWW-Authenticate 响应头
            #      作用：告知客户端应使用的认证方案
            #      规范：RFC 7235 HTTP Authentication
            #      客户端行为：收到此头后应在下次请求中携带 Authorization 头
            headers={"WWW-Authenticate": "Bearer"},
        )

    # ==========================================================================
    # 认证成功：继续处理请求
    # ==========================================================================
    # [27] 所有检查通过，将请求传递给下一个处理步骤
    #      此时请求会经过：
    #        1. 其他中间件（如 CORS）
    #        2. 依赖注入解析
    #        3. 路由处理器（业务逻辑）
    #      最终响应会沿中间件链反向返回
    return await call_next(request)


# ============================================================================
# 辅助函数：错误消息格式化
# ============================================================================
def public_error_message(exc: Exception, *, expose_error_details: bool) -> str:
    """
    [28] 根据环境配置格式化错误消息

    安全原则：
      - 开发环境：显示详细错误信息，便于调试
      - 生产环境：显示通用错误消息，防止信息泄露

    信息泄露风险示例：
      ❌ 生产环境暴露详细信息：
         "Database connection failed: host=db.internal, port=5432, user=admin"
         → 攻击者获知内部网络结构

      ✅ 生产环境使用通用消息：
         "请求处理失败，请稍后重试。"
         → 不泄露任何敏感信息

    参数：
        exc: 捕获的异常对象
        expose_error_details: 是否暴露详细错误信息
                              - True:  开发/测试环境
                              - False: 生产环境（默认）

    返回：
        str: 格式化后的错误消息

    使用示例：
        try:
            result = process_data(data)
        except Exception as e:
            error_msg = public_error_message(e, expose_error_details=settings.debug)
            raise HTTPException(status_code=500, detail=error_msg)
    """
    # [29] 如果允许暴露详细信息（开发环境），返回完整的异常字符串
    if expose_error_details:
        return str(exc)

    # [30] 否则返回通用错误消息（生产环境）
    #      隐藏所有技术细节，只告知用户操作失败
    return GENERIC_ERROR_MESSAGE
