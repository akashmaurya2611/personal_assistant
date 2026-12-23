document.addEventListener("DOMContentLoaded", () => {
    const commandInput = document.getElementById("commandInput");
    const sendCommandBtn = document.getElementById("sendCommand");
    const voiceCommandBtn = document.getElementById("voiceCommand");
    const clearHistoryBtn = document.getElementById("clearHistory");
    const messagesDiv = document.getElementById("messages");
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const csrfToken = csrfMeta ? csrfMeta.getAttribute("content") : "";

    if (!commandInput || !sendCommandBtn || !messagesDiv) {
        return;
    }

    // Scroll existing chat history to the latest message on load.
    messagesDiv.scrollTop = messagesDiv.scrollHeight;

    function addMessage(text, sender) {
        const messageElement = document.createElement("div");
        messageElement.classList.add("message", sender);
        messageElement.textContent = text;
        messagesDiv.appendChild(messageElement);
        messagesDiv.scrollTop = messagesDiv.scrollHeight;
    }

    async function parseJsonResponse(response) {
        let data = null;
        try {
            data = await response.json();
        } catch {
            data = null;
        }

        if (response.status === 401) {
            const redirectUrl = data && data.redirect ? data.redirect : "/login";
            window.location.href = redirectUrl;
            return null;
        }

        if (!response.ok) {
            const message =
                (data && (data.response || data.error)) ||
                `HTTP error! Status: ${response.status}`;
            throw new Error(message);
        }

        return data;
    }

    async function postCommand(command) {
        const headers = {
            "Content-Type": "application/x-www-form-urlencoded",
        };
        if (csrfToken) {
            headers["X-CSRFToken"] = csrfToken;
        }

        const response = await fetch("/process", {
            method: "POST",
            headers,
            body: `command=${encodeURIComponent(command)}`,
        });

        const data = await parseJsonResponse(response);
        if (data && data.response) {
            addMessage(data.response, "assistant");
        }
    }

    async function sendCommand(overrideText) {
        const command = (typeof overrideText === "string" ? overrideText : commandInput.value).trim();
        if (!command) {
            return;
        }

        addMessage(command, "user");
        if (typeof overrideText !== "string") {
            commandInput.value = "";
        }

        sendCommandBtn.disabled = true;
        try {
            await postCommand(command);
        } catch (err) {
            console.error("Error processing command:", err);
            addMessage(`An error occurred: ${err.message}`, "assistant");
        } finally {
            sendCommandBtn.disabled = false;
            commandInput.focus();
        }
    }

    async function sendVoiceCommand() {
        if (!voiceCommandBtn) {
            return;
        }

        voiceCommandBtn.disabled = true;
        sendCommandBtn.disabled = true;
        voiceCommandBtn.textContent = "🎙️ Listening...";
        addMessage("Listening for your voice command...", "assistant");

        try {
            const headers = {};
            if (csrfToken) {
                headers["X-CSRFToken"] = csrfToken;
            }

            const response = await fetch("/listen", { method: "POST", headers });
            const data = await parseJsonResponse(response);
            if (!data) {
                return;
            }

            if (data.text) {
                const engineLabel = data.engine && data.engine !== "google" ? ` (${data.engine})` : "";
                addMessage(`(Voice${engineLabel}) "${data.text}"`, "user");
                await postCommand(data.text);
            } else {
                addMessage("I couldn't recognize any speech. Please try again.", "assistant");
            }
        } catch (err) {
            addMessage(`Voice input failed: ${err.message}`, "assistant");
        } finally {
            voiceCommandBtn.disabled = false;
            sendCommandBtn.disabled = false;
            voiceCommandBtn.textContent = "🎤 Voice";
        }
    }

    async function clearHistory() {
        if (!clearHistoryBtn) {
            return;
        }

        clearHistoryBtn.disabled = true;
        try {
            const headers = {};
            if (csrfToken) {
                headers["X-CSRFToken"] = csrfToken;
            }

            const response = await fetch("/history/clear", { method: "POST", headers });
            const data = await parseJsonResponse(response);
            if (!data) {
                return;
            }

            messagesDiv.innerHTML = "";
            addMessage("Chat history cleared. How can I help you?", "assistant");
        } catch (err) {
            addMessage(`Could not clear history: ${err.message}`, "assistant");
        } finally {
            clearHistoryBtn.disabled = false;
        }
    }

    sendCommandBtn.addEventListener("click", () => sendCommand());

    commandInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            sendCommand();
        }
    });

    if (voiceCommandBtn) {
        voiceCommandBtn.addEventListener("click", sendVoiceCommand);
    }

    if (clearHistoryBtn) {
        clearHistoryBtn.addEventListener("click", clearHistory);
    }

    document.querySelectorAll(".chip[data-command]").forEach((chip) => {
        chip.addEventListener("click", () => {
            sendCommand(chip.getAttribute("data-command") || "");
        });
    });
});
