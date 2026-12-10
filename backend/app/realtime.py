import asyncio
from contextlib import suppress

from fastapi import HTTPException, WebSocketDisconnect

from .security import subject
from .config import PUBLIC_DEMO, setting

clients = set()


def publish(events):
    for event, data in events:
        for queue, public in tuple(clients):
            if public and event not in {"telemetry.updated", "station.status_changed"}:
                continue
            if queue.full():
                queue.get_nowait()
            queue.put_nowait({"type": event, "data": {"station_id": data["station_id"]} if public else data})


async def stream(socket):
    origin = setting("RENDER_EXTERNAL_URL", "").rstrip("/")
    if PUBLIC_DEMO and (len(clients) >= 40 or (origin and socket.headers.get("origin") != origin)):
        await socket.close(1008)
        return
    await socket.accept()
    public = socket.query_params.get("scope") == "public"
    if not public:
        try:
            message = await asyncio.wait_for(socket.receive_json(), 5)
            subject(message.get("token", ""))
        except (HTTPException, ValueError, TimeoutError, WebSocketDisconnect, AttributeError):
            await socket.close(1008)
            return
    queue = asyncio.Queue(128)
    client = (queue, public)
    clients.add(client)
    try:
        await socket.send_json({"type": "connected"})
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), 10)
            except TimeoutError:
                event = {"type": "heartbeat"}
            await socket.send_json(event)
    except (WebSocketDisconnect, OSError, RuntimeError):
        pass
    finally:
        clients.discard(client)
        with suppress(RuntimeError, OSError):
            await socket.close()
