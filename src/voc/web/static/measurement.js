async function refreshMeasurement() {
  try {
    const summary = await api("/api/summary");
    const sharedMode = document.getElementById("toggle-shared-mode").checked;

    renderSec04Grid("sec04-grid", summary.disclosure);

    document.getElementById("m-items").textContent = summary.units.items;
    document.getElementById("m-cases").textContent = summary.units.cases;
    document.getElementById("m-unk-cases").textContent = `Unknown case: ${summary.units.unknown_case_items}`;
    document.getElementById("m-customers").textContent = summary.units.known_customers;
    document.getElementById("m-unk-cust").textContent = `Unknown customer: ${summary.units.unknown_customer_items}`;
    document.getElementById("m-nps").textContent = summary.nps === null ? "N/A" : summary.nps;
    document.getElementById("m-nps-sub").textContent =
      `P(9-10): ${summary.nps_breakdown.promoters} | N(7-8): ${summary.nps_breakdown.passives} | D(0-6): ${summary.nps_breakdown.detractors}`;
    document.getElementById("m-priority").textContent = summary.priority_count;

    const tbody = document.getElementById("theme-table-body");
    tbody.innerHTML = summary.themes.map((t) => {
      const hide = sharedMode && t.suppressed;
      const statusBadge = t.suppressed
        ? `<span class="badge badge-quarantine">SUPPRESSED (${escapeHtml(t.suppression_reason)})</span>`
        : `<span class="badge badge-status-approved">OK</span>`;
      return `
        <tr>
          <td>${escapeHtml(getThemeLabel(t.theme_name))}</td>
          <td class="mono">${hide ? "[HIDDEN]" : t.count}</td>
          <td class="mono">${hide ? "[HIDDEN]" : (t.share_pct === null ? "N/A" : `${t.share_pct}%`)}</td>
          <td class="mono">${hide ? "< 5 / COMP" : t.distinct_customers}</td>
          <td>${statusBadge}</td>
        </tr>
      `;
    }).join("");

    const pBody = document.getElementById("period-table-body");
    const periods = summary.disclosure.periods || [];
    if (!periods.length) {
      pBody.innerHTML = '<tr><td colspan="4" class="empty-state">Chưa có bản ghi nào có ngày hợp lệ và mã khách định danh.</td></tr>';
    } else {
      pBody.innerHTML = periods.map((p) => `
        <tr>
          <td class="mono">${escapeHtml(p.period)}</td>
          <td class="mono">${sharedMode && p.suppressed ? "[HIDDEN]" : p.distinct_customers}</td>
          <td>${p.suppressed ? '<span class="badge badge-quarantine">BLOCKED (&lt; 5)</span>' : '<span class="badge badge-status-approved">PASS</span>'}</td>
          <td>${p.diff_safe ? '<span class="badge badge-status-approved">SAFE</span>' : '<span class="badge badge-quarantine">DIFF_RISK</span>'}</td>
        </tr>
      `).join("");
    }
  } catch (err) {
    showToast(err.message, true);
  }
}

document.getElementById("toggle-shared-mode").addEventListener("change", refreshMeasurement);
mountTopbar("measurement", refreshMeasurement);
refreshMeasurement();
