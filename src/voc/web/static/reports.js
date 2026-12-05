function buildMarkdownReport(r) {
  const s = r.summary;
  const d = s.disclosure || {};
  const lines = [
    `# ${r.title}`,
    `- Trạng thái: ${r.status} | Vai trò tạo: ${r.created_by_role} | Ngày: ${r.created_at}`,
    `- SEC 04 (k>=5): ${d.overall_threshold_met ? "PASS" : "BLOCKED"} (${s.units.known_customers} khách định danh)`,
    `- Số liệu xác định: Items=${s.units.items}, Cases=${s.units.cases}, Customers=${s.units.known_customers}, Priority=${s.priority_count}, NPS=${s.nps === null ? "N/A" : s.nps}`,
    "",
    "## Phân bổ chủ đề (đã áp dụng SEC 04)",
  ];
  for (const t of s.themes || []) {
    const label = getThemeLabel(t.theme_name);
    if (t.suppressed) {
      lines.push(`- ${label}: [ĐÃ ẨN - ${t.suppression_reason}]`);
    } else {
      lines.push(`- ${label}: ${t.count} (${t.share_pct}%)`);
    }
  }
  if (r.notes) {
    lines.push("", "## Giả thuyết / Ghi chú nội bộ", r.notes);
  }
  lines.push("", "## Phụ lục trích dẫn nguồn");
  for (const c of r.citations || []) {
    lines.push(`- [${c.record_id}] (${c.customer_key} / ${c.case_key}): ${c.text}`);
  }
  return lines.join("\n");
}

function csvCell(val) {
  const s = String(val ?? "");
  return /[",\n\r]/.test(s) ? `"${s.replaceAll('"', '""')}"` : s;
}

function buildCsvReport(r) {
  const s = r.summary;
  const rows = [
    ["section", "key", "value", "extra"],
    ["meta", "report_id", r.id, r.status],
    ["meta", "title", r.title, r.created_at],
    ["meta", "created_by_role", r.created_by_role, ""],
    ["kpi", "items", s.units.items, ""],
    ["kpi", "cases", s.units.cases, ""],
    ["kpi", "known_customers", s.units.known_customers, ""],
    ["kpi", "priority_count", s.priority_count, ""],
    ["kpi", "nps", s.nps === null ? "N/A" : s.nps, ""],
  ];
  for (const t of s.themes || []) {
    const label = getThemeLabel(t.theme_name);
    if (t.suppressed) {
      rows.push(["theme", label, "[ĐÃ ẨN]", t.suppression_reason]);
    } else {
      rows.push(["theme", label, t.count, `${t.share_pct}%`]);
    }
  }
  return "\uFEFF" + rows.map((row) => row.map(csvCell).join(",")).join("\r\n");
}

async function refreshReports() {
  try {
    const [summary, data] = await Promise.all([
      api("/api/summary"),
      api("/api/reports"),
    ]);
    renderSec04Grid("sec04-grid", summary.disclosure);

    const list = document.getElementById("reports-list");
    if (!data.reports.length) {
      list.innerHTML = '<div class="empty-state">Chưa có báo cáo nào. Nhập tiêu đề ở cột trái và bấm "Sinh Báo cáo (Draft)".</div>';
      return;
    }

    const canApprove = ["reviewer", "admin"].includes(getActiveRole());
    list.innerHTML = data.reports.map((r) => {
      const s = r.summary;
      const d = s.disclosure || {};
      const statusCls =
        r.status === "approved"
          ? "badge-status-approved"
          : r.status === "rejected" || r.status === "superseded"
            ? "badge-status-rejected"
            : "badge-quarantine";

      const supersededBanner = r.status === "superseded"
        ? `<div class="filter-bar" style="border-color:var(--red); color:var(--red); background:var(--red-dim);">SUPERSEDED (${escapeHtml(r.superseded_at || "")}): ${escapeHtml(r.superseded_reason || "Dữ liệu nguồn/nhãn đã thay đổi (DAT 08 / INS 05)")}</div>`
        : "";

      const citationsHtml = (r.citations || []).slice(0, 6).map((c) => `
        <div class="item-text" style="margin-bottom:6px; font-size:12px;">
          <span class="mono" style="color:var(--cyan);">[${escapeHtml(c.record_id)} | ${escapeHtml(c.customer_key)} | ${escapeHtml(c.case_key)}]</span>
          ${escapeHtml(c.text)}
        </div>
      `).join("");

      return `
        <article class="item-card">
          <div class="item-meta">
            <strong>#${r.id} // ${escapeHtml(r.title)}</strong>
            <span>Tạo bởi: ${escapeHtml(r.created_by_role)}</span>
            <span>${escapeHtml(r.created_at)}</span>
            <span class="badge ${statusCls}">${escapeHtml(r.status.toUpperCase())}</span>
          </div>
          <div class="badge-row">
            <span class="badge">Items: ${s.units.items}</span>
            <span class="badge">Cases: ${s.units.cases}</span>
            <span class="badge">Customers: ${s.units.known_customers}</span>
            <span class="badge badge-priority">Priority: ${s.priority_count}</span>
            <span class="badge ${d.overall_threshold_met ? "badge-status-approved" : "badge-quarantine"}">
              SEC 04: ${d.overall_threshold_met ? "PASS" : "SUPPRESSED (<5)"}
            </span>
          </div>
          ${supersededBanner}
          ${r.notes ? `<p class="subtitle" style="margin-bottom:10px;"><strong>Ghi chú:</strong> ${escapeHtml(r.notes)}</p>` : ""}
          ${citationsHtml || '<div class="empty-state">Không có trích dẫn.</div>'}
          <div class="review-bar">
            <button class="btn btn-warn btn-sm" data-rstatus="under_review" data-rid="${r.id}" ${r.status === "draft" ? "" : "disabled"}>Gửi duyệt</button>
            <button class="btn btn-ok btn-sm" data-rstatus="approved" data-rid="${r.id}" ${canApprove && r.status === "under_review" ? "" : 'disabled title="Chỉ Reviewer/Admin phê duyệt báo cáo ở trạng thái under_review"'}>Phê duyệt (Reviewer)</button>
            <button class="btn btn-danger btn-sm" data-rstatus="rejected" data-rid="${r.id}" ${canApprove && r.status === "under_review" ? "" : 'disabled title="Chỉ Reviewer/Admin từ chối báo cáo ở trạng thái under_review"'}>Từ chối</button>
            <button class="btn btn-secondary btn-sm" data-export-rid="${r.id}">Tải Markdown</button>
            <button class="btn btn-secondary btn-sm" data-export-csv="${r.id}">Tải CSV</button>
            <button class="btn btn-secondary btn-sm" data-print-report="${r.id}">In / Lưu PDF</button>
          </div>
        </article>
      `;
    }).join("");

    list.querySelectorAll("[data-rstatus]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await api(`/api/reports/${btn.dataset.rid}/status`, {
            method: "POST",
            body: JSON.stringify({ status: btn.dataset.rstatus }),
          });
          showToast(`Đã chuyển báo cáo #${btn.dataset.rid} -> ${btn.dataset.rstatus}.`);
          await refreshReports();
        } catch (err) {
          showToast(err.message, true);
        }
      });
    });

    list.querySelectorAll("[data-export-rid]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const rep = data.reports.find((x) => String(x.id) === btn.dataset.exportRid);
        if (!rep) return;
        const blob = new Blob([buildMarkdownReport(rep)], { type: "text/markdown;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `voc_report_${rep.id}.md`;
        a.click();
      });
    });

    list.querySelectorAll("[data-export-csv]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const rep = data.reports.find((x) => String(x.id) === btn.dataset.exportCsv);
        if (!rep) return;
        const blob = new Blob([buildCsvReport(rep)], { type: "text/csv;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `voc_report_${rep.id}.csv`;
        a.click();
      });
    });

    list.querySelectorAll("[data-print-report]").forEach((btn) => {
      btn.addEventListener("click", () => window.print());
    });
  } catch (err) {
    showToast(err.message, true);
  }
}

document.getElementById("report-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const rep = await api("/api/reports", {
      method: "POST",
      body: JSON.stringify({
        title: document.getElementById("r-title").value,
        notes: document.getElementById("r-notes").value,
      }),
    });
    showToast(`Đã tạo báo cáo #${rep.id} (${rep.status}).`);
    document.getElementById("r-title").value = "";
    document.getElementById("r-notes").value = "";
    await refreshReports();
  } catch (err) {
    showToast(err.message, true);
  }
});

mountTopbar("reports", refreshReports);
refreshReports();
