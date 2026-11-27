# SPDX-FileCopyrightText: 2026 Michelle Antunes
# SPDX-License-Identifier: AGPL-3.0-or-later
import asyncio
from contextlib import asynccontextmanager
from threading import Event

from fastapi import FastAPI
from nc_py_api import AsyncNextcloudApp, NextcloudApp
from nc_py_api.ex_app import AppAPIAuthMiddleware, LogLvl, run_app, set_handlers

from ex_app.lib.handler import handle_task
from ex_app.lib.provider import PROVIDER, TASK_TYPE

POLL_SECONDS = 5

app_enabled = Event()
RUNNING: set[asyncio.Task] = set()  # strong references, the event loop only keeps weak ones


async def poll_loop() -> None:
    nc = AsyncNextcloudApp()
    await nc.log(LogLvl.INFO, "office_docgen: task polling started")
    while True:
        if not app_enabled.is_set():
            await asyncio.sleep(POLL_SECONDS)
            continue
        try:
            response = await nc.providers.task_processing.next_task([PROVIDER.id], [TASK_TYPE.id])
        except Exception as e:  # noqa: BLE001 - the loop must survive any error
            await nc.log(LogLvl.WARNING, f"office_docgen: could not fetch the next task: {e}")
            await asyncio.sleep(POLL_SECONDS)
            continue
        if not response or "task" not in response:
            await asyncio.sleep(POLL_SECONDS)
            continue
        # A task of its own per request: one failing task must not stop the loop.
        running = asyncio.create_task(handle_task(response["task"], AsyncNextcloudApp()))
        RUNNING.add(running)
        running.add_done_callback(RUNNING.discard)


async def enabled_handler(enabled: bool, nc: AsyncNextcloudApp) -> str:
    if enabled:
        await nc.providers.task_processing.register(PROVIDER, TASK_TYPE)
        app_enabled.set()
        await nc.log(LogLvl.INFO, f"office_docgen: enabled, task type {TASK_TYPE.id}")
    else:
        app_enabled.clear()
        await nc.providers.task_processing.unregister(PROVIDER.id)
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

if __name__ == "__main__":
    run_app("main:APP", log_level="trace")
