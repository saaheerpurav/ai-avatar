import asyncio
import os
import azure.cognitiveservices.speech as speechsdk
from fastapi import FastAPI, UploadFile, File, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import requests
import dotenv

dotenv.load_dotenv()

# uvicorn main:app --reload

SPEECH_KEY            = os.environ.get("SPEECH_KEY", "")
SPEECH_REGION         = os.environ.get("SPEECH_REGION", "eastus")
OPENAI_KEY            = os.environ.get("OPENAI_API_KEY", "")
AZURE_SPEECH_KEY      = os.environ.get("AZURE_SPEECH_KEY", SPEECH_KEY)
AZURE_SPEECH_ENDPOINT = os.environ.get("AZURE_SPEECH_ENDPOINT", "")

SYSTEM_PROMPT = """You are Mia, an AI assistant. Be concise — 1-3 sentences max. Speak naturally."""

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class ChatRequest(BaseModel):
    message: str


@app.post("/chat")
def chat(req: ChatRequest):
    resp = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {OPENAI_KEY}", "Content-Type": "application/json"},
        json={
            "model": "gpt-4o-mini",
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user",   "content": req.message},
            ],
            "max_tokens": 120,
        },
        timeout=15,
    )
    resp.raise_for_status()
    return {"response": resp.json()["choices"][0]["message"]["content"].strip()}


@app.websocket("/stt-ws")
async def stt_ws(client_ws: WebSocket):
    await client_ws.accept()
    loop = asyncio.get_event_loop()

    speech_config = speechsdk.SpeechConfig(
        subscription=AZURE_SPEECH_KEY,
        endpoint=AZURE_SPEECH_ENDPOINT,
    )
    fmt = speechsdk.audio.AudioStreamFormat(samples_per_second=16000, bits_per_sample=16, channels=1)
    push_stream = speechsdk.audio.PushAudioInputStream(stream_format=fmt)
    audio_config = speechsdk.audio.AudioConfig(stream=push_stream)
    recognizer = speechsdk.SpeechRecognizer(speech_config=speech_config, audio_config=audio_config)

    def send(payload):
        asyncio.run_coroutine_threadsafe(client_ws.send_json(payload), loop)

    def on_recognizing(evt):
        if evt.result.text:
            send({"type": "partial", "text": evt.result.text})

    def on_recognized(evt):
        if evt.result.reason == speechsdk.ResultReason.RecognizedSpeech and evt.result.text:
            send({"type": "final", "text": evt.result.text})

    recognizer.recognizing.connect(on_recognizing)
    recognizer.recognized.connect(on_recognized)
    recognizer.start_continuous_recognition_async()

    try:
        while True:
            data = await client_ws.receive_bytes()
            push_stream.write(data)
    except WebSocketDisconnect:
        pass
    finally:
        recognizer.stop_continuous_recognition_async()
        push_stream.close()


@app.get("/ice-token")
def ice_token():
    url = f"https://{SPEECH_REGION}.tts.speech.microsoft.com/cognitiveservices/avatar/relay/token/v1"
    resp = requests.get(url, headers={"Ocp-Apim-Subscription-Key": SPEECH_KEY})
    resp.raise_for_status()
    return resp.json()


@app.get("/", response_class=HTMLResponse)
def index():
    with open("index.html", "r", encoding="utf-8") as f:
        html = f.read()
    html = html.replace("INJECT_KEY", SPEECH_KEY).replace("INJECT_REGION", SPEECH_REGION)
    return Response(content=html, media_type="text/html", headers={"Cache-Control": "no-store"})
