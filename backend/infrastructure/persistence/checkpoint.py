# 1. 导入未来注解支持，允许使用字符串类型提示（如 "Any"），确保向前兼容性
from __future__ import annotations

# 2. 导入 atexit 模块，用于注册程序退出时的清理函数
# 确保在应用关闭时自动释放数据库连接资源，防止连接泄漏
import atexit

# 3. 导入 Any 类型，用于表示不确定或动态的类型
# 这里主要用于 LangGraph 的检查点对象，因为其具体类型可能随版本变化
from typing import Any

# 4. 导入 URL 编码工具，用于安全地处理数据库用户名和密码中的特殊字符
# 例如：密码中包含 @、:、/ 等字符时需要编码，避免破坏 DSN 格式
from urllib.parse import quote

# 5. 导入应用配置类，包含 MySQL 连接参数和功能开关
from backend.config.settings import AppSettings


# 6. LangGraph MySQL 检查点工厂类
# 职责：创建和管理 LangGraph 工作流的状态持久化检查点（Checkpointer）
# 作用：保存和恢复 AI 工作流的中间状态，支持长期记忆和断点续传
class LangGraphMySQLCheckpointerFactory:
    # 7. 构造函数：初始化检查点工厂
    # 参数 settings: 应用配置对象，包含 MySQL 连接信息和功能开关
    # 参数 saver_cls: 可选的保存器类，用于依赖注入或测试时替换默认实现
    def __init__(self, settings: AppSettings, saver_cls: type[Any] | None = None) -> None:
        # 8. 保存应用配置，后续用于构建数据库连接字符串
        self._settings = settings

        # 9. 保存自定义的保存器类（如果提供），否则使用默认的 PyMySQLSaver
        self._saver_cls = saver_cls

        # 10. 保存上下文管理器实例，用于正确关闭数据库连接
        # 初始值为 None，在 build() 方法中创建
        self._saver_context: Any | None = None

        # 11. 注册程序退出时的清理函数
        # 当 Python 进程正常退出时，自动调用 self.close() 释放资源
        # 这对于防止数据库连接泄漏非常重要
        atexit.register(self.close)

    # 12. 构建检查点实例的核心方法
    # 返回值：LangGraph 检查点对象，或者 None（如果记忆功能被禁用）
    def build(self) -> Any | None:
        # 13. 检查记忆功能是否启用
        # 如果配置中禁用了记忆功能，直接返回 None，不创建数据库连接
        if not self._settings.memory_enabled:
            return None

        # 14. 在创建新连接之前，先关闭已存在的连接
        # 这确保了每次 build() 调用都使用全新的连接，避免状态混乱
        # 对于热重载或重新配置场景特别重要
        self.close()

        # 15. 获取保存器类：优先使用注入的类，否则使用默认的 PyMySQLSaver
        saver_cls = self._saver_cls

        # 16. 如果没有提供自定义保存器类，延迟导入默认的 PyMySQLSaver
        # 延迟导入的好处：
        # - 避免在不需要记忆功能时加载 langgraph 依赖
        # - 减少启动时间
        # - 便于测试时 mock
        if saver_cls is None:
            from langgraph.checkpoint.mysql.pymysql import PyMySQLSaver  # type: ignore[import]
            saver_cls = PyMySQLSaver

        # 17. 使用保存器类的工厂方法创建实例或上下文管理器
        # from_conn_string 是 LangGraph 提供的标准接口
        # 传入 DSN（数据源名称）字符串，包含数据库连接信息
        saver_or_context = saver_cls.from_conn_string(self._dsn())

        # 18. 初始化 saver 变量，默认为刚创建的对象
        saver = saver_or_context

        # 19. 检测返回的对象是否是上下文管理器（支持 with 语句）
        # LangGraph 的新版本可能返回上下文管理器而非直接返回 saver 实例
        # 需要调用 __enter__() 获取实际的 saver 对象
        if hasattr(saver_or_context, "__enter__") and hasattr(saver_or_context, "__exit__"):
            # 20. 保存上下文管理器引用，以便后续正确关闭
            self._saver_context = saver_or_context

            # 21. 进入上下文，获取实际的 saver 实例
            # 这通常会建立数据库连接池或单个连接
            saver = saver_or_context.__enter__()

        # 22. 尝试初始化数据库表结构
        # setup() 方法会创建必要的表（如 checkpoints、checkpoint_writes 等）
        # 如果表已存在，通常是安全的（幂等操作）
        try:
            saver.setup()  # type: ignore[union-attr]

        # 23. 如果初始化失败（如数据库连接错误、权限不足等）
        except Exception:
            # 24. 检查是否需要清理上下文管理器
            # 只有在成功创建了上下文管理器的情况下才需要关闭
            if self._saver_context is saver_or_context:
                self.close()

            # 25. 重新抛出异常，让调用者知道初始化失败
            # 不要吞掉异常，否则会导致隐蔽的错误
            raise

        # 26. 返回配置好的检查点实例
        # 调用者可以使用这个对象来保存和加载工作流状态
        return saver

    # 27. 关闭数据库连接的方法
    # 负责释放所有持有的数据库资源
    def close(self) -> None:
        # 28. 如果没有活动的上下文管理器，直接返回
        # 这是一个保护性检查，避免重复关闭或关闭未初始化的对象
        if self._saver_context is None:
            return

        # 29. 调用上下文管理器的 __exit__ 方法
        # 这会关闭数据库连接、释放连接池等资源
        # 参数 (None, None, None) 表示正常退出（没有异常发生）
        self._saver_context.__exit__(None, None, None)

        # 30. 清空上下文管理器引用
        # 防止悬空指针，也标志着资源已释放
        self._saver_context = None

    # 31. 构建 MySQL 数据源名称（DSN）的私有方法
    # DSN 格式：mysql+pymysql://user:password@host:port/database?charset=utf8mb4
    # 返回值：完整的数据库连接字符串
    def _dsn(self) -> str:
        # 32. 对用户名进行 URL 编码
        # safe="" 表示所有特殊字符都要编码，确保安全性
        # 例如：用户名 "user@domain" 会被编码为 "user%40domain"
        user = quote(self._settings.mysql_user, safe="")

        # 33. 对密码进行 URL 编码
        # 密码中经常包含特殊字符（如 @、#、$ 等），必须编码
        # 例如：密码 "p@ss:word" 会被编码为 "p%40ss%3Aword"
        password = quote(self._settings.mysql_pass, safe="")

        # 34. 拼接完整的 DSN 字符串
        # 格式说明：
        # - mysql+pymysql: 使用 PyMySQL 驱动
        # - {user}:{password}: 认证信息
        # - @{host}:{port}: 服务器地址和端口
        # - /{database}: 数据库名称
        # - ?charset=utf8mb4: 使用 UTF-8 编码，支持中文和 emoji
        return (
            f"mysql+pymysql://{user}:{password}"
            f"@{self._settings.mysql_host}:{self._settings.mysql_port}/{self._settings.mysql_db}"
            "?charset=utf8mb4"
        )