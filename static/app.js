document.addEventListener('DOMContentLoaded', () => {
    const form = document.getElementById('call-form');
    const callBtn = document.getElementById('call-btn');
    const alertBox = document.getElementById('alert-box');
    const alertMessage = document.getElementById('alert-message');
    const btnIcon = callBtn.querySelector('svg');
    const btnText = callBtn.querySelector('span');

    const ORIGINAL_ICON = `<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"></path>`;
    const SPINNER_ICON = `<circle cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" stroke-dasharray="31.4 31.4" class="spinner" fill="none"></circle>`;

    function showAlert(msg, isError = false) {
        alertMessage.textContent = msg;
        alertBox.className = `alert ${isError ? 'error' : 'success'}`;
        // Hide after 5 seconds
        setTimeout(() => {
            alertBox.classList.add('hidden');
        }, 5000);
    }

    form.addEventListener('submit', async (e) => {
        e.preventDefault();
        
        const apiKey = document.getElementById('apiKey').value;
        const phone = document.getElementById('phone').value;
        const name = document.getElementById('name').value;
        const instruction = document.getElementById('instruction').value;

        // Set Loading State
        callBtn.disabled = true;
        btnIcon.innerHTML = SPINNER_ICON;
        btnText.textContent = "Initiating Call...";
        alertBox.classList.add('hidden');

        try {
            const response = await fetch('/api/call', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'Authorization': `Bearer ${apiKey}`
                },
                body: JSON.stringify({ 
                    phone, 
                    name, 
                    agent_instruction: instruction || "Perform a general health checkup and ask how they are feeling."
                })
            });

            const data = await response.json();

            if (response.ok) {
                showAlert(`Successfully initiated call to ${name}`);
            } else {
                throw new Error(data.detail || 'Failed to initiate call');
            }
        } catch (error) {
            showAlert(error.message, true);
        } finally {
            // Reset Button State
            callBtn.disabled = false;
            btnIcon.innerHTML = ORIGINAL_ICON;
            btnText.textContent = "Start Call";
            form.reset();
        }
    });

    // Terminal WebSockets
    const terminalBody = document.getElementById('terminal-body');
    const wsProtocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const logWs = new WebSocket(`${wsProtocol}//${window.location.host}/ws/frontend_logs`);

    logWs.onmessage = (event) => {
        try {
            const data = JSON.parse(event.data);
            if (data.log) {
                const line = document.createElement('div');
                line.className = 'terminal-line';
                if (data.log.startsWith('Patient')) {
                    line.classList.add('patient');
                } else if (data.log.startsWith('Ayusync')) {
                    line.classList.add('ayusync');
                } else {
                    line.classList.add('system');
                }
                line.textContent = `> ${data.log}`;
                terminalBody.appendChild(line);
                terminalBody.scrollTop = terminalBody.scrollHeight;
            }
        } catch (e) {
            console.error("Log error", e);
        }
    };
});
