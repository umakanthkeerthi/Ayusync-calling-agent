# Starting the Ayusync Voice Agent

To run the voice calling agent locally, you need two background processes running simultaneously. You will need to open **two separate terminal windows** (Command Prompt or PowerShell) inside the `Ayusync voice calling agent` directory.

## Terminal 1: Start the Python Backend Server
This runs the core application logic (FastAPI), handles the WebSockets, and hosts the dashboard frontend.

```powershell
# Step 1: Activate the virtual environment
.\venv\Scripts\activate

# Step 2: Start the server
python main.py
```
*Wait for the text `Application startup complete` to appear before moving on.*

## Terminal 2: Start the Ngrok Tunnel
This exposes your local Python server to the internet so that Vobiz can communicate with your computer (send Webhook pings and stream audio to the WebSocket).

```powershell
ngrok http 8000
```
*This command will launch the ngrok interface in your terminal. You can safely let it run in the background.*

---

## 3. Start a Call
Once both servers are running:
1. Open your web browser and navigate to: [http://localhost:8000/](http://localhost:8000/)
2. Fill out the dashboard form.
3. Click **Start Call**.

> **Note**: If your system reboots or the terminal windows are closed, you MUST run both of these commands again before making another call!
