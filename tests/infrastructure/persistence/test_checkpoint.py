from __future__ import annotations

from backend.config.settings import AppSettings
from backend.infrastructure.persistence.checkpoint import LangGraphMySQLCheckpointerFactory


class DummySaver:
    def __init__(self, conn_string: str) -> None:
        self.conn_string = conn_string
        self.setup_called = False

    @classmethod
    def from_conn_string(cls, conn_string: str) -> DummySaver:
        return cls(conn_string)

    def setup(self) -> None:
        self.setup_called = True


class TrackingContextManagerSaver:
    entered_conn_strings: list[str] = []
    entered_savers: list[DummySaver] = []
    exit_calls: list[tuple[object | None, object | None, object | None]] = []

    @classmethod
    def reset(cls) -> None:
        cls.entered_conn_strings = []
        cls.entered_savers = []
        cls.exit_calls = []

    @classmethod
    def from_conn_string(cls, conn_string: str):
        class SaverContextManager:
            def __enter__(self) -> DummySaver:
                saver = DummySaver(conn_string)
                TrackingContextManagerSaver.entered_conn_strings.append(conn_string)
                TrackingContextManagerSaver.entered_savers.append(saver)
                return saver

            def __exit__(self, exc_type, exc, tb) -> None:
                TrackingContextManagerSaver.exit_calls.append((exc_type, exc, tb))
                return None

        return SaverContextManager()


class FailingSetupContextManagerSaver:
    entered_saver: DummySaver | None = None
    exit_calls: list[tuple[object | None, object | None, object | None]] = []

    @classmethod
    def reset(cls) -> None:
        cls.entered_saver = None
        cls.exit_calls = []

    @classmethod
    def from_conn_string(cls, conn_string: str):
        class SetupFailingSaver(DummySaver):
            def setup(self) -> None:
                raise RuntimeError("setup failed")

        class SaverContextManager:
            def __enter__(self) -> DummySaver:
                saver = SetupFailingSaver(conn_string)
                FailingSetupContextManagerSaver.entered_saver = saver
                return saver

            def __exit__(self, exc_type, exc, tb) -> None:
                FailingSetupContextManagerSaver.exit_calls.append((exc_type, exc, tb))
                return None

        return SaverContextManager()


def test_checkpointer_factory_returns_none_when_memory_disabled() -> None:
    settings = AppSettings(memory_enabled=False)
    factory = LangGraphMySQLCheckpointerFactory(settings, saver_cls=DummySaver)

    assert factory.build() is None


def test_checkpointer_factory_builds_saver_when_memory_enabled() -> None:
    settings = AppSettings(
        memory_enabled=True,
        mysql_host="db",
        mysql_port=3306,
        mysql_user="root@example.com",
        mysql_pass="sec/ret:@",
        mysql_db="sib_experiments",
    )
    factory = LangGraphMySQLCheckpointerFactory(settings, saver_cls=DummySaver)

    saver = factory.build()

    assert saver is not None
    assert saver.setup_called is True
    assert saver.conn_string == (
        "mysql+pymysql://root%40example.com:sec%2Fret%3A%40@db:3306/"
        "sib_experiments?charset=utf8mb4"
    )


def test_checkpointer_factory_enters_context_manager_saver_and_sets_up_entered_saver() -> None:
    TrackingContextManagerSaver.reset()
    settings = AppSettings(
        memory_enabled=True,
        mysql_host="db",
        mysql_port=3306,
        mysql_user="root",
        mysql_pass="secret",
        mysql_db="sib_experiments",
    )
    factory = LangGraphMySQLCheckpointerFactory(settings, saver_cls=TrackingContextManagerSaver)

    saver = factory.build()

    assert saver is TrackingContextManagerSaver.entered_savers[0]
    assert saver is not None
    assert saver.setup_called is True
    assert TrackingContextManagerSaver.entered_conn_strings == [
        "mysql+pymysql://root:secret@db:3306/sib_experiments?charset=utf8mb4"
    ]


def test_checkpointer_factory_close_exits_active_context() -> None:
    TrackingContextManagerSaver.reset()
    settings = AppSettings(memory_enabled=True)
    factory = LangGraphMySQLCheckpointerFactory(settings, saver_cls=TrackingContextManagerSaver)

    factory.build()
    factory.close()

    assert TrackingContextManagerSaver.exit_calls == [(None, None, None)]


def test_checkpointer_factory_rebuild_closes_previous_context_before_reopening() -> None:
    TrackingContextManagerSaver.reset()
    settings = AppSettings(memory_enabled=True)
    factory = LangGraphMySQLCheckpointerFactory(settings, saver_cls=TrackingContextManagerSaver)

    first_saver = factory.build()
    second_saver = factory.build()

    assert first_saver is not None
    assert second_saver is not None
    assert first_saver is not second_saver
    assert len(TrackingContextManagerSaver.entered_savers) == 2
    assert TrackingContextManagerSaver.exit_calls == [(None, None, None)]


def test_checkpointer_factory_closes_entered_context_when_setup_raises() -> None:
    FailingSetupContextManagerSaver.reset()
    settings = AppSettings(memory_enabled=True)
    factory = LangGraphMySQLCheckpointerFactory(settings, saver_cls=FailingSetupContextManagerSaver)

    try:
        factory.build()
    except RuntimeError as exc:
        assert str(exc) == "setup failed"
    else:
        raise AssertionError("Expected setup failure")

    assert FailingSetupContextManagerSaver.entered_saver is not None
    assert FailingSetupContextManagerSaver.exit_calls == [(None, None, None)]
