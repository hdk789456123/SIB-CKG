# ============================================================================
# 模块：backend/infrastructure/integrations/langsmith.py
# 职责：LangSmith 追踪集成配置
# 功能：
#   1. 动态启用/禁用 LangSmith LLM 调用追踪
#   2. 管理 LangChain 相关的环境变量
#   3. 清除 LangSmith 的环境变量缓存
#
# LangSmith 简介：
#   - LangChain 官方提供的 LLM 应用监控和调试平台
#   - 追踪 LLM 调用链、token 消耗、响应时间等
#   - 可视化展示 Agent 执行流程
#   - 支持性能分析和错误诊断
# ============================================================================

# [1] 类型注解导入：确保 Python 3.7+ 的向前兼容性
from __future__ import annotations

# [2] 操作系统模块：用于读取和设置环境变量
#     关键用途：os.environ 字典操作环境变量
import os

# [3] 导入应用配置类：获取 LangSmith 相关的配置项
#     包括：langsmith_tracing, langsmith_api_key, langsmith_project, langsmith_endpoint
from backend.config.settings import AppSettings

# ============================================================================
# 常量定义：LangSmith 相关的环境变量键名
# ============================================================================
# [4] LangSmith/LangChain 追踪所需的环境变量元组
#     这些环境变量会被 LangChain 库自动读取，用于配置追踪行为
#
#     详细说明：
#     - LANGCHAIN_TRACING_V2: 启用 v2 版本的追踪功能（布尔值："true"/"false"）
#     - LANGCHAIN_API_KEY: LangSmith 平台的 API 密钥（认证凭证）
#     - LANGCHAIN_PROJECT: 项目名称（用于在 LangSmith UI 中分组显示）
#     - LANGCHAIN_ENDPOINT: API 端点 URL（默认为 https://api.smith.langchain.com）
#
#     参考文档：https://docs.smith.langchain.com/how_to_guides/tracing/
_LANGSMITH_ENV_KEYS = (
    "LANGCHAIN_TRACING_V2",
    "LANGCHAIN_API_KEY",
    "LANGCHAIN_PROJECT",
    "LANGCHAIN_ENDPOINT",
)


# ============================================================================
# 内部函数：清除 LangSmith 环境变量缓存
# ============================================================================
def _clear_langsmith_env_cache() -> None:
    """
    [5] 清除 LangSmith 库内部的环境变量缓存

    背景知识：
      LangSmith SDK 为了性能优化，会缓存环境变量的值。
      使用 @lru_cache 或类似机制缓存 get_env_var() 的结果。

    问题场景：
      如果在运行时动态修改了 os.environ 中的 LangSmith 配置，
      LangSmith SDK 可能仍然使用旧的缓存值，导致配置不生效。

    解决方案：
      调用 get_env_var.cache_clear() 强制清除缓存，
      确保下次读取环境变量时获取最新值。

    实现细节：
      - 使用 try-except 防御性编程（LangSmith 可能未安装）
      - 使用 getattr 安全地获取 cache_clear 方法
      - 检查 callable 确保方法可调用

    副作用：
      无返回值，但会影响 LangSmith SDK 的内部状态

    调用时机：
      - 启用 LangSmith 追踪后（确保新配置生效）
      - 禁用 LangSmith 追踪后（确保旧配置被清除）
    """
    # [6] 尝试导入 LangSmith 的工具函数
    #     为什么需要 try-except？
    #       - langsmith 是可选依赖（可能未安装）
    #       - 如果导入失败，直接返回，不影响主流程
    #       - 避免 ImportError 导致应用启动失败
    try:
        from langsmith.utils import get_env_var
    except Exception:
        # [7] 导入失败时的静默处理
        #     原因：
        #       - LangSmith 未安装（pip install langsmith）
        #       - 版本不兼容
        #       - 其他导入错误
        #     策略： gracefully degrade（优雅降级），跳过缓存清理
        return

    # [8] 安全地获取 cache_clear 方法
    #     使用 getattr 而非直接访问，防止 AttributeError
    #     参数说明：
    #       - get_env_var: LangSmith 的环境变量读取函数
    #       - "cache_clear": 要获取的属性名（lru_cache 装饰器提供的方法）
    #       - None: 如果属性不存在，返回默认值 None
    cache_clear = getattr(get_env_var, "cache_clear", None)

    # [9] 检查 cache_clear 是否可调用
    #     防御性编程：确保方法存在且可调用
    #     可能的情况：
    #       - get_env_var 没有被 @lru_cache 装饰 → cache_clear 为 None
    #       - LangSmith 版本变化，API 改变
    if callable(cache_clear):
        # [10] 执行缓存清除操作
        #      效果：LangSmith SDK 下次读取环境变量时会重新从 os.environ 获取
        cache_clear()


# ============================================================================
# 内部函数：禁用 LangSmith 追踪（清理环境变量）
# ============================================================================
def _disable_langsmith_tracing_env() -> None:
    """
    [11] 从系统环境中移除所有 LangSmith 相关的环境变量

    目的：
      确保 LangSmith 追踪被完全禁用，不会意外激活。

    使用场景：
      - 应用启动时检测到 langsmith_tracing=False
      - 运行时动态关闭追踪功能
      - 测试环境中隔离 LangSmith 依赖

    实现方式：
      遍历 _LANGSMITH_ENV_KEYS 元组中的所有键，
      使用 os.environ.pop(key, None) 安全地删除环境变量。

    为什么使用 pop(key, None) 而不是 del os.environ[key]？
      - pop 提供默认值，即使键不存在也不会抛出 KeyError
      - del 在键不存在时会抛出异常，需要额外的 try-except
      - pop 更简洁、更安全

    副作用：
      直接修改全局的 os.environ，影响当前进程的所有线程

    示例：
      执行前：
        os.environ = {
          "LANGCHAIN_TRACING_V2": "true",
          "LANGCHAIN_API_KEY": "ls_abc123...",
          "PATH": "/usr/bin:...",
          ...
        }

      执行后：
        os.environ = {
          "PATH": "/usr/bin:...",
          ...
          # LangSmith 相关键已被移除
        }
    """
    # [12] 遍历所有 LangSmith 环境变量键
    #      对每个键执行删除操作
    for key in _LANGSMITH_ENV_KEYS:
        # [13] 从环境变量字典中安全地移除键
        #      pop(key, None) 的行为：
        #        - 如果 key 存在：删除并返回其值
        #        - 如果 key 不存在：返回 None（不抛出异常）
        #      第二个参数 None 是默认返回值（我们不需要它，只是避免异常）
        os.environ.pop(key, None)


# ============================================================================
# 核心函数：启用 LangSmith 追踪
# ============================================================================
def enable_langsmith_tracing(settings: AppSettings) -> bool:
    """
    [14] 根据应用配置动态启用或禁用 LangSmith 追踪

    这是本模块的核心函数，在应用启动时被调用（见 app.py:70）。

    工作流程：

    情况1：禁用追踪（配置不完整或明确关闭）
      ├─ 检查：langsmith_tracing == False 或 langsmith_api_key 为空
      ├─ 动作：清理所有 LangSmith 环境变量
      ├─ 动作：清除 LangSmith 内部缓存
      └─ 返回：False

    情况2：启用追踪（配置完整）
      ├─ 检查：langsmith_tracing == True 且 langsmith_api_key 非空
      ├─ 动作：设置 4 个必要的环境变量
      ├─ 动作：清除 LangSmith 内部缓存（确保新配置生效）
      └─ 返回：True

    参数：
        settings: 应用配置对象，包含以下相关字段：
            - langsmith_tracing: bool - 是否启用追踪开关
            - langsmith_api_key: str - LangSmith API 密钥
            - langsmith_project: str - 项目名称（默认："sib-ckg"）
            - langsmith_endpoint: str - API 端点（默认：LangSmith 官方服务）

    返回：
        bool: True 表示成功启用追踪，False 表示禁用或未配置

    调用示例（app.py）：
        app_settings = AppSettings()
        enabled = enable_langsmith_tracing(app_settings)
        if enabled:
            logger.info("LangSmith tracing enabled for project: %s", app_settings.langsmith_project)
        else:
            logger.info("LangSmith tracing disabled")

    环境变量设置后的效果：
      LangChain 库在执行 LLM 调用时会自动检测这些环境变量，
      并将追踪数据发送到 LangSmith 平台。

      追踪内容包括：
        - LLM 调用的输入/输出
        - Token 使用量（prompt/completion/total）
        - 响应时间（latency）
        - Agent 执行步骤（ReAct 循环等）
        - 工具调用记录
        - 错误和异常信息

    注意事项：
      - 必须在导入 LangChain 之前调用此函数
      - 环境变量是全局状态，影响整个进程
      - 一旦启用，无法在运行时动态关闭（需要重启应用）
    """
    # [15] 第一层检查：验证追踪配置是否完整
    #      两个条件必须同时满足才能启用追踪：
    #        条件1: settings.langsmith_tracing == True
    #               用户明确启用了追踪功能
    #        条件2: settings.langsmith_api_key 非空
    #               提供了有效的 API 密钥（认证凭证）
    #
    #      逻辑：not A or not B 等价于 not (A and B)
    #      如果任一条件不满足，进入禁用分支
    if not settings.langsmith_tracing or not settings.langsmith_api_key:
        # [16] 配置不完整或明确禁用，执行清理操作

        # [17] 移除所有 LangSmith 环境变量
        #      确保不会残留之前的配置
        #      即使环境变量本来就不存在，pop() 也不会报错
        _disable_langsmith_tracing_env()

        # [18] 清除 LangSmith SDK 的内部缓存
        #      防止缓存的旧配置干扰
        _clear_langsmith_env_cache()

        # [19] 返回 False，表示追踪未启用
        #      调用者可以根据返回值记录日志或采取其他行动
        return False

    # ==========================================================================
    # 配置完整，开始启用 LangSmith 追踪
    # ==========================================================================

    # [20] 设置环境变量 1：启用 v2 追踪功能
    #      值必须是字符串 "true"（LangChain 期望字符串而非布尔值）
    #      作用：告诉 LangChain 库启用追踪功能
    os.environ["LANGCHAIN_TRACING_V2"] = "true"

    # [21] 设置环境变量 2：API 密钥
    #      从配置中读取用户的 LangSmith API 密钥
    #      格式示例："ls_pt_abc123def456..."
    #      作用：认证身份，允许向 LangSmith 平台发送数据
    os.environ["LANGCHAIN_API_KEY"] = settings.langsmith_api_key

    # [22] 设置环境变量 3：项目名称
    #      用于在 LangSmith UI 中组织和过滤追踪数据
    #      默认值："sib-ckg"（来自 settings.py:267）
    #      作用：将当前应用的追踪数据归类到指定项目下
    os.environ["LANGCHAIN_PROJECT"] = settings.langsmith_project

    # [23] 设置环境变量 4：API 端点
    #      LangSmith 服务的 URL
    #      默认值："https://api.smith.langchain.com"（官方云服务）
    #      自定义场景：
    #        - 自托管 LangSmith 实例
    #        - 企业内部部署
    #        - 测试环境的 mock 服务
    os.environ["LANGCHAIN_ENDPOINT"] = settings.langsmith_endpoint

    # [24] 清除 LangSmith SDK 的内部缓存
    #      关键步骤！确保新设置的环境变量立即生效
    #      如果不执行这一步，LangSmith 可能仍使用旧的缓存值
    _clear_langsmith_env_cache()

    # [25] 返回 True，表示追踪已成功启用
    #      调用者可以记录日志或执行其他初始化操作
    return True
