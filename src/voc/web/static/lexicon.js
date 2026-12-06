const lexiconState = {
  priority_rules: [],
  theme_keywords: {},
  negative_hints: [],
  positive_hints: [],
};

function canEditLexicon() {
  return ["reviewer", "admin"].includes(getActiveRole());
}

function renderTagEditor(words, onRemove, onAdd, placeholder) {
  const editable = canEditLexicon();
  const tagsHtml = words.length
    ? words
        .map(
          (w, idx) => `
          <span class="lex-tag">
            <span>${escapeHtml(w)}</span>
            ${editable ? `<button type="button" class="lex-tag-del" data-idx="${idx}" title="Xóa từ khóa">&times;</button>` : ""}
          </span>
        `
        )
        .join("")
    : '<span class="subtitle">Chưa có từ khóa nào.</span>';

  const wrap = document.createElement("div");
  wrap.className = "lex-editor";
  wrap.innerHTML = `
    <div class="lex-tags">${tagsHtml}</div>
    ${
      editable
        ? `<div class="review-bar" style="margin-top: 8px;">
             <input type="text" class="review-note-input lex-add-input" placeholder="${escapeHtml(placeholder)}">
             <button type="button" class="btn btn-secondary btn-sm lex-add-btn">Thêm</button>
           </div>`
        : ""
    }
  `;

  wrap.querySelectorAll(".lex-tag-del").forEach((btn) => {
    btn.addEventListener("click", () => onRemove(Number(btn.dataset.idx)));
  });

  if (editable) {
    const input = wrap.querySelector(".lex-add-input");
    const addBtn = wrap.querySelector(".lex-add-btn");
    const submitWord = () => {
      const val = input.value.trim();
      if (!val) return;
      onAdd(val);
      input.value = "";
    };
    addBtn.addEventListener("click", submitWord);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        submitWord();
      }
    });
  }
  return wrap;
}

function renderLexicon() {
  const editable = canEditLexicon();
  const saveBtn = document.getElementById("btn-save-lexicon");
  saveBtn.disabled = !editable;
  saveBtn.title = editable ? "Lưu cấu hình thư viện từ ngữ" : "Chỉ Reviewer hoặc Admin được phép lưu";

  document.getElementById("btn-add-priority").disabled = !editable;

  const themeContainer = document.getElementById("theme-lexicon-list");
  themeContainer.innerHTML = "";
  for (const themeKey of ALL_THEMES) {
    const words = lexiconState.theme_keywords[themeKey] || [];
    const card = document.createElement("article");
    card.className = "item-card";
    card.innerHTML = `
      <div class="item-meta">
        <strong>${escapeHtml(getThemeLabel(themeKey))}</strong>
        <span>${words.length} từ khóa</span>
      </div>
    `;
    const editor = renderTagEditor(
      words,
      (idx) => {
        words.splice(idx, 1);
        renderLexicon();
      },
      (word) => {
        if (!words.some((w) => w.toLowerCase() === word.toLowerCase())) {
          words.push(word);
        }
        renderLexicon();
      },
      `Thêm từ khóa cho "${getThemeLabel(themeKey)}"...`
    );
    card.appendChild(editor);
    themeContainer.appendChild(card);
  }

  const pBody = document.getElementById("priority-table-body");
  if (!lexiconState.priority_rules.length) {
    pBody.innerHTML = '<tr><td colspan="4" class="empty-state">Chưa có luật ưu tiên nào.</td></tr>';
  } else {
    pBody.innerHTML = lexiconState.priority_rules
      .map(
        (r, idx) => `
        <tr>
          <td class="mono">${escapeHtml(r.rule_id)}</td>
          <td>${r.group === "safety" ? "An toàn" : "Ngừng sản xuất"}</td>
          <td><strong>${escapeHtml(r.keyword)}</strong></td>
          <td>
            ${editable ? `<button type="button" class="btn btn-danger btn-sm" data-del-p="${idx}">Xóa</button>` : '<span class="subtitle">Chỉ đọc</span>'}
          </td>
        </tr>
      `
      )
      .join("");

    pBody.querySelectorAll("[data-del-p]").forEach((btn) => {
      btn.addEventListener("click", () => {
        lexiconState.priority_rules.splice(Number(btn.dataset.delP), 1);
        renderLexicon();
      });
    });
  }

  const sentContainer = document.getElementById("sentiment-lexicon-list");
  sentContainer.innerHTML = "";

  const sentGroups = [
    { key: "negative_hints", title: "Từ khóa Tiêu cực", words: lexiconState.negative_hints },
    { key: "positive_hints", title: "Từ khóa Tích cực", words: lexiconState.positive_hints },
  ];

  for (const grp of sentGroups) {
    const card = document.createElement("article");
    card.className = "item-card";
    card.innerHTML = `
      <div class="item-meta">
        <strong>${grp.title}</strong>
        <span>${grp.words.length} từ khóa</span>
      </div>
    `;
    const editor = renderTagEditor(
      grp.words,
      (idx) => {
        grp.words.splice(idx, 1);
        renderLexicon();
      },
      (word) => {
        if (!grp.words.some((w) => w.toLowerCase() === word.toLowerCase())) {
          grp.words.push(word);
        }
        renderLexicon();
      },
      `Thêm từ khóa ${grp.title.toLowerCase()}...`
    );
    card.appendChild(editor);
    sentContainer.appendChild(card);
  }
}

async function loadLexicon() {
  try {
    const data = await api("/api/lexicon");
    lexiconState.priority_rules = data.priority_rules || [];
    lexiconState.theme_keywords = data.theme_keywords || {};
    lexiconState.negative_hints = data.negative_hints || [];
    lexiconState.positive_hints = data.positive_hints || [];
    renderLexicon();
  } catch (err) {
    showToast(err.message, true);
  }
}

document.getElementById("btn-add-priority").addEventListener("click", () => {
  const kw = document.getElementById("p-kw").value.trim();
  if (!kw) {
    showToast("Vui lòng nhập từ khóa ưu tiên.", true);
    return;
  }
  const nextNum = lexiconState.priority_rules.length + 1;
  const rid = document.getElementById("p-id").value.trim() || `P${String(nextNum).padStart(2, "0")}`;
  const grp = document.getElementById("p-group").value;
  lexiconState.priority_rules.push({ rule_id: rid, group: grp, keyword: kw });
  document.getElementById("p-id").value = "";
  document.getElementById("p-kw").value = "";
  renderLexicon();
});

document.getElementById("btn-save-lexicon").addEventListener("click", async () => {
  try {
    await api("/api/lexicon", {
      method: "POST",
      body: JSON.stringify(lexiconState),
    });
    showToast("Đã lưu cấu hình thư viện từ ngữ vào hệ thống.");
    await loadLexicon();
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById("btn-test-lexicon").addEventListener("click", async () => {
  const text = document.getElementById("lex-test-input").value.trim();
  if (!text) {
    showToast("Vui lòng nhập câu cần kiểm thử.", true);
    return;
  }
  try {
    const res = await api("/api/lexicon/test", {
      method: "POST",
      body: JSON.stringify({ text }),
    });
    const box = document.getElementById("lex-test-result");
    const flagsHtml = (res.priority_flags || [])
      .map((f) => `<span class="badge badge-priority">${escapeHtml(f.rule_id)}: ${escapeHtml(f.keyword)}</span>`)
      .join("");
    const themesHtml = (res.themes || [])
      .map((t) => `<span class="badge badge-theme">${escapeHtml(getThemeLabel(t))}</span>`)
      .join("");

    const aiBadge = res.ai_used
      ? `<span class="badge badge-status-approved">AI: ${res.ai_provider === "gemini" ? "Google Gemini" : "Colab Pro"}</span>`
      : res.ai_error
        ? `<span class="badge badge-quarantine">AI lỗi -> Fallback luật (${escapeHtml(res.ai_error)})</span>`
        : '<span class="badge">Chế độ: Luật từ khóa</span>';

    box.innerHTML = `
      <div class="item-text">${highlightText(text, res.evidence)}</div>
      <div class="badge-row">
        ${flagsHtml}
        ${themesHtml || '<span class="badge">Chưa khớp chủ đề</span>'}
        <span class="badge">Cảm xúc gợi ý: ${escapeHtml(getSentimentLabel(res.sentiment_hint))}</span>
        ${aiBadge}
      </div>
    `;
    box.classList.remove("hidden");
  } catch (err) {
    showToast(err.message, true);
  }
});

function toggleProviderFields() {
  const prov = document.getElementById("ai-provider").value;
  document.getElementById("gemini-fields").classList.toggle("hidden", prov !== "gemini");
  document.getElementById("gemini-model-wrap").classList.toggle("hidden", prov !== "gemini");
  document.getElementById("colab-fields").classList.toggle("hidden", prov !== "colab");
}

document.getElementById("ai-provider").addEventListener("change", toggleProviderFields);

async function loadAiConfig() {
  try {
    const cfg = await api("/api/ai/config");
    const prov = cfg.provider || "gemini";
    document.getElementById("ai-provider").value = prov;
    document.getElementById("ai-gemini-model").value = cfg.gemini_model || "gemini-3.5-flash-lite";
    document.getElementById("ai-url").value = cfg.colab_url || "";
    document.getElementById("ai-enabled").checked = Boolean(cfg.enabled);
    toggleProviderFields();

    const gKeyInput = document.getElementById("ai-gemini-key");
    gKeyInput.value = "";
    gKeyInput.placeholder = cfg.has_gemini_key
      ? `Đã lưu Gemini Key (${cfg.masked_gemini_key}) — nhập để đổi`
      : "Dán Gemini API Key (AIza...)";

    const tokenInput = document.getElementById("ai-token");
    tokenInput.value = "";
    tokenInput.placeholder = cfg.has_token
      ? `Đã lưu token (${cfg.masked_token}) — nhập để đổi`
      : "Nhập mã bí mật VOC_AI_TOKEN";

    const badge = document.getElementById("ai-status-badge");
    if (cfg.enabled && prov === "gemini" && cfg.has_gemini_key) {
      badge.className = "badge badge-status-approved";
      badge.textContent = `ĐANG BẬT GEMINI (${cfg.gemini_model})`;
    } else if (cfg.enabled && prov === "colab" && cfg.colab_url) {
      badge.className = "badge badge-status-approved";
      badge.textContent = "ĐANG BẬT COLAB AI";
    } else {
      badge.className = "badge";
      badge.textContent = "CHỈ DÙNG LUẬT TỪ KHÓA";
    }

    const editable = canEditLexicon();
    document.getElementById("btn-save-ai").disabled = !editable;
  } catch (err) {
    showToast(err.message, true);
  }
}

document.getElementById("btn-save-ai").addEventListener("click", async () => {
  try {
    const prov = document.getElementById("ai-provider").value;
    const payload = {
      provider: prov,
      enabled: document.getElementById("ai-enabled").checked,
      colab_url: document.getElementById("ai-url").value.trim(),
      gemini_model: document.getElementById("ai-gemini-model").value,
    };
    const gKeyVal = document.getElementById("ai-gemini-key").value.trim();
    if (gKeyVal) payload.gemini_api_key = gKeyVal;
    const tokenVal = document.getElementById("ai-token").value.trim();
    if (tokenVal) payload.api_token = tokenVal;

    await api("/api/ai/config", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    showToast(`Đã lưu cấu hình AI (${prov === "gemini" ? "Google Gemini API" : "Google Colab Pro"}).`);
    await loadAiConfig();
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById("btn-check-ai").addEventListener("click", async () => {
  const badge = document.getElementById("ai-status-badge");
  badge.textContent = "Đang kiểm tra...";
  try {
    const res = await api("/api/ai/health", { method: "POST", body: "{}" });
    badge.className = "badge badge-status-approved";
    badge.textContent = `ONLINE (${res.remote?.model || "AI"})`;
    showToast(`Kết nối AI thành công (${res.remote?.provider || "AI"}: ${res.remote?.model || "OK"}).`);
  } catch (err) {
    badge.className = "badge badge-quarantine";
    badge.textContent = "OFFLINE (DÙNG FALLBACK)";
    showToast(err.message, true);
  }
});

mountTopbar("lexicon", () => {
  renderLexicon();
  loadAiConfig();
});
loadLexicon();
loadAiConfig();
