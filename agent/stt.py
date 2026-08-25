import os
import json
import asyncio
import websockets
from dotenv import load_dotenv

load_dotenv()

DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")

class DeepgramSTT:
    def __init__(self, on_transcript_callback):
        self.ws = None
        self.on_transcript_callback = on_transcript_callback
        self.running = False
        self.receive_task = None
        
    async def start(self):
        """Starts the Deepgram Live Transcription connection."""
        url = "wss://api.deepgram.com/v1/listen?model=nova-2&smart_format=true&encoding=linear16&sample_rate=8000&channels=1&interim_results=true&endpointing=300"
        headers = {
            "Authorization": f"Token {DEEPGRAM_API_KEY}"
        }
        
        self.ws = await websockets.connect(url, additional_headers=headers)
        self.running = True
        self.receive_task = asyncio.create_task(self._receive_loop())
        print("Deepgram STT connection started.")

    async def _receive_loop(self):
        try:
            while self.running:
                message = await self.ws.recv()
                data = json.loads(message)
                
                # Check if we have a transcript
                if data.get("type") == "Results":
                    is_final = data.get("is_final", False)
                    alternatives = data.get("channel", {}).get("alternatives", [])
                    if alternatives:
                        transcript = alternatives[0].get("transcript", "")
                        if transcript and is_final:
                            await self.on_transcript_callback(transcript)
        except Exception as e:
            if self.running:
                print(f"Deepgram STT Error: {e}")

    async def process_audio(self, audio_chunk: bytes):
        """Sends raw audio chunk to Deepgram."""
        if self.ws and self.running:
            await self.ws.send(audio_chunk)
            
    async def stop(self):
        """Closes the connection."""
        self.running = False
        if self.receive_task:
            self.receive_task.cancel()
        if self.ws:
            # Send CloseStream message
            await self.ws.send(json.dumps({"type": "CloseStream"}))
            await self.ws.close()
            print("Deepgram STT connection closed.")
