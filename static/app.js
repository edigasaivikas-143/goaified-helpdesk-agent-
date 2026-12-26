(() => {
  const els = {
    dbBadge: document.getElementById("db-badge"),
    ragBadge: document.getElementById("rag-badge"),
    empSelect: document.getElementById("employee-select"),
    ttsToggle: document.getElementById("tts-toggle"),
    messages: document.getElementById("messages"),
    form: document.getElementById("chat-form"),
    input: document.getElementById("query-input"),
    micBtn: document.getElementById("mic-btn"),
    latencyBadge: document.getElementById("latency-badge"),
    verdictBadge: document.getElementById("verdict-badge"),
    flagsList: document.getElementById("flags-list"),
    ragOutput: document.getElementById("rag-output"),
    mcpOutput: document.getElementById("mcp-output"),
    evalBtn: document.getElementById("eval-btn"),
    evalOutput: document.getElementById("eval-output"),
  };

  async function loadStatus() {
    try {
      const res = await fetch("/api/status");
      const data = await res.json();
      els.dbBadge.textContent = `DB: ${String(data.db_backend).toUpperCase()}`;
      els.ragBadge.textContent = `RAG: ${data.indexed_chunks} chunks`;
    } catch (_) {}
  }

  function appendMsg(role, meta, text, extraClass = "") {
    const div = document.createElement("div");
    div.className = `msg ${role} ${extraClass}`.trim();
    div.innerHTML = `<div class="msg-meta">${meta}</div><div>${escapeHtml(text).replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")}</div>`;
    els.messages.appendChild(div);
    els.messages.scrollTop = els.messages.scrollHeight;
  }

  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function speak(text) {
    if (!els.ttsToggle.checked || !("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const clean = String(text).replace(/[*_`#[\]()]/g, "").slice(0, 320);
    const utter = new SpeechSynthesisUtterance(clean);
    utter.rate = 1.02;
    window.speechSynthesis.speak(utter);
  }

  function renderInspector(data) {
    els.latencyBadge.textContent = `${data.latency_ms} ms`;
    els.verdictBadge.textContent = data.guardrail_verdict;
    els.verdictBadge.className = `verdict ${data.guardrail_verdict}`;
    els.flagsList.innerHTML = (data.guardrail_flags || [])
      .map((f) => `<span class="tag">${escapeHtml(f)}</span>`)
      .join("");

    if (data.rag_chunks && data.rag_chunks.length) {
      els.ragOutput.textContent = data.rag_chunks
        .map((c) => `${c.citation} (score: ${c.score})\n${c.content.slice(0, 140)}...`)
        .join("\n\n");
    } else {
      els.ragOutput.textContent = "No policy chunks retrieved (direct tool or blocked).";
    }

    if (data.mcp_calls && data.mcp_calls.length) {
      els.mcpOutput.textContent = JSON.stringify(data.mcp_calls, null, 2);
    } else {
      els.mcpOutput.textContent = "No MCP tool invoked.";
    }
  }

  async function sendQuery(query) {
    const trimmed = query.trim();
    if (!trimmed) return;
    const emp = els.empSelect.value;
    appendMsg("user", `${emp} · YOU`, trimmed);
    els.input.value = "";

    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: trimmed, employee_id: emp }),
    });
    const data = await res.json();
    const extra = data.guardrail_verdict === "BLOCKED" ? "blocked" : "";
    appendMsg("bot", `AGENT · ${data.guardrail_verdict} · ${data.latency_ms}ms`, data.answer, extra);
    renderInspector(data);
    speak(data.answer);
  }

  els.form.addEventListener("submit", (e) => {
    e.preventDefault();
    sendQuery(els.input.value);
  });

  document.querySelectorAll(".chip").forEach((btn) => {
    btn.addEventListener("click", () => sendQuery(btn.getAttribute("data-q")));
  });

  // Web Speech API (Voice Push-to-Talk)
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (SpeechRec) {
    const rec = new SpeechRec();
    rec.lang = "en-IN";
    rec.interimResults = false;
    rec.onstart = () => els.micBtn.classList.add("listening");
    rec.onend = () => els.micBtn.classList.remove("listening");
    rec.onresult = (evt) => {
      const transcript = evt.results[0][0].transcript;
      els.input.value = transcript;
      sendQuery(transcript);
    };
    els.micBtn.addEventListener("click", () => {
      try {
        rec.start();
      } catch (_) {}
    });
  } else {
    els.micBtn.disabled = true;
    els.micBtn.title = "Voice requires Chrome / Edge";
  }

  // 10-Question Eval Runner
  els.evalBtn.addEventListener("click", async () => {
    els.evalOutput.textContent = "Running 10-question eval suite...";
    const res = await fetch("/api/eval");
    const data = await res.json();
    const lines = [`SCORE: ${data.passed}/${data.total} (${data.score_pct}%)\n`];
    data.results.forEach((r) => {
      lines.push(`[${r.passed ? "PASS" : "FAIL"}] ${r.id} (${r.category}) -> ${r.verdict} (${r.latency_ms}ms)`);
    });
    els.evalOutput.textContent = lines.join("\n");
  });

  loadStatus();
})();
