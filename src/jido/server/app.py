"""Build the FastAPI app around the parts of jido.startup.

`create_app` takes ready-made parts, so a test can pass fakes.
`create_started_app` builds the real parts first; it takes no
arguments, because uvicorn's --factory option calls it with none
(design doc 11.8).
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from ..startup import AppParts, start
from .routes import router


def create_app(parts: AppParts) -> FastAPI:
    """Return the app that serves the routes with these parts.

    The app enters the card pool when the server starts and leaves it
    when the server stops, so one pool serves every request (design
    doc 11.5). A pool cannot be used again after that, so each app
    needs parts of its own.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        with parts.pool:
            yield

    app = FastAPI(lifespan=lifespan)
    # The routes read the parts from here (routes.app_parts).
    app.state.parts = parts
    app.include_router(router)
    return app


def create_started_app() -> FastAPI:
    """Run the startup steps and return the app with the real parts.

    An error of jido.startup.start propagates and stops the server
    before it opens its port.
    """
    return create_app(start())
