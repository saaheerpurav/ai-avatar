# MIA - Multimodal Interactive Avatar

![Mia avatar preview](preview.png)

A browser-based AI avatar that listens to your voice, thinks with GPT-4o, and responds through a talking 3D avatar rendered in real time.

## Architecture

```
Browser                          Server (FastAPI)              External Services
-------                          ----------------              -----------------
                                                               Azure Cognitive Services
WebRTC (video+audio) <---------> /ice-token  <--------------> Avatar TTS + WebRTC relay
                                                               (avatar rendering)

Mic (PCM16, 16kHz)               /stt-ws
AudioContext -----------------> PushAudioInputStream
ScriptProcessor                 Azure SpeechRecognizer ------> Azure STT
                 <-- partial/final JSON --                     (real-time transcription)

fetch POST ----------------------> /chat  ------------------>  OpenAI gpt-4o-mini
          <-- response text -----                              (LLM response)
```

### Request flow

1. User presses the mic button.
2. The browser opens a WebSocket to `/stt-ws` and starts streaming raw PCM16 audio frames at 16 kHz.
3. The server feeds those frames into an Azure `PushAudioInputStream`. The Azure `SpeechRecognizer` fires:
   - `recognizing` events mid-speech -> `{"type": "partial", "text": "..."}` sent back to the browser, displayed in real time.
   - `recognized` event when the user stops talking -> `{"type": "final", "text": "..."}` sent back.
4. On the `final` event the browser closes the WebSocket (Azure billing stops) and POSTs the transcript to `/chat`.
5. The server calls OpenAI `gpt-4o-mini` and returns the response text.
6. The browser calls `synthesizer.speakTextAsync()` via the Azure Speech SDK, which sends the text to the avatar synthesizer over the existing WebRTC connection.
7. The avatar speaks. A red pulsing ring shows while it is speaking, a green ring while the mic is active.

### Why Azure STT instead of OpenAI Whisper

Whisper (and OpenAI's Realtime API) only transcribe after a full audio chunk is committed. Azure's continuous recognition fires `recognizing` events word-by-word while you are still talking, giving true real-time visual feedback.

### Cost model

Azure STT is billed per audio hour. The WebSocket is opened only when the mic button is pressed and closed immediately after the utterance is recognized. At idle the app uses zero STT quota.

---

## Files

| File | Purpose |
|------|---------|
| `main.py` | FastAPI server. Hosts the page, proxies chat to OpenAI, runs the Azure STT WebSocket, and fetches the ICE relay token. |
| `index.html` | Single-page frontend. Avatar video via WebRTC, mic capture via Web Audio API, UI state machine. |
| `requirements.txt` | Python dependencies. |
| `stt_live.py` | Standalone Azure STT test script using the local microphone. Run this to verify Azure credentials independently. |

---

## Setup

### Requirements

- Python 3.10+
- An Azure Cognitive Services Speech resource
- An OpenAI API key

### Environment variables

Create a `.env` file in the project root:

```
SPEECH_KEY=<azure-speech-key>
SPEECH_REGION=eastus
AZURE_SPEECH_KEY=<azure-speech-key>
AZURE_SPEECH_ENDPOINT=https://<your-resource>.cognitiveservices.azure.com/
OPENAI_API_KEY=<openai-key>
```

`SPEECH_KEY` and `AZURE_SPEECH_KEY` can be the same key. `SPEECH_KEY` is used for the avatar WebRTC relay token; `AZURE_SPEECH_KEY` is used for STT.

### Install and run

```bash
pip install -r requirements.txt
uvicorn main:app --reload
```

Open `http://localhost:8000` in a browser.

---

## Usage

- Wait for the avatar to connect and greet you (takes a few seconds on first load).
- Press the mic button to start speaking. The green ring and real-time transcript confirm the mic is active.
- Stop speaking. Azure detects the silence, finalizes the transcript, and the app sends it to the LLM.
- The avatar responds. The red ring shows while it is speaking.
- Press the mic button again at any time to cancel listening.
