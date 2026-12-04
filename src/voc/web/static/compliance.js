const complianceState = {
  status: "all",
  group: "all",
  search: "",
  data: null,
};

function statusBadge(status) {
  if (status === "done") return '<span class="badge badge-status-approved">ĐÃ XONG</span>';
  if (status === "partial") return '<span class="badge badge-quarantine">MỘT PHẦN</span>';
  if (status === "out_of_scope") return '<span class="badge">NGOÀI PHẠM VI</span>';
  return '<span class="badge badge-status-rejected">CHƯA LÀM</span>';
}

function renderCompliance() {
  const payload = complianceState.data;
  if (!payload) return;

  const s = payload.summary;
  document.getElementById("c-total").textContent = s.total;
  document.getElementById("c-done").textContent = s.done;
  document.getElementById("c-partial").textContent = s.partial;
  document.getElementById("c-pending").textContent = s.pending;

  const rfpBtn = document.getElementById("btn-open-rfp");
  if (!s.rfp_available) {
    rfpBtn.classList.add("hidden");
  }

  const q = complianceState.search.trim().toLowerCase();
  const filtered = (payload.items || []).filter((item) => {
    if (complianceState.status !== "all" && item.status !== complianceState.status) return false;
    if (complianceState.group !== "all" && item.group !== complianceState.group) return false;
    if (q) {
      const hay = `${item.req_id} ${item.summary} ${item.note} ${(item.evidence_files || []).join(" ")}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });

  const tbody = document.getElementById("compliance-table-body");
  if (!filtered.length) {
    tbody.innerHTML = '<tr><td colspan="5" class="empty-state">Không có yêu cầu nào khớp bộ lọc.</td></tr>';
    return;
  }

  tbody.innerHTML = filtered
    .map((item) => {
      const filesHtml = (item.evidence_files || []).length
        ? `<div class="mono" style="font-size:11px; color:var(--cyan); margin-bottom:4px;">${item.evidence_files.map(escapeHtml).join(", ")}</div>`
        : "";
      const rfpLink = s.rfp_available
        ? `<a class="btn btn-secondary btn-sm" href="${escapeHtml(item.rfp_anchor)}" target="_blank" rel="noopener">Xem RFP</a>`
        : "";
      return `
        <tr>
          <td class="mono"><strong>${escapeHtml(item.req_id)}</strong><br><span class="subtitle">${escapeHtml(item.owner_role)}</span></td>
          <td>${escapeHtml(item.summary)}</td>
          <td>${statusBadge(item.status)}</td>
          <td>${filesHtml}<span style="font-size:12px;">${escapeHtml(item.note)}</span></td>
          <td>
            <div style="display:flex; gap:6px; flex-wrap:wrap;">
              <a class="btn btn-ok btn-sm" href="${escapeHtml(item.workspace_route)}">Mở màn hình</a>
              ${rfpLink}
            </div>
          </td>
        </tr>
      `;
    })
    .join("");
}

async function loadCompliance() {
  try {
    complianceState.data = await api("/api/compliance");
    renderCompliance();
  } catch (err) {
    showToast(err.message, true);
  }
}

document.querySelectorAll("[data-cstatus]").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("[data-cstatus]").forEach((el) => el.classList.remove("active"));
    btn.classList.add("active");
    complianceState.status = btn.dataset.cstatus;
    renderCompliance();
  });
});

document.getElementById("c-group-filter").addEventListener("change", (e) => {
  complianceState.group = e.target.value;
  renderCompliance();
});

document.getElementById("c-search").addEventListener("input", (e) => {
  complianceState.search = e.target.value;
  renderCompliance();
});

mountTopbar("compliance", renderCompliance);
loadCompliance();
