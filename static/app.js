// static/app.js - minimal chat UI wiring for the assistant slot
(function(){
  "use strict";
  const $ = id => document.getElementById(id);

  const chatHistory = $("chat-history");
  const chatInput = $("chat-input");
  const sendBtn = $("sendBtn");
  const groundingBtn = $("groundingBtn");
  const langSelect = $("uiLangSelect");

  function appendMsg(text, who="bot"){
    if(!chatHistory) return;
    const wrap = document.createElement("div");
    wrap.className = "chat-msg chat-msg--" + who;
    const body = document.createElement("div");
    body.className = "chat-msg__body";
    body.textContent = text;
    wrap.appendChild(body);
    chatHistory.appendChild(wrap);
    chatHistory.scrollTop = chatHistory.scrollHeight;
  }

  function sendToBackend(msg){
    if(!msg || !msg.trim()) return;
    appendMsg(msg, "user");
    chatInput.value = "";
    const lang = (langSelect && langSelect.value) ? langSelect.value : "en";
    const url = `/get?msg=${encodeURIComponent(msg)}&lang=${encodeURIComponent(lang)}`;
    sendBtn.disabled = true;
    groundingBtn.disabled = true;
    fetch(url).then(r=>{
      sendBtn.disabled = false;
      groundingBtn.disabled = false;
      if(!r.ok){
        appendMsg("Server error. Try again later.", "bot");
        return;
      }
      return r.json();
    }).then(data=>{
      if(!data) return;
      if(data.reply) appendMsg(data.reply, "bot");
      if(data.crisis && data.resources){
        appendMsg("If you're in immediate danger, please contact local emergency services.", "bot");
      }
    }).catch(err=>{
      console.error(err);
      appendMsg("Network error. Check connection.", "bot");
      sendBtn.disabled = false;
      groundingBtn.disabled = false;
    });
  }

  // input behaviors
  if(chatInput){
    chatInput.addEventListener("keydown", function(e){
      if(e.key === "Enter" && !e.shiftKey){
        e.preventDefault();
        const v = chatInput.value;
        if(v && v.trim()) sendToBackend(v);
      }
    });
  }
  if(sendBtn){
    sendBtn.addEventListener("click", function(e){
      e.preventDefault();
      const v = chatInput.value;
      if(v && v.trim()) sendToBackend(v);
      chatInput.focus();
    });
  }
  if(groundingBtn){
    groundingBtn.addEventListener("click", function(e){
      e.preventDefault();
      appendMsg("Quick grounding — 1) Breathe in for 4s. 2) Hold 2s. 3) Breathe out for 6s. Repeat twice.", "bot");
    });
  }

  // request server greeting to sync backend state
  window.addEventListener("load", function(){
    // fetch greeting (non-critical)
    fetch("/get?msg=hi&lang=en").then(r=>r.json()).then(d=>{
      if(d && d.reply){
        // clear placeholder history and show real greeting
        if(chatHistory) chatHistory.innerHTML = "";
        appendMsg(d.reply, "bot");
      }
    }).catch(()=>{ /* ignore */ });
  });
})();
