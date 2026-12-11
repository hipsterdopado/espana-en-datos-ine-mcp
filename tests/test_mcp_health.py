import asyncio
from contextlib import asynccontextmanager

from httpx import ASGITransport, AsyncClient

from app import ine, main

UNAVAILABLE = {"status": "ok", "mcp": "unavailable"}
READY = {"status": "ok", "mcp": "ready"}


def test_health_recovers_after_startup_failure(monkeypatch, caplog):
    attempted = asyncio.Event()

    @asynccontextmanager
    async def failing_session():
        attempted.set()
        raise RuntimeError("protected diagnostic")
        yield

    async def successful_query(intent, trace):
        from test_evaluation import RECORDINGS, Replay
        return await ine.fetch(Replay(RECORDINGS["epa"]), intent, trace)

    async def scenario():
        monkeypatch.setattr(ine, "installed", lambda: True)
        monkeypatch.setattr(ine, "session", failing_session)
        monkeypatch.setattr(ine, "query", successful_query)
        async with main.lifespan(main.app), AsyncClient(
            transport=ASGITransport(app=main.app), base_url="http://test"
        ) as client:
            await asyncio.wait_for(attempted.wait(), 1)
            assert "RuntimeError" in caplog.text
            assert "protected diagnostic" not in caplog.text
            assert (await client.get("/health")).json() == UNAVAILABLE
            response = await client.post("/api/query", json={"question": "¿Cuál fue la tasa de paro en España en 2024?"})
            assert response.json()["status"] == "ok"
            assert (await client.get("/health")).json() == READY

    main.CACHE.clear()
    main.VISITS.clear()
    try:
        asyncio.run(scenario())
    finally:
        main.CACHE.clear()
        main.VISITS.clear()


def test_slow_initialization_does_not_block_health(monkeypatch):
    from types import SimpleNamespace

    async def scenario():
        entered = asyncio.Event()
        release = asyncio.Event()
        sessions = 0

        @asynccontextmanager
        async def slow_session():
            nonlocal sessions
            sessions += 1
            entered.set()
            await release.wait()

            async def list_tools():
                return SimpleNamespace(tools=[SimpleNamespace(name=name) for name in ine.TOOLS])

            yield SimpleNamespace(list_tools=list_tools)

        monkeypatch.setattr(ine, "installed", lambda: True)
        monkeypatch.setattr(ine, "session", slow_session)

        async with main.lifespan(main.app), AsyncClient(
            transport=ASGITransport(app=main.app), base_url="http://test"
        ) as client:
            await asyncio.wait_for(entered.wait(), 1)
            replies = await asyncio.wait_for(
                asyncio.gather(*(client.get("/health") for _ in range(10))), 1
            )
            assert all(reply.json() == UNAVAILABLE for reply in replies)
            assert sessions == 1
            release.set()
            await wait_for_health(client, READY)
            assert sessions == 1

    asyncio.run(scenario())


async def wait_for_health(client, expected):
    async with asyncio.timeout(1):
        while (await client.get("/health")).json() != expected:
            await asyncio.sleep(0)


def test_absent_executable_leaves_health_unavailable(monkeypatch, caplog):
    monkeypatch.setattr(ine, "installed", lambda: False)

    @asynccontextmanager
    async def unexpected_session():
        raise AssertionError("MCP process should not be opened")
        yield

    monkeypatch.setattr(ine, "session", unexpected_session)

    async def scenario():
        async with main.lifespan(main.app), AsyncClient(
            transport=ASGITransport(app=main.app), base_url="http://test"
        ) as client:
            assert (await client.get("/health")).json() == UNAVAILABLE
            assert "executable not installed" in caplog.text

    asyncio.run(scenario())


def test_retry_requires_complete_tool_list_and_rechecks_after_success(monkeypatch, caplog):
    from types import SimpleNamespace

    async def scenario():
        retry = asyncio.Event()
        recheck = asyncio.Event()
        attempts = 0

        @asynccontextmanager
        async def session():
            nonlocal attempts
            attempts += 1
            if attempts == 2:
                await retry.wait()
            if attempts == 3:
                await recheck.wait()

            async def list_tools():
                names = ine.TOOLS if attempts == 2 else ine.TOOLS[:-1]
                return SimpleNamespace(tools=[SimpleNamespace(name=name) for name in names])

            yield SimpleNamespace(list_tools=list_tools)

        monkeypatch.setattr(ine, "installed", lambda: True)
        monkeypatch.setattr(ine, "session", session)
        monkeypatch.setattr(main, "MCP_RETRY_INTERVAL", 0.01)
        monkeypatch.setattr(main, "MCP_RECHECK_INTERVAL", 0.01)
        async with main.lifespan(main.app), AsyncClient(
            transport=ASGITransport(app=main.app), base_url="http://test"
        ) as client:
            assert (await client.get("/health")).json() == UNAVAILABLE
            assert "missing expected tools" in caplog.text
            retry.set()
            await wait_for_health(client, READY)
            recheck.set()
            await wait_for_health(client, UNAVAILABLE)

    asyncio.run(scenario())
