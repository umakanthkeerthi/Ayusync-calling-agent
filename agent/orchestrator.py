import asyncio
from fastapi import WebSocket
from langchain_core.messages import HumanMessage, AIMessage

from .stt import DeepgramSTT
from .tts import DeepgramTTS
from .graph import app as langgraph_app

class VoiceOrchestrator:
    def __init__(self, websocket: WebSocket, patient_name: str, patient_id: str = "unknown", manager=None):
        self.websocket = websocket
        self.patient_name = patient_name
        self.manager = manager
        self.tts = DeepgramTTS()
        self.stt = DeepgramSTT(self.on_transcript)
        
        # Initialize LangGraph state
        self.state = {
            "messages": [],
            "patient_id": patient_id,
            "symptoms_reported": []
        }
        
    async def log_to_frontend(self, message: str):
        print(message)
        if self.manager:
            import json
            await self.manager.broadcast(json.dumps({"log": message}))
        
    async def start(self):
        """Starts the STT stream and initiates the first greeting."""
        await self.stt.start()
        # Trigger the initial greeting
        greeting_text = f"Hello! Am I speaking with {self.patient_name}? I am Ayusync, calling from your post-discharge care team."
        await self.log_to_frontend(f"Ayusync: {greeting_text}")
        self.state["messages"].append(AIMessage(content=greeting_text))
        await self.speak(greeting_text)
        
    async def process_inbound_audio(self, audio_data: bytes):
        """Pipes incoming audio from Vobiz to Deepgram STT."""
        await self.stt.process_audio(audio_data)
        
    async def on_transcript(self, transcript: str):
        """Callback fired when Deepgram STT returns a final transcript."""
        await self.log_to_frontend(f"Patient ({self.patient_name}): {transcript}")
        
        # Add to state messages
        self.state["messages"].append(HumanMessage(content=transcript))
        
        # Simulating simple LLM response for now to get the voice loop working
        from .llm import generate_response
        ai_response = generate_response(self.patient_name, "greeting", self.state["messages"])
        await self.log_to_frontend(f"Ayusync: {ai_response}")
        
        self.state["messages"].append(AIMessage(content=ai_response))
        
        # Convert AI response to audio
        await self.speak(ai_response)
        
    async def speak(self, text: str):
        """Converts text to speech and sends it back through the websocket."""
        audio_bytes = await self.tts.synthesize(text)
        if audio_bytes:
            import json, base64
            # Send JSON framed audio back to Vobiz
            b64_audio = base64.b64encode(audio_bytes).decode('utf-8')
            payload = {
                "event": "playAudio",
                "media": {
                    "contentType": "audio/x-l16",
                    "sampleRate": 8000,
                    "payload": b64_audio
                }
            }
            await self.websocket.send_text(json.dumps(payload))
            
    async def stop(self):
        """Stops the STT connection."""
        await self.stt.stop()
