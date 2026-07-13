# AI Phone Agent with Twilio Conversation Relay

A FastAPI server that powers an AI phone agent using Twilio Conversation Relay, connecting callers to an OpenAI-backed support agent via real-time speech-to-text and text-to-speech.

## Environment Variables

Copy `.env.example` to `.env`. Never commit `.env`.

```bash
cp .env.example .env
```

| Variable | Where to find | Format |
| -------- | ------------- | ------ |
| `OPENAI_API_KEY` | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) | Starts with `sk-` |
| `DOMAIN` | The hostname shown on the `Forwarding` line after running `ngrok http 8000` | No protocol prefix, e.g. `1234abcd.ngrok.app` |

## Commands

```bash
# Install
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Expose webhooks locally
# Requires ngrok — install and authenticate at https://ngrok.com before running
ngrok http 8000
# Copy the hostname (e.g. 1234abcd.ngrok.app) into .env as DOMAIN
# Then configure your Twilio number's webhook to https://<DOMAIN>/twiml (HTTP POST)

# Run
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

## Project Structure

```
main.py          # FastAPI app — POST /twiml + WebSocket /ws handler
.env.example     # Environment variable template
requirements.txt # Python dependencies
```

## Agent Boundaries

**Always:**
- Confirm `.env` is configured before running any command
- Use the Environment Variables section to guide the user to each credential — don't ask them to find values without direction
- Confirm ngrok is running and `DOMAIN` is set before starting the server
- Confirm the app is running before asking the user to test it

**Never:**
- Run the app with missing or placeholder credentials
- Hardcode credentials or phone numbers in source files
- Skip the `cp .env.example .env` step

## Verify It's Working

Call the Twilio phone number configured with the `/twiml` webhook. You should hear:

> "Thanks for calling Owl Air! I'm Hoot. I can help with flight status, baggage policy, loyalty points, or booking changes. Which of those can I help you with?"

Watch the terminal for the live conversation transcript. Try asking "What's the status of flight OA205?" to trigger the flight lookup tool.

## Twilio Resources

- [Twilio Console](https://console.twilio.com) — credentials, phone numbers, webhook configuration
- [Conversation Relay docs](https://www.twilio.com/docs/voice/conversation-relay)
- [Python Helper Library](https://www.twilio.com/docs/libraries/python)
