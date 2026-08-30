import os
import uuid
import asyncio
from fastapi import FastAPI, WebSocket, Request, BackgroundTasks, HTTPException
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn
from pydantic import BaseModel
import httpx
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="Ayusync Voice Calling Agent")
active_calls: dict[str, asyncio.Future] = {}

import mimetypes
mimetypes.add_type('application/javascript', '.js')
mimetypes.add_type('text/css', '.css')

# Serve static files for the frontend
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/")
def read_root():
    return FileResponse("static/index.html")

# Create a simple connection manager for frontend logs
class ConnectionManager:
    def __init__(self):
        self.active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        if websocket in self.active_connections:
            self.active_connections.remove(websocket)

    async def broadcast(self, message: str):
        for connection in self.active_connections:
            try:
                await connection.send_text(message)
            except Exception:
                pass

manager = ConnectionManager()

@app.websocket("/ws/frontend_logs")
async def frontend_logs_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except Exception:
        manager.disconnect(websocket)

class CallRequest(BaseModel):
    phone: str
    name: str
    call_reason: str = "general"
    agent_instruction: str = "Perform a general health checkup and ask how they are feeling."
    callback_url: str | None = None

from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi import Security, Depends
import secrets

security = HTTPBearer()

def verify_api_key(credentials: HTTPAuthorizationCredentials = Security(security)):
    expected_key = os.getenv("AYUSYNC_API_KEY")
    if not expected_key:
        raise HTTPException(status_code=500, detail="AYUSYNC_API_KEY is not configured on the server")
        
    if not secrets.compare_digest(credentials.credentials, expected_key):
        raise HTTPException(status_code=401, detail="Invalid API Key")
    return credentials.credentials

@app.post("/api/call")
async def initiate_outbound_call(request: CallRequest, api_key: str = Depends(verify_api_key)):
    """
    Initiates an outbound call to the patient via the Vobiz API.
    """
    vobiz_api_key = os.getenv("VOBIZ_API_KEY")
    vobiz_account_id = os.getenv("VOBIZ_ACCOUNT_ID")
    
    if not vobiz_api_key or not vobiz_account_id:
        raise HTTPException(status_code=500, detail="Vobiz API credentials are not set")
    
    # The answer_url needs to be the publicly accessible URL of this server
    base_url = os.getenv("BASE_URL")
    if not base_url:
        raise HTTPException(status_code=500, detail="BASE_URL is not set in .env")
        
    import urllib.parse
    call_id = str(uuid.uuid4())
    active_calls[call_id] = asyncio.Future()
    
    answer_url = f"{base_url.rstrip('/')}/webhook/vobiz/inbound?name={urllib.parse.quote(request.name)}&instruction={urllib.parse.quote(request.agent_instruction)}&call_id={urllib.parse.quote(call_id)}"
    if request.callback_url:
        answer_url += f"&callback_url={urllib.parse.quote(request.callback_url)}"
    
    headers = {
        "X-Auth-ID": vobiz_account_id,
        "X-Auth-Token": vobiz_api_key,
        "Content-Type": "application/json"
    }
    
    vobiz_from_number = os.getenv("VOBIZ_FROM_NUMBER")
    if not vobiz_from_number:
        raise HTTPException(status_code=500, detail="VOBIZ_FROM_NUMBER is not set in .env")
    
    # Payload structure for Vobiz
    payload = {
        "to": request.phone,
        "from": vobiz_from_number, 
        "answer_url": answer_url,
        "answer_method": "POST"
    }
    
    # Execute the actual Vobiz API call
    vobiz_endpoint = f"https://api.vobiz.ai/api/v1/Account/{vobiz_account_id}/Call/"
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(vobiz_endpoint, json=payload, headers=headers)
            if response.status_code not in (200, 201, 202):
                raise HTTPException(status_code=response.status_code, detail=response.text)
    except Exception as e:
        active_calls.pop(call_id, None)
        print(f"Failed to initiate Vobiz call: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to initiate Vobiz call: {e}")
            
    print(f"Initiated outbound call to {request.phone} for patient {request.name}")
    
    try:
        # Wait for the call to finish and the Future to be resolved
        result = await active_calls[call_id]
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error waiting for call completion: {e}")
    finally:
        active_calls.pop(call_id, None)

from fastapi.responses import Response

@app.post("/webhook/vobiz/inbound")
async def vobiz_inbound(request: Request):
    """
    Webhook for handling inbound calls from Vobiz.
    Vobiz will post call details here when the call is answered.
    """
    try:
        body = await request.body()
        print(f"Incoming call connected. Raw body: {body}")
    except Exception as e:
        print(f"Incoming call connected (could not read body: {e})")
        
    name = request.query_params.get("name", "Unknown Patient")
    instruction = request.query_params.get("instruction", "Perform a general health checkup.")
    callback_url = request.query_params.get("callback_url", None)
    call_id = request.query_params.get("call_id", None)
    
    base_url = os.getenv("BASE_URL", "")
    # Convert https:// to wss://
    import urllib.parse
    wss_url = base_url.replace("https://", "wss://").replace("http://", "ws://") + f"/ws/vobiz?name={urllib.parse.quote(name)}&instruction={urllib.parse.quote(instruction)}"
    if callback_url:
        wss_url += f"&callback_url={urllib.parse.quote(callback_url)}"
    if call_id:
        wss_url += f"&call_id={urllib.parse.quote(call_id)}"
    
    # Escape ampersands for valid XML
    wss_url_xml = wss_url.replace("&", "&amp;")
    
    # Return XML instructions to Vobiz to connect the audio stream
    xml_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Stream bidirectional="true" keepCallAlive="true">
    {wss_url_xml}
  </Stream>
  <Wait length="3600" />
</Response>"""

    return Response(content=xml_content, media_type="application/xml")

from agent.orchestrator import VoiceOrchestrator

@app.websocket("/ws/vobiz")
async def websocket_endpoint(websocket: WebSocket, name: str = "Unknown Patient", instruction: str = "Perform a general health checkup.", callback_url: str = None, call_id: str = None):
    """
    WebSocket endpoint that Vobiz connects to for real-time bidirectional audio streaming.
    """
    await websocket.accept()
    print(f"WebSocket connected to Vobiz for patient: {name} with instruction: {instruction}")
    
    orchestrator = VoiceOrchestrator(websocket, patient_name=name, agent_instruction=instruction, manager=manager, callback_url=callback_url, call_id=call_id, active_calls=active_calls)
    await orchestrator.start()
    
    try:
        while True:
            # Receive text frame from Vobiz (Plivo/Vobiz sends JSON)
            message = await websocket.receive_text()
            import json, base64
            try:
                data = json.loads(message)
                event = data.get("event")
                if event == "media":
                    # Plivo sends audio payload in base64
                    payload = data.get("media", {}).get("payload")
                    if payload:
                        audio_bytes = base64.b64decode(payload)
                        await orchestrator.process_inbound_audio(audio_bytes)
                elif event == "start":
                    print(f"Stream started: {data}")
                elif event == "stop":
                    print("Stream stopped")
            except Exception as parse_e:
                # Fallback if they actually send raw bytes somehow
                pass
    except Exception as e:
        print(f"WebSocket Error: {e}")
    finally:
        await orchestrator.stop()
        print("WebSocket disconnected")

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
