document.addEventListener("DOMContentLoaded", () => {
    const input = document.getElementById("commandInput");
    const sendBtn = document.getElementById("sendCommand");
    const voiceBtn = document.getElementById("voiceCommand");
    const clearBtn = document.getElementById("clearHistory");
    const messages = document.getElementById("messages");
    const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";

    if (!input || !sendBtn || !messages) return;

    messages.scrollTop = messages.scrollHeight;

    function addMessage(text, sender) {
        const div = document.createElement("div");
        div.className = `message ${sender}`;
        div.textContent = text;
        messages.appendChild(div);
        messages.scrollTop = messages.scrollHeight;
    }

    async function apiPost(url, formBody = null) {
        const headers = csrfToken ? { "X-CSRFToken": csrfToken } : {};
        if (formBody !== null) {
            headers["Content-Type"] = "application/x-www-form-urlencoded";
        }

        const res = await fetch(url, { method: "POST", headers, body: formBody });
        const data = await res.json().catch(() => null);

        if (res.status === 401) {
            window.location.href = data?.redirect || "/login";
            return null;
        }
        if (!res.ok) {
            throw new Error(data?.response || data?.error || `HTTP ${res.status}`);
        }
        return data;
    }

    async function sendCommand(overrideText) {
        const command = (typeof overrideText === "string" ? overrideText : input.value).trim();
        if (!command) return;

        addMessage(command, "user");
        if (typeof overrideText !== "string") input.value = "";

        sendBtn.disabled = true;
        try {
            const data = await apiPost("/process", `command=${encodeURIComponent(command)}`);
            if (data?.response) addMessage(data.response, "assistant");
        } catch (err) {
            addMessage(`Error: ${err.message}`, "assistant");
        } finally {
            sendBtn.disabled = false;
            input.focus();
        }
    }

    async function sendVoiceCommand() {
        voiceBtn.disabled = sendBtn.disabled = true;
        voiceBtn.textContent = "Listening...";
        addMessage("Listening for your voice command...", "assistant");

        try {
            const data = await apiPost("/listen");
            if (!data) return;

            if (!data.text) {
                addMessage("I couldn't recognize any speech. Please try again.", "assistant");
                return;
            }
            const tag = data.engine && data.engine !== "google" ? ` (${data.engine})` : "";
            addMessage(`(Voice${tag}) "${data.text}"`, "user");

            const reply = await apiPost("/process", `command=${encodeURIComponent(data.text)}`);
            if (reply?.response) addMessage(reply.response, "assistant");
        } catch (err) {
            addMessage(`Voice input failed: ${err.message}`, "assistant");
        } finally {
            voiceBtn.disabled = sendBtn.disabled = false;
            voiceBtn.textContent = "🎤 Voice";
        }
    }

    async function clearHistory() {
        clearBtn.disabled = true;
        try {
            const data = await apiPost("/history/clear");
            if (!data) return;
            messages.innerHTML = "";
            addMessage("Chat history cleared. How can I help you?", "assistant");
        } catch (err) {
            addMessage(`Could not clear history: ${err.message}`, "assistant");
        } finally {
            clearBtn.disabled = false;
        }
    }

    sendBtn.addEventListener("click", () => sendCommand());
    input.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            sendCommand();
        }
    });
    voiceBtn?.addEventListener("click", sendVoiceCommand);
    clearBtn?.addEventListener("click", clearHistory);
    document.querySelectorAll(".chip[data-command]").forEach((chip) => {
        chip.addEventListener("click", () => sendCommand(chip.dataset.command));
    });
});
