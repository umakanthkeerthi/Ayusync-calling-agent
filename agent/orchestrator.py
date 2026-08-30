import asyncio
from fastapi import WebSocket
from langchain_core.messages import HumanMessage, AIMessage

from .stt import DeepgramSTT
from .tts import EdgeTTS
from .graph import app as langgraph_app

class VoiceOrchestrator:
    def __init__(self, websocket: WebSocket, patient_name: str, agent_instruction: str = "Perform a general health checkup.", patient_id: str = "unknown", manager=None, callback_url: str = None, call_id: str = None, active_calls: dict = None):
        self.websocket = websocket
        self.patient_name = patient_name
        self.agent_instruction = agent_instruction
        self.manager = manager
        self.callback_url = callback_url
        self.call_id = call_id
        self.active_calls = active_calls
        self.tts = EdgeTTS()
        self.is_interrupted = False
        self.stt = DeepgramSTT(self.on_transcript, self.on_speech_started)
        
        # Initialize LangGraph state
        self.state = {
            "messages": [],
            "patient_id": patient_id,
            "symptoms_reported": []
        }
        
    async def on_speech_started(self):
        """Callback fired the exact millisecond the user starts speaking."""
        self.is_interrupted = True
        await self.log_to_frontend("System: Detected user speech, interrupting AI...")
        
        # Instantly kill audio playback on the telephony network
        import json
        clear_payload = {"event": "clearAudio"}
        await self.websocket.send_text(json.dumps(clear_payload))
        
    async def log_to_frontend(self, message: str):
        # Optional: Print to terminal as well (ignoring unicode chars that cause charmap crashes on Windows)
        try:
            print(message.encode('ascii', 'ignore').decode('ascii'))
        except:
            pass
        if self.manager:
            import json
            await self.manager.broadcast(json.dumps({"log": message}))
        
    async def start(self):
        """Starts the STT stream and initiates the first greeting."""
        import time
        t0 = time.time()
        await self.log_to_frontend("System: Starting orchestrator...")
        
        # Start STT in the background so it doesn't block the TTS greeting!
        asyncio.create_task(self.stt.start())
        t1 = time.time()
        await self.log_to_frontend(f"System: STT connecting in background ({t1 - t0:.2f}s)")
        
        # Trigger the initial greeting in chunks for ultra-low latency TTS
        await self.log_to_frontend(f"Ayusync: Hello! Am I speaking with {self.patient_name}? I am Ayusync, calling from your post-discharge care team.")
        self.state["messages"].append(AIMessage(content=f"Hello! Am I speaking with {self.patient_name}? I am Ayusync, calling from your post-discharge care team."))
        
        await self.speak("Hello!")
        t2 = time.time()
        await self.log_to_frontend(f"System: First TTS chunk sent in {t2 - t1:.2f}s")
        
        await self.speak(f"Am I speaking with {self.patient_name}?")
        t3 = time.time()
        await self.log_to_frontend(f"System: Second TTS chunk sent in {t3 - t2:.2f}s")
        
        await self.speak("I am Ayusync, calling from your post-discharge care team.")
        t4 = time.time()
        await self.log_to_frontend(f"System: Third TTS chunk sent in {t4 - t3:.2f}s (Total greeting time: {t4 - t0:.2f}s)")
        
    async def process_inbound_audio(self, audio_data: bytes):
        """Pipes incoming audio from Vobiz to Deepgram STT."""
        await self.stt.process_audio(audio_data)
        
    async def on_transcript(self, transcript: str):
        """Callback fired when Deepgram STT returns a final transcript."""
        # Reset the interrupted flag now that we are processing their complete thought
        self.is_interrupted = False
        
        await self.log_to_frontend(f"Patient ({self.patient_name}): {transcript}")
        
        # Add to state messages
        self.state["messages"].append(HumanMessage(content=transcript))
        
        # Simulating simple LLM response for now to get the voice loop working
        from .llm import generate_response_stream
        
        full_response = ""
        current_sentence = ""
        import re
        
        try:
            async for chunk in generate_response_stream(self.patient_name, "greeting", self.state["messages"], self.agent_instruction):
                if self.is_interrupted:
                    await self.log_to_frontend("System: AI thought process canceled due to interruption.")
                    break
                    
                current_sentence += chunk
                full_response += chunk
                
                # If we hit a sentence boundary (., !, ?), speak the sentence immediately
                if re.search(r'[.!?]\s*$', current_sentence):
                    sentence = current_sentence.strip()
                    if sentence:
                        await self.speak(sentence)
                    current_sentence = ""
                    
            # Speak any remaining text if not interrupted
            if not self.is_interrupted and current_sentence.strip():
                await self.speak(current_sentence.strip())
                
        except Exception as e:
            await self.log_to_frontend(f"System: LLM Stream Error: {e}")
            
        if full_response:
            await self.log_to_frontend(f"Ayusync: {full_response}")
            self.state["messages"].append(AIMessage(content=full_response))
        
    async def speak(self, text: str):
        """Converts text to speech and sends it back through the websocket."""
        if self.is_interrupted:
            return
            
        audio_bytes = await self.tts.synthesize(text)
        if self.is_interrupted:
            return
            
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
        """Stops the STT connection and triggers the webhook."""
        await self.stt.stop()
        
        if (self.callback_url or (self.call_id and self.active_calls is not None)) and self.state["messages"]:
            await self.log_to_frontend(f"System: Generating call summary...")
            
            # Generate transcript string
            transcript_lines = []
            for msg in self.state["messages"]:
                if isinstance(msg, HumanMessage):
                    transcript_lines.append(f"{self.patient_name}: {msg.content}")
                elif isinstance(msg, AIMessage):
                    transcript_lines.append(f"Ayusync: {msg.content}")
            
            transcript_text = "\n".join(transcript_lines)
            
            # Generate summary
            from .llm import generate_call_summary
            try:
                summary = await generate_call_summary(transcript_text)
                
                payload = {
                    "patient_name": self.patient_name,
                    "status": "completed",
                    "summary": summary,
                    "transcript": [{"speaker": "Patient" if isinstance(m, HumanMessage) else "Ayusync", "text": m.content} for m in self.state["messages"]]
                }
                
                if self.call_id and self.active_calls is not None and self.call_id in self.active_calls:
                    if not self.active_calls[self.call_id].done():
                        self.active_calls[self.call_id].set_result(payload)
                    await self.log_to_frontend(f"System: Successfully resolved API Future for call_id {self.call_id}")

                if self.callback_url:
                    import httpx
                    async with httpx.AsyncClient() as client:
                        await client.post(self.callback_url, json=payload, timeout=10.0)
                    await self.log_to_frontend(f"System: Successfully sent call summary to webhook {self.callback_url}")
            except Exception as e:
                await self.log_to_frontend(f"System: Failed to generate summary or send webhook: {e}")

