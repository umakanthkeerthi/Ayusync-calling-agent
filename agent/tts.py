import os
import httpx
import base64
import asyncio
import subprocess
from dotenv import load_dotenv

load_dotenv()

SARVAM_API_KEY = os.getenv("SARVAM_API_KEY")

class EdgeTTS:
    def __init__(self):
        self.url = "https://api.sarvam.ai/text-to-speech"
        self.headers = {
            "api-subscription-key": SARVAM_API_KEY,
            "Content-Type": "application/json"
        }
        self.client = httpx.AsyncClient(timeout=10.0)
        self.language_code = "en-IN"
        self.speaker = "priya"

    async def synthesize(self, text: str) -> bytes:
        if not text.strip():
            return b""
            
        payload = {
            "inputs": [text],
            "target_language_code": self.language_code,
            "speaker": self.speaker,
            "pace": 1.05,
            "speech_sample_rate": 8000,
            "enable_preprocessing": True,
            "model": "bulbul:v3"
        }
            
        try:
            response = await self.client.post(self.url, headers=self.headers, json=payload)
            response.raise_for_status()
            
            data = response.json()
            audios = data.get("audios", [])
            if not audios:
                return b""
                
            audio_b64 = audios[0]
            raw_audio_bytes = base64.b64decode(audio_b64)
            
            process = subprocess.run(
                ["ffmpeg", "-i", "pipe:0", "-f", "s16le", "-acodec", "pcm_s16le", "-ar", "8000", "-ac", "1", "pipe:1"],
                input=raw_audio_bytes,
                capture_output=True,
                check=False
            )
            
            return process.stdout
            
        except Exception as e:
            error_msg = str(e)
            if hasattr(e, 'response') and e.response is not None:
                error_msg += f" | Response: {e.response.text}"
            print(f"Sarvam TTS Error: {error_msg}")
            return b""
