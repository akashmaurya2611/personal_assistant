document.addEventListener('DOMContentLoaded', function() {

    const commandInput = document.getElementById('commandInput');
    const sendCommandBtn = document.getElementById('sendCommand');
    const voiceCommandBtn = document.getElementById('voiceCommand');
    const messagesDiv = document.getElementById('messages');

    if (sendCommandBtn && commandInput && messagesDiv) {
        sendCommandBtn.addEventListener('click', sendCommand);

        commandInput.addEventListener('keypress', function(e) {
            if (e.key === 'Enter') {
                e.preventDefault();
                sendCommand();
            }
        });

        voiceCommandBtn.addEventListener('click', sendVoiceCommand);

        function addMessage(text, sender) {
            const messageElement = document.createElement('div');
            messageElement.classList.add('message', sender);
            messageElement.textContent = text;
            messagesDiv.appendChild(messageElement);
            messagesDiv.scrollTop = messagesDiv.scrollHeight;
        }

        function processFetchResponse(response) {
            if (response.status === 401) {
                return response.json().then(data => {
                    if (data.redirect) {
                        alert(data.response + " Redirecting to login.");
                        window.location.href = data.redirect;
                    }
                });
            }
            if (!response.ok) {
                return response.json().then(errData => {
                    throw new Error(errData.response || `HTTP error! Status: ${response.status}`);
                }).catch(() => {
                    throw new Error(`HTTP error! Status: ${response.status}`);
                });
            }
            return response.json();
        }

        function sendCommand() {
            const command = commandInput.value.trim();
            if (command) {
                addMessage(command, 'user');
                commandInput.value = '';

                fetch('/process', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                    body: `command=${encodeURIComponent(command)}`
                })
                .then(processFetchResponse)
                .then(data => {
                    addMessage(data.response, 'assistant');
                })
                .catch(err => {
                    console.error('Error processing text command:', err);
                    addMessage(`An error occurred: ${err.message}.`, 'assistant');
                });
            }
        }

        function sendVoiceCommand() {
            voiceCommandBtn.disabled = true;
            sendCommandBtn.disabled = true;
            voiceCommandBtn.textContent = '🎙️ Listening...';
            addMessage("Listening for your voice command...", 'assistant');

            fetch('/listen', { method: 'POST' })
            .then(processFetchResponse)
            .then(data => {
                if (data.text) {
                    addMessage(`(Voice) "${data.text}"`, 'user');

                    fetch('/process', {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
                        body: `command=${encodeURIComponent(data.text)}`
                    })
                    .then(processFetchResponse)
                    .then(cmdData => {
                        addMessage(cmdData.response, 'assistant');
                    })
                    .catch(err => {
                        addMessage(`Error processing voice command: ${err.message}`, 'assistant');
                    });
                } else {
                    addMessage("Voice input failed (no query recognized).", 'user');
                }
            })
            .catch(err => {
                addMessage(`An error occurred during voice input: ${err.message}.`, 'assistant');
            })
            .finally(() => {
                voiceCommandBtn.disabled = false;
                sendCommandBtn.disabled = false;
                voiceCommandBtn.textContent = '🎤 Voice Command';
            });
        }
    }

});
