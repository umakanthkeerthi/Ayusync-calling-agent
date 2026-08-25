import os
import httpx
from dotenv import load_dotenv

load_dotenv()

DEEPGRAM_API_KEY = os.getenv("DEEPGRAM_API_KEY")

class DeepgramTTS:
    def __init__(self):
        self.url = "https://api.deepgram.com/v1/speak?model=aura-luna-en&encoding=linear16&sample_rate=8000"
        self.headers = {
            "Authorization": f"Token {DEEPGRAM_API_KEY}",
            "Content-Type": "application/json"
        }

    async def synthesize(self, text: str) -> bytes:
        """
        Synthesizes text into audio bytes using Deepgram Aura REST API.
        """
        payload = {"text": text}
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(self.url, headers=self.headers, json=payload)
                response.raise_for_status()
                return response.content
        except Exception as e:
            print(f"Deepgram TTS Error: {e}")
            return b""
