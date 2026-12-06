const classifyState = {
  filterMode: "all",
  theme: null,
  search: "",
};

function renderEvalPanel(evalData) {
  const box = document.getElementById("eval-summary-box");
  if (!box || !evalData) return;

  const macroPct = Math.round((evalData.macro_f1 || 0) * 100);
  const rowsHtml = (evalData.themes || [])
    .map(
      (t) => `
      <div class="eval-row">
        <span>${escapeHtml(getThemeLabel(t.theme_name))}</span>
        <span class="mono">F1: ${t.f1.toFixed(2)} | +${t.positive_count}/-${t.negative_count}</span>
      </div>
    `
    )
    .join("");

  box.innerHTML = `
    <div class="eval-metrics">
      <div><span>Live Reviewed Macro F1:</span> <strong>${evalData.evaluated_items > 0 ? `${evalData.macro_f1.toFixed(3)} (${macroPct}%)` : "N/A (0 ca đã chốt)"}</strong></div>
      <div><span>Chưa gán chủ đề (bỏ sót):</span> <strong>${evalData.abstention_count}</strong></div>
      <div><span>Chưa chốt (cần trọng tài):</span> <strong>${evalData.unresolved_count}</strong></div>
      <div><span>Đã kiểm duyệt / tổng live:</span> <strong>${evalData.evaluated_items}/${evalData.total_accepted_items ?? evalData.evaluated_items}</strong></div>
    </div>
    <div class="eval-theme-list">${rowsHtml}</div>
    <p class="subtitle" style="margin-top:8px; font-size:11px;">
      Chỉ đo trên tập live đã được reviewer chốt/sửa (không tự chấm 1.0 trên ca chưa duyệt). Đánh giá độc lập AT 01-03 chạy qua <code>python -m voc.cli eval-at03</code> / <code>evaluate</code>.
    </p>
  `;
}

async function refreshClassify() {
  try {
    const params = new URLSearchParams({ status: "accepted" });
    if (classifyState.filterMode === "priority") params.set("priority_only", "true");
    if (classifyState.filterMode === "abstention") params.set("abstention_only", "true");
    if (classifyState.filterMode === "unresolved") params.set("adjudication_status", "unresolved");
    if (classifyState.theme) params.set("theme", classifyState.theme);
    if (classifyState.search.trim()) params.set("search", classifyState.search.trim());

    const [summary, data, evalData] = await Promise.all([
      api("/api/summary?mode=internal"),
      api(`/api/items?${params.toString()}`),
      api("/api/evaluation"),
    ]);

    renderEvalPanel(evalData);

    document.getElementById("role-access-note").textContent = summary.can_view_restricted
      ? `Vai trò ${summary.role}: được xem cả bản ghi hạn chế và nội bộ.`
      : `Vai trò ${summary.role}: bản ghi hạn chế đã bị ẩn hoàn toàn ở phía server (kể cả trong số đếm).`;

    const clearBtn = document.getElementById("btn-clear-theme");
    clearBtn.classList.toggle("hidden", !classifyState.theme);

    const themeBox = document.getElementById("theme-filter-list");
    themeBox.innerHTML = summary.themes
      .map((t) => {
        const active = classifyState.theme === t.theme_name ? "active" : "";
        const hidden = t.count === null;
        const pct = hidden || t.share_pct === null ? 0 : t.share_pct;
        const countLabel = hidden ? "[SUPPRESSED]" : `${t.count} (${pct}%)`;
        return `
        <button class="theme-row ${active}" data-theme="${escapeHtml(t.theme_name)}">
          <div class="theme-row-top">
            <span>${escapeHtml(getThemeLabel(t.theme_name))}</span>
            <strong>${countLabel}</strong>
          </div>
          <div class="theme-bar-bg"><div class="theme-bar-fill" style="width:${Math.min(pct, 100)}%"></div></div>
        </button>
      `;
      })
      .join("");

    themeBox.querySelectorAll(".theme-row").forEach((btn) => {
      btn.addEventListener("click", () => {
        classifyState.theme = classifyState.theme === btn.dataset.theme ? null : btn.dataset.theme;
        refreshClassify();
      });
    });

    const list = document.getElementById("classify-list");
    if (!data.items.length) {
      list.innerHTML = '<div class="empty-state">Không có bản ghi nào khớp bộ lọc.</div>';
      return;
    }

    list.innerHTML = data.items
      .map((item) => {
        const hasP = item.priority_flags.length > 0;
        const isAbstention = item.themes.length === 0;
        const isUnresolved = item.adjudication_status === "unresolved";

        const flagsHtml = item.priority_flags
          .map((f) => `<span class="badge badge-priority">${escapeHtml(f.rule_id)}: ${escapeHtml(f.keyword)}</span>`)
          .join("");

        const aspects = item.aspect_sentiments || {};
        const themeBadges = item.themes
          .map((t) => {
            const aspSent = aspects[t] || item.sentiment_hint;
            return `<span class="badge badge-theme">${escapeHtml(getThemeLabel(t))} · ${escapeHtml(getSentimentLabel(aspSent))}</span>`;
          })
          .join("");

        const statusBadges = [
          isAbstention ? '<span class="badge badge-quarantine">Chưa gán chủ đề (Cần rà soát)</span>' : "",
          isUnresolved ? '<span class="badge badge-priority">Chưa chốt (Cần trọng tài)</span>' : "",
        ].join("");

        const aspectRows = ALL_THEMES.map((t) => {
          const checked = item.themes.includes(t);
          const aspSent = aspects[t] || item.sentiment_hint || "neutral";
          return `
            <div class="aspect-edit-pill">
              <label class="check-pill">
                <input type="checkbox" data-theme-cb="${item.id}" value="${t}" ${checked ? "checked" : ""}>
                ${escapeHtml(getThemeLabel(t))}
              </label>
              <select class="aspect-sent-select ${checked ? "" : "hidden"}" data-aspect-sent="${item.id}:${t}">
                <option value="negative" ${aspSent === "negative" ? "selected" : ""}>Tiêu cực</option>
                <option value="positive" ${aspSent === "positive" ? "selected" : ""}>Tích cực</option>
                <option value="mixed" ${aspSent === "mixed" ? "selected" : ""}>Hỗn hợp</option>
                <option value="neutral" ${aspSent === "neutral" ? "selected" : ""}>Trung lập</option>
              </select>
            </div>
          `;
        }).join("");

        const evidenceListHtml = (item.evidence || []).length
          ? item.evidence
              .map((ev) => {
                const isAi = String(ev.label || "").startsWith("ai:");
                const srcLabel = isAi ? "Colab AI" : "Luật từ khóa";
                const rawLbl = String(ev.label || "").replace(/^ai:/, "");
                const dispLbl = ALL_THEMES.includes(rawLbl) ? getThemeLabel(rawLbl) : rawLbl;
                return `<div class="evidence-row"><span class="mono">[${ev.start}..${ev.end}]</span> <strong>${escapeHtml(dispLbl)}</strong> (${srcLabel}): "${escapeHtml(ev.quote)}"</div>`;
              })
              .join("")
          : '<div class="subtitle">Không có đoạn trích tự động khớp từ khóa.</div>';

        const overrideInfo = item.override_at
          ? `<div class="override-meta">Lần sửa nhãn gần nhất: ${escapeHtml(item.override_by_role || "?")} @ ${escapeHtml(item.override_at)}${item.override_reason ? ` — Lý do: ${escapeHtml(item.override_reason)}` : ""}</div>`
          : "";

        return `
        <article class="item-card ${hasP ? "has-priority" : ""}">
          <div class="item-meta">
            <strong>${escapeHtml(item.record_id)} (v${escapeHtml(item.record_version)})</strong>
            <span>Phạm vi: ${item.access_label === "restricted" ? "Hạn chế" : "Nội bộ"}</span>
            <span>Mã khách: ${escapeHtml(item.customer_key || "Chưa rõ")}</span>
            <span>Mã vụ việc: ${escapeHtml(item.case_key || "Chưa rõ")}</span>
            <span>Cảm xúc chung: ${escapeHtml(getSentimentLabel(item.sentiment_hint))}</span>
          </div>
          <div class="item-text">${highlightText(item.text, item.evidence)}</div>
          <div class="badge-row">
            ${flagsHtml}
            ${themeBadges}
            ${statusBadges}
          </div>
          <details class="evidence-details">
            <summary>Xem chi tiết phạm vi trích đoạn (${(item.evidence || []).length})</summary>
            <div class="evidence-list">${evidenceListHtml}</div>
          </details>
          ${overrideInfo}
          <div class="review-bar" style="flex-direction: column; align-items: stretch;">
            <div class="aspect-edit-grid">${aspectRows}</div>
            <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap; margin-top:6px;">
              <select data-sentiment-for="${item.id}" title="Cảm xúc tổng thể">
                <option value="negative" ${item.sentiment_hint === "negative" ? "selected" : ""}>Chung: Tiêu cực</option>
                <option value="positive" ${item.sentiment_hint === "positive" ? "selected" : ""}>Chung: Tích cực</option>
                <option value="mixed" ${item.sentiment_hint === "mixed" ? "selected" : ""}>Chung: Hỗn hợp</option>
                <option value="neutral" ${item.sentiment_hint === "neutral" ? "selected" : ""}>Chung: Trung lập</option>
              </select>
              <label class="check-pill">
                <input type="checkbox" data-unresolved-for="${item.id}" ${isUnresolved ? "checked" : ""}>
                Chưa chốt (Cần trọng tài)
              </label>
              <input class="review-note-input" type="text" data-reason-for="${item.id}" value="${escapeHtml(item.override_reason || "")}" placeholder="Nhập lý do sửa nhãn (nếu có)...">
              <button class="btn btn-ok btn-sm" data-save-themes="${item.id}">Lưu chỉnh sửa nhãn</button>
            </div>
          </div>
        </article>
      `;
      })
      .join("");

    list.querySelectorAll("[data-theme-cb]").forEach((cb) => {
      cb.addEventListener("change", () => {
        const sel = list.querySelector(`[data-aspect-sent="${cb.dataset.themeCb}:${cb.value}"]`);
        if (sel) sel.classList.toggle("hidden", !cb.checked);
      });
    });

    list.querySelectorAll("[data-save-themes]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.dataset.saveThemes;
        const selected = [...list.querySelectorAll(`[data-theme-cb="${id}"]:checked`)].map((cb) => cb.value);
        const aspectSentiments = {};
        for (const t of selected) {
          const sel = list.querySelector(`[data-aspect-sent="${id}:${t}"]`);
          if (sel) aspectSentiments[t] = sel.value;
        }
        const sent = list.querySelector(`[data-sentiment-for="${id}"]`).value;
        const reason = list.querySelector(`[data-reason-for="${id}"]`).value;
        const unresolved = list.querySelector(`[data-unresolved-for="${id}"]`).checked;
        try {
          await api(`/api/items/${id}/themes`, {
            method: "POST",
            body: JSON.stringify({
              themes: selected,
              aspect_sentiments: aspectSentiments,
              sentiment_hint: sent,
              reason,
              adjudication_status: unresolved ? "unresolved" : "resolved",
            }),
          });
          showToast(`Đã cập nhật nhãn & cảm xúc khía cạnh cho bản ghi #${id}.`);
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
    classifyState.filterMode = btn.dataset.filter;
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
