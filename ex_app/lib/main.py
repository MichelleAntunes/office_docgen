# SPDX-FileCopyrightText: 2026 Michelle Antunes
# SPDX-License-Identifier: AGPL-3.0-or-later
import asyncio
from contextlib import asynccontextmanager
from threading import Event

from fastapi import FastAPI
from nc_py_api import AsyncNextcloudApp, NextcloudApp
from nc_py_api.ex_app import AppAPIAuthMiddleware, LogLvl, run_app, set_handlers

from ex_app.lib.handler import handle_task
from ex_app.lib.provider import PROVIDERS

POLL_SECONDS = 5

app_enabled = Event()
WAKE = asyncio.Event()  # set by Nextcloud's /trigger call: a task is waiting, no need to sleep
RUNNING: set[asyncio.Task] = set()  # strong references, the event loop only keeps weak ones


async def _sleep_or_wake() -> None:
    """Wait for the next poll, or until Nextcloud announces a task through /trigger."""
    try:
        await asyncio.wait_for(WAKE.wait(), POLL_SECONDS)
    except asyncio.TimeoutError:
        pass
    WAKE.clear()


async def poll_loop() -> None:
    nc = AsyncNextcloudApp()
    await nc.log(LogLvl.INFO, "office_docgen: task polling started")
    while True:
        if not app_enabled.is_set():
            await _sleep_or_wake()
            continue
        try:
            response = await nc.providers.task_processing.next_task(
                [provider.id for provider, _ in PROVIDERS], [task_type.id for _, task_type in PROVIDERS]
            )
        except Exception as e:  # noqa: BLE001 - the loop must survive any error
            await nc.log(LogLvl.WARNING, f"office_docgen: could not fetch the next task: {e}")
            await _sleep_or_wake()
            continue
        if not response or "task" not in response:
            await _sleep_or_wake()
            continue
        # A task of its own per request: one failing task must not stop the loop.
        running = asyncio.create_task(handle_task(response["task"], AsyncNextcloudApp()))
        RUNNING.add(running)
        running.add_done_callback(RUNNING.discard)


async def enabled_handler(enabled: bool, nc: AsyncNextcloudApp) -> str:
    if enabled:
        for provider, task_type in PROVIDERS:
            await nc.providers.task_processing.register(provider, task_type)
        app_enabled.set()
        await nc.log(LogLvl.INFO, "office_docgen: enabled, task types " + ", ".join(t.id for _, t in PROVIDERS))
    else:
        app_enabled.clear()
        for provider, _ in PROVIDERS:
            await nc.providers.task_processing.unregister(provider.id)
        await nc.log(LogLvl.INFO, "office_docgen: disabled")
    return ""


@asynccontextmanager
async def lifespan(app: FastAPI):
    set_handlers(app, enabled_handler)
    if NextcloudApp().enabled_state:
        app_enabled.set()
    poller = asyncio.create_task(poll_loop())
    yield
    poller.cancel()


APP = FastAPI(lifespan=lifespan)
APP.add_middleware(AppAPIAuthMiddleware)


@APP.post("/trigger")
async def trigger(providerId: str = "") -> dict:  # noqa: N803 - the name is fixed by Nextcloud
    """Nextcloud calls this when a task for one of our providers was scheduled."""
    WAKE.set()
    return {}

if __name__ == "__main__":
    run_app("main:APP", log_level="trace")
