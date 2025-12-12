import asyncio
import csv
import random
from pathlib import Path
from typing import List, Dict, Optional

import socketio
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

from scraper import fetch_all_quotes


QUOTES: List[Dict[str, str]] = []
CSV_PATH = Path("quotes.csv")

sio = socketio.AsyncServer(
    async_mode="asgi",
    cors_allowed_origins="*",
    logger=False,
    engineio_logger=False,
)
api = FastAPI(title="Quotes Dashboard", version="1.0.0")

scraper_task: Optional[asyncio.Task] = None
emitter_task: Optional[asyncio.Task] = None


@api.get("/quotes")
async def list_quotes() -> List[Dict[str, str]]:
    return QUOTES


@api.get("/")
async def root():
    return RedirectResponse(url="/static/index.html")


async def scrape_loop() -> None:
    """Periodically scrape quotes and keep them in memory + CSV."""
    while True:
        try:
            quotes = await fetch_all_quotes()
            if quotes:
                QUOTES.clear()
                QUOTES.extend(quotes)
                persist_quotes_csv(quotes)
                print(f"[scraper] Updated quotes: {len(quotes)}")
            else:
                print("[scraper] No quotes fetched.")
        except Exception as exc:  # noqa: BLE001
            print(f"[scraper] Error: {exc}")
        await asyncio.sleep(10)


async def emit_loop() -> None:
    """Send a random quote to all connected clients every 10 seconds."""
    while True:
        await asyncio.sleep(10)
        if not QUOTES:
            continue
        quote = random.choice(QUOTES)
        await sio.emit("quote", quote)


def persist_quotes_csv(quotes: List[Dict[str, str]]) -> None:
    """Persist quotes to CSV for optional inspection."""
    with CSV_PATH.open("w", newline="", encoding="utf-8") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=["text", "author"])
        writer.writeheader()
        writer.writerows(quotes)


@api.on_event("startup")
async def on_startup() -> None:
    global scraper_task, emitter_task
    scraper_task = asyncio.create_task(scrape_loop())
    emitter_task = asyncio.create_task(emit_loop())


@api.on_event("shutdown")
async def on_shutdown() -> None:
    for task in (scraper_task, emitter_task):
        if task:
            task.cancel()
    await asyncio.gather(*(t for t in (scraper_task, emitter_task) if t), return_exceptions=True)


@sio.event
async def connect(sid, environ):
    print(f"[socket] Client connected: {sid}")


@sio.event
async def disconnect(sid):
    print(f"[socket] Client disconnected: {sid}")


app = socketio.ASGIApp(
    sio,
    other_asgi_app=api,
    static_files={"/static": "static"},
    socketio_path="socket.io",
)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server:app", host="0.0.0.0", port=8002, reload=True)

