# AI Phone Agent with Twilio Conversation Relay

A FastAPI server that powers an AI phone agent using Twilio Conversation Relay. When someone calls the Twilio number, Conversation Relay handles speech-to-text and text-to-speech while this server connects to the OpenAI API to generate responses. The demo agent, Hoot, answers support calls for Owl Air — the fictional airline used across Twilio's tutorials.

## Prerequisites

- A [Twilio account](https://www.twilio.com/try-twilio) with a voice-capable phone number
- An [OpenAI API key](https://platform.openai.com/api-keys)
- Python 3.11+
- [ngrok](https://ngrok.com) (to expose your local server to Twilio)

## Setup

### 1. Install dependencies

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

Open `.env` and fill in your values:

| Variable | Description |
| --- | --- |
| `OPENAI_API_KEY` | Your OpenAI API key |
| `DOMAIN` | Your ngrok hostname, without `https://` (e.g. `1234abcd.ngrok.app`) |

### 3. Start ngrok

In a separate terminal:

```bash
ngrok http 8000
```

Copy the hostname from the `Forwarding` line (e.g. `1234abcd.ngrok.app`) into your `.env` as `DOMAIN`.

### 4. Run the server

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### 5. Configure your Twilio number

1. Go to the [Twilio Console](https://console.twilio.com) → Phone Numbers → Manage → Active Numbers
2. Click your voice-capable number
3. Under **Voice Configuration**, set **A call comes in** to **Webhook**
4. Enter: `https://your-ngrok-hostname.ngrok.app/twiml`
5. Set the HTTP method to **HTTP POST**
6. Click **Save configuration**

## Testing

Call your Twilio number. You should hear:

> "Thanks for calling Owl Air! I'm Hoot. I can help with flight status, baggage policy, loyalty points, or booking changes. Which of those can I help you with?"

Try asking:

- "What's the baggage policy?"
- "How do loyalty points work?"
- "Can I change my flight?"
- "When does check-in open?"
- "What's the status of flight OA205?" — triggers the `lookup_flight_status` tool
- "What's the status of flight OA318?" — returns a cancelled flight

Watch your terminal for the conversation transcript.

## How It Works

```text
Caller → Twilio Voice → Conversation Relay (STT/TTS) ⇄ This Server → OpenAI API
```

1. Twilio calls `POST /twiml` when someone dials your number
2. The response TwiML tells Twilio to open a WebSocket to `wss://{DOMAIN}/ws`
3. Conversation Relay transcribes the caller's speech (Deepgram nova-3-general) and sends a `prompt` message
4. The server sends the transcript to OpenAI and streams the response back as `text` tokens; if the model calls a tool, the server executes it and streams a follow-up response
5. Conversation Relay synthesises each token into speech (ElevenLabs) and plays it to the caller

## Project Structure

```text
.
├── main.py            # FastAPI server — TwiML endpoint + WebSocket handler
├── .env.example       # Environment variable template
├── .gitignore
├── requirements.txt
└── README.md
```
