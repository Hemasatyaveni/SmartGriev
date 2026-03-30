console.log("✅ chatbot.js loaded");

document.addEventListener("DOMContentLoaded", () => {
  const toggleBtn = document.getElementById("chatbot-toggle");
  const chatbotWindow = document.getElementById("chatbot-window");
  const closeBtn = document.getElementById("chatbot-close");
  const messagesDiv = document.getElementById("chatbot-messages");
  const inputField = document.getElementById("chatbot-input");
  const sendBtn = document.getElementById("chatbot-send");

  if (!toggleBtn || !chatbotWindow || !messagesDiv || !inputField || !sendBtn) {
    console.error("❌ Chatbot DOM elements not found");
    return;
  }

  function addMessage(text, sender = "bot") {
    const msg = document.createElement("div");
    msg.className = sender === "bot" ? "bot-msg" : "user-msg";

  // ✅ Remove stars and convert into paragraph
    let formatted = text
    // ✅ Convert **bold** → HTML bold
      .replace(/\*\*(.*?)\*\*/g, "<b>$1</b>")

    // ✅ Add line breaks before numbered points
      

    // ✅ Convert - into bullet points
      .replace(/-\s/g, "<br>• ")

    // ✅ Handle new lines properly
      .replace(/\n+/g, "<br>");

    msg.innerHTML = formatted;

    messagesDiv.appendChild(msg);
    messagesDiv.scrollTop = messagesDiv.scrollHeight;
    }

  toggleBtn.addEventListener("click", () => {
  console.log("💬 Toggle clicked");
  chatbotWindow.classList.toggle("chatbot-hidden");
  chatbotWindow.classList.toggle("active");   
});

closeBtn?.addEventListener("click", () => {
  console.log("✖ Close clicked");
  chatbotWindow.classList.add("chatbot-hidden");
  chatbotWindow.classList.remove("active");   
});

  async function handleSend() {
    const text = inputField.value.trim();
    if (!text) return;

    addMessage(text, "user");
    inputField.value = "";

    const typing = document.createElement("div");
    typing.className = "bot-msg";
    typing.textContent = "Typing...";
    messagesDiv.appendChild(typing);
    messagesDiv.scrollTop = messagesDiv.scrollHeight;

    try {
      const res = await fetch("/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: text }),
      });

      const data = await res.json();
      typing.remove();

      if (res.ok && data.reply) {
        addMessage(data.reply, "bot");
        speak(data.reply); 
      } else {
        addMessage("⚠️ Error: " + (data.error || "Unknown error"), "bot");
        console.error("Chat API error:", data);
      }
    } catch (err) {
      typing.remove();
      addMessage("❌ Server not reachable. Please try again.", "bot");
      console.error("Fetch /chat failed:", err);
    }
  }

  sendBtn.addEventListener("click", handleSend);

  inputField.addEventListener("keydown", (e) => {
    if (e.key === "Enter") handleSend();
  });
});


function startVoice() {
  if (!("webkitSpeechRecognition" in window || "SpeechRecognition" in window)) {
    alert("❌ Voice recognition not supported in this browser. Use Chrome.");
    return;
  }

  const SpeechRecognition =
    window.SpeechRecognition || window.webkitSpeechRecognition;

  const recognition = new SpeechRecognition();
  recognition.lang = "en-IN";
  recognition.continuous = false;
  recognition.interimResults = false;

  recognition.onstart = function () {
    console.log("🎤 Voice recognition started");
  };

  recognition.onresult = function (event) {
    const voiceText = event.results[0][0].transcript;
    console.log("🎤 Heard:", voiceText);
    document.getElementById("chatbot-input").value = voiceText;
  };

  recognition.onerror = function (event) {
    console.error("🎤 Voice error:", event.error);
    alert("❌ Mic error: " + event.error);
  };

  recognition.onend = function () {
    console.log("🎤 Voice recognition ended");
  };

  recognition.start();
}

function speak(text) {
  if (!("speechSynthesis" in window)) {
    console.warn("Speech synthesis not supported");
    return;
  }

  // Stop previous speech
  window.speechSynthesis.cancel();

  // 🔥 Clean text (very important)
  const cleanText = text
    .replace(/\*\*/g, "")       // remove **
    .replace(/\n+/g, ". ")      // new lines → pause
    .replace(/\d+\./g, "")      // remove numbering like 1. 2.
    .replace(/\s+/g, " ")       // remove extra spaces
    .trim();

  const utterance = new SpeechSynthesisUtterance(cleanText);

  // 🌍 Language
  utterance.lang = "en-IN";

  // 🐢 Speed (slow = clearer)
  utterance.rate = 0.9;

  // 🎤 Voice pitch
  utterance.pitch = 1;

  // 🔊 Volume
  utterance.volume = 1;

  // 🔥 Select best voice
  const voices = window.speechSynthesis.getVoices();

  // Try to pick a natural Indian/English voice
  const selectedVoice =
    voices.find(v => v.lang === "en-IN") ||
    voices.find(v => v.lang.includes("en")) ||
    voices[0];

  if (selectedVoice) {
    utterance.voice = selectedVoice;
  }

  // Debug
  console.log("🔊 Speaking:", cleanText);
  console.log("🎤 Voice:", selectedVoice?.name);

  utterance.onerror = function (e) {
    console.error("🔊 Speech error:", e);
  };

  window.speechSynthesis.speak(utterance);
}
