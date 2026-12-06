const reviewState = {
  tab: "pending",
};

async function refreshReviewPage() {
  try {
    const [itemsData, actionsData] = await Promise.all([
      api(`/api/items?status=accepted&review_status=${reviewState.tab}`),
      api("/api/actions"),
    ]);

    const canReview = ["reviewer", "admin"].includes(getActiveRole());
    const queue = document.getElementById("review-queue");
    if (!itemsData.items.length) {
      queue.innerHTML = `<div class="empty-state">Không có bản ghi ở trạng thái "${reviewState.tab}".</div>`;
    } else {
      queue.innerHTML = itemsData.items.map((item) => `
        <article class="item-card ${item.priority_flags.length ? "has-priority" : ""}">
          <div class="item-meta">
            <strong>${escapeHtml(item.record_id)} v${escapeHtml(item.record_version)}</strong>
            <span>Customer: ${escapeHtml(item.customer_key || "unknown")}</span>
            <span>Access: ${escapeHtml(item.access_label || "internal")}</span>
          </div>
          <div class="item-text">${highlightText(item.text, item.evidence)}</div>
          <div class="badge-row">
            ${item.priority_flags.map((f) => `<span class="badge badge-priority">${escapeHtml(f.rule_id)}: ${escapeHtml(f.keyword)}</span>`).join("")}
            ${item.themes.map((t) => `<span class="badge badge-theme">${escapeHtml(getThemeLabel(t))}</span>`).join("")}
          </div>
          <div class="review-bar">
            <input class="review-note-input" type="text" data-rnote="${item.id}" value="${escapeHtml(item.review_note)}" placeholder="Ghi chú duyệt...">
            <button class="btn btn-ok btn-sm" data-rbtn="approved" data-id="${item.id}" ${canReview ? "" : 'disabled title="Chỉ Reviewer/Admin được duyệt"'}>Duyệt</button>
            <button class="btn btn-danger btn-sm" data-rbtn="rejected" data-id="${item.id}" ${canReview ? "" : 'disabled title="Chỉ Reviewer/Admin được từ chối"'}>Từ chối</button>
            <button class="btn btn-secondary btn-sm" data-rbtn="pending" data-id="${item.id}" ${canReview ? "" : 'disabled title="Chỉ Reviewer/Admin được cập nhật"'}>Pending</button>
          </div>
        </article>
      `).join("");

      queue.querySelectorAll("[data-rbtn]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const id = btn.dataset.id;
          const note = queue.querySelector(`[data-rnote="${id}"]`).value;
          try {
            await api(`/api/items/${id}/review`, {
              method: "POST",
              body: JSON.stringify({ review_status: btn.dataset.rbtn, review_note: note }),
            });
            showToast(`Đã cập nhật bản ghi #${id} -> ${btn.dataset.rbtn}.`);
            await refreshReviewPage();
          } catch (err) {
            showToast(err.message, true);
          }
        });
      });
    }

    const actionsBox = document.getElementById("actions-list");
    if (!actionsData.actions.length) {
      actionsBox.innerHTML = '<div class="empty-state">Chưa có đề xuất hành động nội bộ nào.</div>';
    } else {
      actionsBox.innerHTML = actionsData.actions.map((a) => `
        <article class="item-card">
          <div class="item-meta">
            <strong>#${a.id} // ${escapeHtml(a.title)}</strong>
            <span class="badge badge-theme">${escapeHtml(getThemeLabel(a.theme_name))}</span>
          </div>
          <div class="badge-row">
            <span class="badge">Owner: ${escapeHtml(a.owner)}</span>
            <span class="badge">Due: ${escapeHtml(a.due_date || "chưa đặt")}</span>
            <span class="badge">Ref: ${escapeHtml(a.evidence_ref || "N/A")}</span>
            <span class="badge ${["accepted", "implemented", "outcome_reviewed", "completed"].includes(a.status) ? "badge-status-approved" : a.status === "rejected" ? "badge-status-rejected" : "badge-quarantine"}">
              ${escapeHtml(a.status.toUpperCase())}
            </span>
          </div>
          ${a.outcome_note ? `<div class="override-meta">Bằng chứng triển khai / kết quả (INS 07): ${escapeHtml(a.outcome_note)}${a.completed_at ? ` (${escapeHtml(a.completed_at)})` : ""}</div>` : ""}
          <div class="review-bar" style="flex-wrap:wrap;">
            <input class="review-note-input" type="text" data-outcome-for="${a.id}" value="${escapeHtml(a.outcome_note || "")}" placeholder="Bằng chứng chủ sở hữu / kết quả thực tế (bắt buộc cho Outcome Reviewed)...">
            <button class="btn btn-ok btn-sm" data-astatus="accepted" data-aid="${a.id}" ${canReview ? "" : "disabled"}>Chấp nhận (Accept)</button>
            <button class="btn btn-primary btn-sm" data-astatus="implemented" data-aid="${a.id}" ${canReview ? "" : "disabled"}>Đã triển khai (Implemented)</button>
            <button class="btn btn-primary btn-sm" data-astatus="outcome_reviewed" data-aid="${a.id}" ${canReview ? "" : "disabled"}>Đánh giá KQ (Outcome Reviewed)</button>
            <button class="btn btn-warn btn-sm" data-astatus="deferred" data-aid="${a.id}" ${canReview ? "" : "disabled"}>Tạm hoãn (Defer)</button>
            <button class="btn btn-danger btn-sm" data-astatus="rejected" data-aid="${a.id}" ${canReview ? "" : "disabled"}>Từ chối (Reject)</button>
          </div>
        </article>
      `).join("");

      actionsBox.querySelectorAll("[data-astatus]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const outcomeNote = actionsBox.querySelector(`[data-outcome-for="${btn.dataset.aid}"]`).value;
          try {
            await api(`/api/actions/${btn.dataset.aid}/status`, {
              method: "POST",
              body: JSON.stringify({ status: btn.dataset.astatus, outcome_note: outcomeNote }),
            });
            showToast(`Đã cập nhật hành động #${btn.dataset.aid} -> ${btn.dataset.astatus}.`);
            await refreshReviewPage();
          } catch (err) {
            showToast(err.message, true);
          }
        });
      });
    }
  } catch (err) {
    showToast(err.message, true);
  }
}

document.querySelectorAll("[data-rtab]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-rtab]").forEach((el) => el.classList.remove("active"));
    btn.classList.add("active");
    reviewState.tab = btn.dataset.rtab;
    refreshReviewPage();
  });
});

document.getElementById("action-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await api("/api/actions", {
      method: "POST",
      body: JSON.stringify({
        title: document.getElementById("a-title").value,
        theme_name: document.getElementById("a-theme").value,
        owner: document.getElementById("a-owner").value,
        due_date: document.getElementById("a-due").value,
        evidence_ref: document.getElementById("a-ref").value,
      }),
    });
    showToast("Đã tạo đề xuất hành động nội bộ.");
    document.getElementById("a-title").value = "";
    document.getElementById("a-owner").value = "";
    document.getElementById("a-ref").value = "";
    await refreshReviewPage();
  } catch (err) {
    showToast(err.message, true);
  }
});

mountTopbar("review", refreshReviewPage);
refreshReviewPage();
