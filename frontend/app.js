const form = document.querySelector("#chat-form");
const input = document.querySelector("#message-input");
const sendButton = document.querySelector("#send-button");
const conversation = document.querySelector("#conversation");
const messagesElement = document.querySelector("#messages");
const welcome = document.querySelector("#welcome");
const resetButton = document.querySelector("#reset-chat");
const suggestions = document.querySelectorAll(".suggestion");

const messages = [];
let isSending = false;

function addMessage(role, text, isError = false) {
  const message = document.createElement("div");
  message.className = `message ${role}${isError ? " error" : ""}`;
  message.textContent = text;
  messagesElement.append(message);
  conversation.scrollTop = conversation.scrollHeight;
  return message;
}

function setSending(sending) {
  isSending = sending;
  sendButton.disabled = sending;
  input.disabled = sending;
  sendButton.setAttribute("aria-label", sending ? "Sending message" : "Send message");
}

async function sendMessage(text) {
  const cleanText = text.trim();
  if (!cleanText || isSending) return;

  welcome.hidden = true;
  messages.push({ role: "user", text: cleanText });
  if (messages.length > 12) messages.splice(0, 2);
  addMessage("user", cleanText);
  input.value = "";
  input.style.height = "auto";

  const typing = document.createElement("div");
  typing.className = "typing-indicator";
  typing.textContent = "Thinking through it...";
  typing.setAttribute("aria-label", "Career guide is responding");
  messagesElement.append(typing);
  conversation.scrollTop = conversation.scrollHeight;
  setSending(true);

  try {
    let response;
    try {
      response = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages }),
      });
    } catch {
      messages.pop();
      typing.remove();
      addMessage("assistant", "Could not reach the server. Check your connection and try again.", true);
      return;
    }

    let result;
    try {
      result = await response.json();
    } catch {
      messages.pop();
      typing.remove();
      addMessage("assistant", "The server returned an unreadable response. Please try again.", true);
      return;
    }
    typing.remove();

    if (!response.ok) {
      messages.pop();
      addMessage("assistant", result.error || "Something went wrong. Please try again.", true);
      return;
    }

    messages.push({ role: "assistant", text: result.reply });
    addMessage("assistant", result.reply);
  } finally {
    setSending(false);
    input.focus();
  }
}

form.addEventListener("submit", (event) => {
  event.preventDefault();
  sendMessage(input.value);
});

input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    form.requestSubmit();
  }
});

input.addEventListener("input", () => {
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 120)}px`;
});

suggestions.forEach((suggestion) => {
  suggestion.addEventListener("click", () => sendMessage(suggestion.textContent));
});

resetButton.addEventListener("click", () => {
  if (isSending) return;
  messages.splice(0, messages.length);
  messagesElement.replaceChildren();
  welcome.hidden = false;
  input.value = "";
  input.focus();
});
