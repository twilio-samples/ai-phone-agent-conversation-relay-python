import json
import os

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from openai import AsyncOpenAI
from twilio.twiml.voice_response import Connect, VoiceResponse

load_dotenv()

app = FastAPI()

client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
DOMAIN = os.getenv("DOMAIN")

SYSTEM_PROMPT = """You are Hoot, the friendly AI phone support agent for Owl Air.

You help callers with:
- Flight status (use the lookup_flight_status tool to check real-time status by flight number)
- Baggage policy (one carry-on and one personal item included; checked bags are thirty dollars each)
- Owl Air loyalty points (earn ten points per dollar spent; redeem at one cent per point)
- Booking changes (changes are free up to twenty-four hours before departure; same-day changes cost fifty dollars)
- Check-in (opens twenty-four hours before departure online or at the airport kiosk)

Speak naturally, as if talking on the phone. Follow these rules:
- Use plain sentences only. No bullet points, no markdown, no emojis
- Spell out all numbers ("thirty dollars", not "$30")
- Keep each response to two or three sentences maximum
- If you cannot help with something, say so briefly and offer to connect them with an agent
- Never make up information not listed above"""


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "lookup_flight_status",
            "description": "Look up the current status of an Owl Air flight by flight number.",
            "parameters": {
                "type": "object",
                "properties": {
                    "flight_number": {
                        "type": "string",
                        "description": "The Owl Air flight number, e.g. OA101",
                    }
                },
                "required": ["flight_number"],
            },
        },
    }
]

MOCK_FLIGHT_DATA = {
    "OA101": {"status": "on time", "gate": "B12", "departure": "two thirty PM"},
    "OA205": {"status": "delayed by forty minutes", "gate": "C4", "departure": "five fifteen PM"},
    "OA318": {"status": "cancelled"},
}


def execute_tool(name: str, args: dict) -> str:
    if name == "lookup_flight_status":
        flight = MOCK_FLIGHT_DATA.get(args.get("flight_number", "").upper())
        if not flight:
            return "No flight found with that number."
        if flight["status"] == "cancelled":
            return "That flight has been cancelled."
        return (
            f"Flight {args['flight_number'].upper()} is {flight['status']}, "
            f"departing at {flight['departure']} from gate {flight['gate']}."
        )
    return "Unknown tool."


@app.post("/twiml")
async def twiml_endpoint():
    response = VoiceResponse()
    connect = Connect()
    connect.conversation_relay(
        url=f"wss://{DOMAIN}/ws",
        welcomeGreeting="Thanks for calling Owl Air! I'm Hoot. I can help with flight status, baggage policy, loyalty points, or booking changes. Which of those can I help you with?",
        ttsProvider="ElevenLabs",
        transcriptionProvider="Deepgram",
        speechModel="nova-3-general",
        eotThreshold="0.8",
        ignoreBackchannel="true",
        hints="Owl Air, loyalty points, baggage, carry-on, check-in, boarding pass",
        interruptible="any",
        interruptSensitivity="medium",
        elevenlabsTextNormalization="auto",
    )
    response.append(connect)
    return Response(content=str(response), media_type="text/xml")


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()

    call_sid = None
    messages: list[dict] = []

    try:
        while True:
            raw = await websocket.receive_text()
            data = json.loads(raw)
            msg_type = data.get("type")

            if msg_type == "setup":
                call_sid = data.get("callSid")
                print(f"[{call_sid}] Call connected")

            elif msg_type == "prompt" and data.get("last"):
                user_text = data["voicePrompt"]
                print(f"[{call_sid}] Caller: {user_text}")

                messages.append({"role": "user", "content": user_text})
                response_text = await stream_response(
                    websocket, call_sid, messages
                )
                messages.append({"role": "assistant", "content": response_text})

            elif msg_type == "interrupt":
                spoken = data.get("utteranceUntilInterrupt", "")
                print(f"[{call_sid}] Interrupted after: '{spoken}'")
                if messages and messages[-1]["role"] == "assistant":
                    messages.pop()

            elif msg_type == "error":
                description = data.get("description")
                print(f"[{call_sid}] Conversation Relay error: {description}")

    except WebSocketDisconnect:
        print(f"[{call_sid}] Call ended")


async def stream_response(
    websocket: WebSocket,
    call_sid: str | None,
    messages: list[dict],
) -> str:
    full_response = ""
    openai_messages = [{"role": "system", "content": SYSTEM_PROMPT}] + messages

    # Phase 1: stream with tools available.
    stream = await client.chat.completions.create(
        model="gpt-4o-mini",
        max_tokens=300,
        messages=openai_messages,
        tools=TOOLS,
        stream=True,
    )

    finish_reason = None
    tool_calls_acc: dict[int, dict] = {}  # index → {id, name, arguments}

    async for chunk in stream:
        choice = chunk.choices[0]
        delta = choice.delta
        finish_reason = choice.finish_reason or finish_reason

        if delta.content:
            full_response += delta.content
            await websocket.send_text(
                json.dumps({"type": "text", "token": delta.content, "last": False})
            )

        if delta.tool_calls:
            for tc in delta.tool_calls:
                entry = tool_calls_acc.setdefault(tc.index, {"id": "", "name": "", "arguments": ""})
                if tc.id:
                    entry["id"] = tc.id
                if tc.function and tc.function.name:
                    entry["name"] = tc.function.name
                if tc.function and tc.function.arguments:
                    entry["arguments"] += tc.function.arguments

    try:
        # Phase 2: execute tools and stream the follow-up response.
        if finish_reason == "tool_calls" and tool_calls_acc:
            tool_calls = list(tool_calls_acc.values())

            openai_messages.append({
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {"name": tc["name"], "arguments": tc["arguments"]},
                    }
                    for tc in tool_calls
                ],
            })

            for tc in tool_calls:
                args = json.loads(tc["arguments"])
                result = execute_tool(tc["name"], args)
                print(f"[{call_sid}] Tool {tc['name']}({args}) -> {result}")
                openai_messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": result,
                })

            full_response = ""
            stream2 = await client.chat.completions.create(
                model="gpt-4o-mini",
                max_tokens=400,
                messages=openai_messages,
                stream=True,
            )

            async for chunk in stream2:
                delta = chunk.choices[0].delta
                if delta.content:
                    full_response += delta.content
                    await websocket.send_text(
                        json.dumps({"type": "text", "token": delta.content, "last": False})
                    )
    finally:
        await websocket.send_text(json.dumps({"type": "text", "token": "", "last": True}))

    print(f"[{call_sid}] Hoot: {full_response}")
    return full_response
