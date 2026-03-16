// Chat functionality with SSE streaming

const chatMessages = document.getElementById('chat-messages');
const chatForm = document.getElementById('chat-form');
const chatInput = document.getElementById('chat-input');

function addMessage(role, content) {
    const div = document.createElement('div');
    div.className = `chat-message ${role === 'user' ? 'ml-auto bg-blue-600/20 border border-blue-500/20' : 'bg-gray-800/30'} rounded-lg p-4 max-w-2xl`;
    div.innerHTML = `<p class="text-sm ${role === 'user' ? 'text-blue-100' : 'text-gray-300'} whitespace-pre-wrap">${content}</p>`;
    chatMessages.appendChild(div);
    chatMessages.scrollTop = chatMessages.scrollHeight;
    return div;
}

chatForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const message = chatInput.value.trim();
    if (!message) return;

    addMessage('user', message);
    chatInput.value = '';

    // Add placeholder for assistant response
    const assistantDiv = addMessage('assistant', '');
    const textEl = assistantDiv.querySelector('p');
    textEl.textContent = 'Thinking...';

    try {
        const response = await fetch('/api/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message }),
        });

        if (!response.ok) {
            textEl.textContent = 'Sorry, something went wrong. Please try again.';
            return;
        }

        // SSE streaming
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let fullText = '';
        textEl.textContent = '';

        while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            const chunk = decoder.decode(value);
            const lines = chunk.split('\n');

            for (const line of lines) {
                if (line.startsWith('data: ')) {
                    const data = line.slice(6);
                    if (data === '[DONE]') continue;
                    try {
                        const parsed = JSON.parse(data);
                        if (parsed.text) {
                            fullText += parsed.text;
                            textEl.textContent = fullText;
                            chatMessages.scrollTop = chatMessages.scrollHeight;
                        }
                    } catch {
                        // Not JSON, append raw
                        fullText += data;
                        textEl.textContent = fullText;
                    }
                }
            }
        }

        if (!fullText) {
            textEl.textContent = 'No response received.';
        }
    } catch (err) {
        textEl.textContent = `Error: ${err.message}`;
    }
});
