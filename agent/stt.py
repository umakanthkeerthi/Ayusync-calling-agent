import os
import json
import asyncio
import websockets
from dotenv import load_dotenv

load_dotenv()

DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")

class DeepgramSTT:
    def __init__(self, on_transcript_callback, on_speech_started_callback=None):
        self.ws = None
        self.on_transcript_callback = on_transcript_callback
        self.on_speech_started_callback = on_speech_started_callback
        self.running = False
        self.receive_task = None
        
    async def start(self):
        """Starts the Deepgram Live Transcription connection."""
        # Added vad_events=true for barge-in, changed model to nova-2-phonecall, and endpointing to 500
        url = "wss://api.deepgram.com/v1/listen?model=nova-2-phonecall&smart_format=true&encoding=linear16&sample_rate=8000&channels=1&interim_results=true&endpointing=500&vad_events=true"
        headers = {
            "Authorization": f"Token {DEEPGRAM_API_KEY}"
        }
        
        self.ws = await websockets.connect(url, additional_headers=headers)
        self.running = True
        self.receive_task = asyncio.create_task(self._receive_loop())
        print("Deepgram STT connection started.")

        self.barge_in_fired = False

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
                        transcript = alternatives[0].get("transcript", "").strip()
                        # Interim results barge-in: Only interrupt if Deepgram detects actual WORDS, not just noise!
                        if transcript and not is_final and len(transcript.strip()) >= 3 and not self.barge_in_fired:
                            self.barge_in_fired = True
                            if self.on_speech_started_callback:
                                await self.on_speech_started_callback()
                                
                        # Final transcript
                        if transcript and is_final:
                            self.barge_in_fired = False # Reset for the next utterance
                            # Launch the orchestrator's processing in the background so it doesn't block the STT listening loop!
                            asyncio.create_task(self.on_transcript_callback(transcript))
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
