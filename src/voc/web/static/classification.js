const classifyState = {
  priorityOnly: false,
  theme: null,
  search: "",
};

async function refreshClassify() {
  try {
    const params = new URLSearchParams({ status: "accepted" });
    if (classifyState.priorityOnly) params.set("priority_only", "true");
    if (classifyState.theme) params.set("theme", classifyState.theme);
    if (classifyState.search.trim()) params.set("search", classifyState.search.trim());

    const [summary, data] = await Promise.all([
      api("/api/summary"),
      api(`/api/items?${params.toString()}`),
    ]);

    document.getElementById("role-access-note").textContent = summary.can_view_restricted
      ? `Vai trò ${summary.role}: được xem cả bản ghi restricted và internal.`
      : `Vai trò ${summary.role}: bản ghi restricted đã bị ẩn hoàn toàn ở phía server (kể cả trong số đếm).`;

    const clearBtn = document.getElementById("btn-clear-theme");
    clearBtn.classList.toggle("hidden", !classifyState.theme);

    const themeBox = document.getElementById("theme-filter-list");
    themeBox.innerHTML = summary.themes.map((t) => {
      const active = classifyState.theme === t.theme_name ? "active" : "";
      const pct = t.share_pct === null ? 0 : t.share_pct;
      return `
        <button class="theme-row ${active}" data-theme="${escapeHtml(t.theme_name)}">
          <div class="theme-row-top">
            <span>${escapeHtml(t.theme_name)}</span>
            <strong>${t.count} (${pct}%)</strong>
          </div>
          <div class="theme-bar-bg"><div class="theme-bar-fill" style="width:${Math.min(pct, 100)}%"></div></div>
        </button>
      `;
    }).join("");

    themeBox.querySelectorAll(".theme-row").forEach((btn) => {
      btn.addEventListener("click", () => {
        classifyState.theme = classifyState.theme === btn.dataset.theme ? null : btn.dataset.theme;
        refreshClassify();
      });
    });

    const list = document.getElementById("classify-list");
    if (!data.items.length) {
      list.innerHTML = '<div class="empty-state">Không có bản ghi nào khớp bộ lọc. Hãy nạp dữ liệu ở trang 01_INTAKE.</div>';
      return;
    }

    list.innerHTML = data.items.map((item) => {
      const hasP = item.priority_flags.length > 0;
      const flagsHtml = item.priority_flags
        .map((f) => `<span class="badge badge-priority">${escapeHtml(f.rule_id)} ${escapeHtml(f.group)}: ${escapeHtml(f.keyword)}</span>`)
        .join("");
      const checkboxes = ALL_THEMES.map((t) => {
        const checked = item.themes.includes(t) ? "checked" : "";
        return `<label class="check-pill"><input type="checkbox" data-theme-cb="${item.id}" value="${t}" ${checked}>${t}</label>`;
      }).join("");

      const overrideInfo = item.override_at
        ? `<div class="override-meta">Lần sửa nhãn gần nhất: ${escapeHtml(item.override_by_role || "?")} @ ${escapeHtml(item.override_at)}${item.override_reason ? ` — Lý do: ${escapeHtml(item.override_reason)}` : ""}</div>`
        : "";

      return `
        <article class="item-card ${hasP ? "has-priority" : ""}">
          <div class="item-meta">
            <strong>${escapeHtml(item.record_id)} v${escapeHtml(item.record_version)}</strong>
            <span>Access: ${escapeHtml(item.access_label || "internal")}</span>
            <span>Customer: ${escapeHtml(item.customer_key || "unknown")}</span>
            <span>Case: ${escapeHtml(item.case_key || "unknown")}</span>
            <span>Sentiment hint: ${escapeHtml(item.sentiment_hint)}</span>
          </div>
          <div class="item-text">${highlightText(item.text, item.evidence)}</div>
          <div class="badge-row">
            ${flagsHtml}
            ${item.themes.map((t) => `<span class="badge badge-theme">${escapeHtml(t)}</span>`).join("")}
          </div>
          ${overrideInfo}
          <div class="review-bar" style="flex-direction: column; align-items: stretch;">
            <div class="checkbox-grid">${checkboxes}</div>
            <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
              <select data-sentiment-for="${item.id}">
                <option value="negative" ${item.sentiment_hint === "negative" ? "selected" : ""}>negative</option>
                <option value="positive" ${item.sentiment_hint === "positive" ? "selected" : ""}>positive</option>
                <option value="mixed" ${item.sentiment_hint === "mixed" ? "selected" : ""}>mixed</option>
                <option value="neutral" ${item.sentiment_hint === "neutral" ? "selected" : ""}>neutral</option>
              </select>
              <input class="review-note-input" type="text" data-reason-for="${item.id}" value="${escapeHtml(item.override_reason || "")}" placeholder="Lý do sửa nhãn (INS 08)...">
              <button class="btn btn-ok btn-sm" data-save-themes="${item.id}">Lưu chỉnh sửa nhãn</button>
            </div>
          </div>
        </article>
      `;
    }).join("");

    list.querySelectorAll("[data-save-themes]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.saveThemes;
        const selected = [...list.querySelectorAll(`[data-theme-cb="${id}"]:checked`)].map((cb) => cb.value);
        const sent = list.querySelector(`[data-sentiment-for="${id}"]`).value;
        const reason = list.querySelector(`[data-reason-for="${id}"]`).value;
        try {
          await api(`/api/items/${id}/themes`, {
            method: "POST",
            body: JSON.stringify({ themes: selected, sentiment_hint: sent, reason }),
          });
          showToast(`Đã cập nhật nhãn cho bản ghi #${id}.`);
          await refreshClassify();
        } catch (err) {
          showToast(err.message, true);
        }
      });
    });
  } catch (err) {
    showToast(err.message, true);
  }
}

document.querySelectorAll("[data-filter]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-filter]").forEach((el) => el.classList.remove("active"));
    btn.classList.add("active");
    classifyState.priorityOnly = btn.dataset.filter === "priority";
    refreshClassify();
  });
});

document.getElementById("btn-clear-theme").addEventListener("click", () => {
  classifyState.theme = null;
  refreshClassify();
});

const debouncedRefreshClassify = debounce(refreshClassify, 250);
document.getElementById("search-input").addEventListener("input", (e) => {
  classifyState.search = e.target.value;
  debouncedRefreshClassify();
});

mountTopbar("classification", refreshClassify);
refreshClassify();
