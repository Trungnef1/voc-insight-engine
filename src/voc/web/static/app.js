async function refreshIntakePage() {
  const resetBtn = document.getElementById("btn-reset");
  if (resetBtn) {
    const isAdmin = getActiveRole() === "admin";
    resetBtn.disabled = !isAdmin;
    resetBtn.title = isAdmin ? "Xóa toàn bộ dữ liệu phiên hiện tại" : "Chỉ vai trò Admin được phép xóa dữ liệu";
  }
  try {
    const [summary, qData] = await Promise.all([
      api("/api/summary"),
      api("/api/items?status=quarantined"),
    ]);

    document.getElementById("kpi-received").textContent = summary.manifest.received;
    document.getElementById("kpi-batches").textContent = `${summary.manifest.batches} batch đã nạp`;
    document.getElementById("kpi-accepted").textContent = summary.units.items;
    document.getElementById("kpi-units").textContent =
      `Cases: ${summary.units.cases} | Customers: ${summary.units.known_customers}`;
    document.getElementById("kpi-quarantined").textContent = summary.manifest.quarantined;
    document.getElementById("kpi-dup").textContent =
      `Retry trùng lặp: ${summary.manifest.duplicate_retries}`;
    document.getElementById("kpi-priority").textContent = summary.priority_count;
    document.getElementById("kpi-unknown-date").textContent = summary.manifest.unknown_date;

    const tbody = document.getElementById("batch-table-body");
    if (!summary.recent_batches.length) {
      tbody.innerHTML = '<tr><td colspan="7" class="empty-state">Chưa có batch nào. Bấm "Nạp 3 file CSV mẫu" ở góc trên.</td></tr>';
    } else {
      tbody.innerHTML = summary.recent_batches.map((b) => `
        <tr>
          <td class="mono">${escapeHtml(b.batch_id)}</td>
          <td>${escapeHtml(b.source_name)}</td>
          <td class="mono">${escapeHtml(b.schema_name)}</td>
          <td class="mono">${b.received}</td>
          <td class="mono">${b.accepted}</td>
          <td class="mono">${b.quarantined}</td>
          <td class="mono">${b.duplicate_retries}</td>
        </tr>
      `).join("");
    }

    document.getElementById("quarantine-count-label").textContent = `${qData.count} bản ghi`;
    const qList = document.getElementById("quarantine-list");
    if (!qData.items.length) {
      qList.innerHTML = '<div class="empty-state">Không có bản ghi nào đang bị cách ly.</div>';
    } else {
      qList.innerHTML = qData.items.map((item) => `
        <article class="item-card is-quarantined">
          <div class="item-meta">
            <strong>${escapeHtml(item.record_id || "(thiếu ID)")} v${escapeHtml(item.record_version || "?")}</strong>
            <span>Schema: ${escapeHtml(item.schema_name)}</span>
            <span>Access: ${escapeHtml(item.access_label || "internal")}</span>
            <span>Role: ${escapeHtml(item.author_role || "unknown")}</span>
          </div>
          <div class="item-text">${escapeHtml(item.text || "(Văn bản trống)")}</div>
          <div class="badge-row">
            <span class="badge badge-quarantine">REASON: ${escapeHtml(item.quarantine_reason)}</span>
          </div>
        </article>
      `).join("");
    }
  } catch (err) {
    showToast(err.message, true);
  }
}

document.getElementById("btn-load-sample").addEventListener("click", async () => {
  try {
    const res = await api("/api/sample/load", { method: "POST" });
    showToast(`Đã nạp ${res.loaded} file CSV mẫu.`);
    await refreshIntakePage();
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById("btn-reset").addEventListener("click", async () => {
  try {
    await api("/api/reset", { method: "POST" });
    showToast("Đã xóa toàn bộ dữ liệu phiên.");
    await refreshIntakePage();
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById("csv-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("csv-file");
  const file = input.files && input.files[0];
  if (!file) {
    showToast("Vui lòng chọn file CSV.", true);
    return;
  }
  try {
    const csvText = await file.text();
    const res = await api("/api/intake/csv", {
      method: "POST",
      body: JSON.stringify({
        schema: document.getElementById("csv-schema").value,
        filename: file.name,
        csv_text: csvText,
      }),
    });
    const m = res.manifest;
    showToast(`Batch ${res.batch_id}: received=${m.received}, accepted=${m.accepted}, quarantined=${m.quarantined}.`);
    input.value = "";
    await refreshIntakePage();
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById("single-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const res = await api("/api/intake/single", {
      method: "POST",
      body: JSON.stringify({
        schema: document.getElementById("f-schema").value,
        customer_key: document.getElementById("f-customer").value,
        case_key: document.getElementById("f-case").value,
        access_label: document.getElementById("f-access").value,
        rating: document.getElementById("f-rating").value,
        text: document.getElementById("f-text").value,
      }),
    });
    showToast(`Đã nạp bản ghi (accepted=${res.manifest.accepted}, quarantined=${res.manifest.quarantined}).`);
    document.getElementById("f-text").value = "";
    document.getElementById("f-rating").value = "";
    await refreshIntakePage();
  } catch (err) {
    showToast(err.message, true);
  }
});

mountTopbar("intake", refreshIntakePage);
refreshIntakePage();
