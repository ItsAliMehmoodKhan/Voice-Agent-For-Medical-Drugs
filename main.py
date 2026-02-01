import asyncio
import base64
import json
import os
import sys
# Provide a helpful message if 'websockets' is not installed
try:
    import websockets
except ModuleNotFoundError:
    print("Module 'websockets' not found. Install dependencies with:")
    print("  python -m pip install -r requirements.txt")
    print("Or install manually:")
    print("  python -m pip install websockets python-dotenv")
    sys.exit(1)
from dotenv import load_dotenv


load_dotenv()


def sts_connect():
    api_key = os.getenv("DEEPGRAM_API_KEY")
    if not api_key:
        raise Exception("DEEPGRAM_API_KEY not found")

    sts_ws = websockets.connect(
        "wss://agent.deepgram.com/v1/agent/converse",
        subprotocols=["token", api_key],
    )
    return sts_ws

def load_config():
    with open("config.json", "r") as f:
        return json.load(f)

async def handle_barge_in(decoded, twilio_ws, streamsid):
    if decoded["type"] == "UserStartedSpeaking":
        clear_message = {
            "event": "clear",
            "streamSid": streamsid
        }
        await twilio_ws.send(json.dumps(clear_message))


async def handle_text_message(decoded, twilio_ws, sts_ws, streamid):
    # Broadcast the decoded event to any connected UI clients
    await broadcast_to_ui({"type": "agent_event", "payload": decoded, "streamSid": streamid})

    # Example: extract any text and also send as a log to UI
    if isinstance(decoded, dict):
        text = decoded.get("text") or decoded.get("hypothesis") or decoded.get("punctuatedText")
        if text:
            await broadcast_to_ui({"type": "log", "streamSid": streamid, "message": text})

    # TODO: Handle Deepgram function-calling results here


# --- UI broadcast helpers ---
ui_clients = set()

async def broadcast_to_ui(message):
    if not ui_clients:
        return
    payload = json.dumps(message)
    dead = set()
    for ws in ui_clients:
        try:
            await ws.send(payload)
        except:
            dead.add(ws)
    for ws in dead:
        ui_clients.remove(ws)


async def sts_sender(sts_ws, audio_queue):
    print("sts_sender started")
    while True:
        chunk = await audio_queue.get()
        await sts_ws.send(chunk)


async def sts_receiver(sts_ws, twilio_ws, streamsid_queue):
    print("sts_receiver started")
    streamsid = await streamsid_queue.get()

    async for message in sts_ws:
        if type(message) is str:
            print(message)
            decoded = json.loads(message)
            await broadcast_to_ui({"type": "deepgram", "message": decoded})
            await handle_text_message(decoded, twilio_ws, sts_ws, streamsid)
            continue

        raw_mulaw = message

        media_message = {
            "event": "media",
            "streamSid": streamsid,
            "media": {"payload": base64.b64encode(raw_mulaw).decode("ascii")}
        }

        await twilio_ws.send(json.dumps(media_message))


async def twilio_receiver(twilio_ws, audio_queue, streamsid_queue):
    BUFFER_SIZE = 20 * 160
    inbuffer = bytearray(b"")

    async for message in twilio_ws:
        try:
            data = json.loads(message)
            event = data["event"]

            if event == "start":
                print("get our streamsid")
                start = data["start"]
                streamsid = start["streamSid"]
                streamsid_queue.put_nowait(streamsid)
                await broadcast_to_ui({"type": "twilio", "event": "start", "streamSid": streamsid})
            elif event == "connected":
                await broadcast_to_ui({"type": "twilio", "event": "connected"})
                continue
            elif event == "media":
                media = data["media"]
                chunk = base64.b64decode(media["payload"])
                if media["track"] == "inbound":
                    inbuffer.extend(chunk)
                    await broadcast_to_ui({"type": "twilio", "event": "media", "bytes": len(chunk)})
            elif event == "stop":
                await broadcast_to_ui({"type": "twilio", "event": "stop"})
                break

            while len(inbuffer) >= BUFFER_SIZE:
                chunk = inbuffer[:BUFFER_SIZE]
                audio_queue.put_nowait(chunk)
                inbuffer = inbuffer[BUFFER_SIZE:]
        except Exception as e:
            await broadcast_to_ui({"type": "error", "message": str(e)})
            break


async def twilio_handler(twilio_ws):
    audio_queue = asyncio.Queue()
    streamsid_queue = asyncio.Queue()

    async with sts_connect() as sts_ws:
        config_message = load_config()
        await sts_ws.send(json.dumps(config_message))


        await asyncio.wait(
            [
                asyncio.ensure_future(sts_sender(sts_ws, audio_queue)),
                asyncio.ensure_future(sts_receiver(sts_ws,twilio_ws, streamsid_queue)),
                asyncio.ensure_future(twilio_receiver(twilio_ws, audio_queue, streamsid_queue)),
            ]
        )


        await twilio_ws.close()


# --- UI websocket handler and router ---
async def ui_handler(ws, path):
    ui_clients.add(ws)
    print("UI client connected")
    await ws.send(json.dumps({"type": "status", "message": "connected"}))
    try:
        async for message in ws:
            try:
                data = json.loads(message)
                action = data.get("action")
                if action == "get_config":
                    cfg = load_config()
                    await ws.send(json.dumps({"type": "config", "config": cfg}))
                elif action == "update_config":
                    cfg = data.get("config")
                    if cfg:
                        with open("config.json", "w") as f:
                            json.dump(cfg, f, indent=2)
                        await ws.send(json.dumps({"type": "config_updated", "config": cfg}))
                        await broadcast_to_ui({"type": "config_updated", "config": cfg})
                else:
                    await ws.send(json.dumps({"type": "error", "message": "unknown action"}))
            except Exception as e:
                await ws.send(json.dumps({"type": "error", "message": str(e)}))
    finally:
        ui_clients.remove(ws)
        print("UI client disconnected")


async def dispatch_handler(ws, path):
    if path == "/twilio":
        await twilio_handler(ws)
    elif path == "/ui":
        await ui_handler(ws, path)
    else:
        await ws.send(json.dumps({"type": "error", "message": "unknown path"}))
        await ws.close()


async def main():
    await websockets.serve(dispatch_handler, "localhost", 5000)
    print("Started server.")
    await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())

