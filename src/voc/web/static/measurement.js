async function refreshMeasurement() {
  try {
    const toggleEl = document.getElementById("toggle-shared-mode");
    const requestedMode = toggleEl.checked ? "shared" : "internal";
    const [summary, groupData] = await Promise.all([
      api(`/api/summary?mode=${requestedMode}`),
      api("/api/groups?include_reversed=true"),
    ]);

    // SEC 04: Analyst cannot disable shared mode (server enforces shared regardless)
    if (!summary.can_view_restricted) {
      toggleEl.checked = true;
      toggleEl.disabled = true;
      toggleEl.title = "SEC 04: Vai trò Analyst luôn bị cưỡng chế chế độ chia sẻ ở phía server.";
    } else {
      toggleEl.disabled = false;
      toggleEl.title = "";
    }

    const sharedEnforced = summary.view_mode === "shared";
    renderSec04Grid("sec04-grid", summary.disclosure);

    document.getElementById("m-items").textContent = summary.units.items;
    document.getElementById("m-cases").textContent = summary.units.cases;
    document.getElementById("m-unk-cases").textContent = `Unknown case: ${summary.units.unknown_case_items}`;
    document.getElementById("m-customers").textContent = summary.units.known_customers;
    document.getElementById("m-unk-cust").textContent = `Unknown customer: ${summary.units.unknown_customer_items}`;
    document.getElementById("m-nps").textContent = summary.nps === null ? "N/A" : summary.nps;
    document.getElementById("m-nps-sub").textContent =
      `P(9-10): ${summary.nps_breakdown.promoters} | N(7-8): ${summary.nps_breakdown.passives} | D(0-6): ${summary.nps_breakdown.detractors}`;

    const csatEl = document.getElementById("m-csat");
    const csatSub = document.getElementById("m-csat-sub");
    if (csatEl && csatSub) {
      if (summary.csat) {
        csatEl.textContent = `${summary.csat.score_pct}%`;
        csatSub.textContent = `Hài lòng (>=${summary.csat.satisfied_min}): ${summary.csat.satisfied}/${summary.csat.eligible} (scale ${summary.csat.scale})`;
      } else {
        csatEl.textContent = "N/A";
        csatSub.textContent = "Chưa có rating khảo sát 1-5";
      }
    }

    document.getElementById("m-priority").textContent = summary.priority_count;

    // Render visual charts (Theme Stacked Sentiment + Channel Mix + NPS Breakdown)
    renderThemeSentimentBars(summary.themes || [], sharedEnforced);
    renderChannelMixBars(summary.channel_mix || [], sharedEnforced);
    renderNpsBreakdownBars(summary.nps_breakdown || {}, summary.rating_count || 0);

    const tbody = document.getElementById("theme-table-body");
    tbody.innerHTML = summary.themes.map((t) => {
      const hidden = t.count === null || (sharedEnforced && t.suppressed);
      const statusBadge = t.suppressed
        ? `<span class="badge badge-quarantine">SUPPRESSED (${escapeHtml(t.suppression_reason)})</span>`
        : `<span class="badge badge-status-approved">OK</span>`;
      return `
        <tr>
          <td>${escapeHtml(getThemeLabel(t.theme_name))}</td>
          <td class="mono">${hidden ? "[SUPPRESSED]" : t.count}</td>
          <td class="mono">${hidden ? "[SUPPRESSED]" : (t.share_pct === null ? "N/A" : `${t.share_pct}%`)}</td>
          <td class="mono">${hidden ? "< 5 / COMP" : t.distinct_customers}</td>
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
          <td class="mono">${p.distinct_customers === null ? "[SUPPRESSED]" : p.distinct_customers}</td>
          <td>${p.suppressed ? '<span class="badge badge-quarantine">BLOCKED (&lt; 5)</span>' : '<span class="badge badge-status-approved">PASS</span>'}</td>
          <td>${p.diff_safe ? '<span class="badge badge-status-approved">SAFE</span>' : '<span class="badge badge-quarantine">DIFF_RISK</span>'}</td>
        </tr>
      `).join("");
    }

    renderTrends(summary.trends);
    renderGroups(groupData, summary.can_view_restricted);
  } catch (err) {
    showToast(err.message, true);
  }
}

function renderThemeSentimentBars(themes, sharedEnforced) {
  const box = document.getElementById("theme-sentiment-bars");
  if (!box) return;
  if (!themes.length) {
    box.innerHTML = '<div class="empty-state">Chưa có dữ liệu phân loại chủ đề.</div>';
    return;
  }

  const visibleCounts = themes
    .filter((t) => t.count !== null && !(sharedEnforced && t.suppressed))
    .map((t) => t.count || 0);
  const maxCount = Math.max(1, ...visibleCounts);

  box.innerHTML = themes
    .map((t) => {
      const locked = t.count === null || t.sentiment_breakdown === null || (sharedEnforced && t.suppressed);
      const label = `${escapeHtml(getThemeLabel(t.theme_name))} <span class="mono" style="color:var(--muted); font-size:11px;">(${escapeHtml(t.theme_name)})</span>`;
      if (locked) {
        const reason = t.suppression_reason || "below_k5";
        return `
          <div class="vbar-row">
            <div class="vbar-head">
              <span>${label}</span>
              <span class="mono vbar-locked-label">LOCKED SEC 04 (${escapeHtml(reason)})</span>
            </div>
            <div class="vbar-track vbar-track-locked" title="SEC 04: Phân khúc bị ẩn phía server do dưới 5 khách định danh hoặc ẩn ô bù trừ"></div>
          </div>
        `;
      }

      const sb = t.sentiment_breakdown || { positive: 0, neutral: 0, mixed: 0, negative: 0 };
      const count = t.count || 0;
      const shareStr = t.share_pct === null ? "0%" : `${t.share_pct}%`;
      const posW = (sb.positive / maxCount) * 100;
      const neuW = (sb.neutral / maxCount) * 100;
      const mixW = (sb.mixed / maxCount) * 100;
      const negW = (sb.negative / maxCount) * 100;
      const titleTip = `Positive: ${sb.positive} | Neutral: ${sb.neutral} | Mixed: ${sb.mixed} | Negative: ${sb.negative}`;

      return `
        <div class="vbar-row">
          <div class="vbar-head">
            <span>${label}</span>
            <span class="mono vbar-metric">${count} items (${shareStr})</span>
          </div>
          <div class="vbar-track" title="${escapeHtml(titleTip)}">
            ${posW > 0 ? `<div class="vseg-pos" style="width:${posW.toFixed(2)}%"></div>` : ""}
            ${neuW > 0 ? `<div class="vseg-neu" style="width:${neuW.toFixed(2)}%"></div>` : ""}
            ${mixW > 0 ? `<div class="vseg-mix" style="width:${mixW.toFixed(2)}%"></div>` : ""}
            ${negW > 0 ? `<div class="vseg-neg" style="width:${negW.toFixed(2)}%"></div>` : ""}
          </div>
        </div>
      `;
    })
    .join("");
}

function renderChannelMixBars(channels, sharedEnforced) {
  const box = document.getElementById("channel-mix-bars");
  if (!box) return;
  if (!channels.length) {
    box.innerHTML = '<div class="empty-state">Chưa có dữ liệu kênh tiếp nhận.</div>';
    return;
  }

  const visibleCounts = channels
    .filter((c) => c.count !== null && !(sharedEnforced && c.suppressed))
    .map((c) => c.count || 0);
  const maxCount = Math.max(1, ...visibleCounts);

  box.innerHTML = channels
    .map((c) => {
      const locked = c.count === null || (sharedEnforced && c.suppressed);
      if (locked) {
        const reason = c.suppression_reason || "below_k5";
        return `
          <div class="vbar-row">
            <div class="vbar-head">
              <span class="mono">${escapeHtml(c.channel)}</span>
              <span class="mono vbar-locked-label">LOCKED SEC 04 (${escapeHtml(reason)})</span>
            </div>
            <div class="vbar-track vbar-track-locked"></div>
          </div>
        `;
      }
      const w = ((c.count || 0) / maxCount) * 100;
      return `
        <div class="vbar-row">
          <div class="vbar-head">
            <span class="mono">${escapeHtml(c.channel)}</span>
            <span class="mono">${c.count} (${c.share_pct ?? 0}%)</span>
          </div>
          <div class="vbar-track">
            <div class="vseg-acc" style="width:${w.toFixed(2)}%"></div>
          </div>
        </div>
      `;
    })
    .join("");
}

function renderNpsBreakdownBars(breakdown, totalValid) {
  const box = document.getElementById("nps-breakdown-bars");
  if (!box) return;
  if (!totalValid) {
    box.innerHTML = '<div class="empty-state">Chưa có bản ghi khảo sát nào có điểm rating 0–10 hợp lệ (ANL 07).</div>';
    return;
  }
  const p = breakdown.promoters || 0;
  const n = breakdown.passives || 0;
  const d = breakdown.detractors || 0;
  const rows = [
    { label: "Promoters (9-10)", count: p, cls: "vseg-pos" },
    { label: "Passives (7-8)", count: n, cls: "vseg-mix" },
    { label: "Detractors (0-6)", count: d, cls: "vseg-neg" },
  ];
  box.innerHTML = rows
    .map((r) => {
      const pct = ((r.count / totalValid) * 100).toFixed(1);
      return `
        <div class="vbar-row">
          <div class="vbar-head">
            <span>${r.label}</span>
            <span class="mono">${r.count} (${pct}%)</span>
          </div>
          <div class="vbar-track">
            <div class="${r.cls}" style="width:${pct}%"></div>
          </div>
        </div>
      `;
    })
    .join("");
}

function renderTrends(trends) {
  const noteEl = document.getElementById("trend-meta-note");
  const box = document.getElementById("trend-chart-box");
  if (!box) return;
  const series = (trends && trends.series) || [];
  if (noteEl && trends) {
    noteEl.textContent = `Loại trừ ngày không rõ: ${trends.unknown_date_excluded || 0} | Series break: ${trends.has_series_break ? "CÓ (không so sánh thẳng tỷ lệ)" : "KHÔNG"}`;
  }
  if (!series.length) {
    box.innerHTML = '<div class="empty-state">Chưa có chuỗi thời gian theo tháng hợp lệ.</div>';
    return;
  }
  const maxItems = Math.max(1, ...series.map((s) => (s.items === null ? 0 : s.items)));
  box.innerHTML = series
    .map((s) => {
      const hidden = s.items === null;
      const pctWidth = hidden ? 0 : Math.round((s.items / maxItems) * 100);
      const deltaBadge = s.series_break
        ? `<span class="badge badge-quarantine">SERIES BREAK (${escapeHtml((s.series_break_reasons || []).join(", "))})</span>`
        : s.delta_pct !== null && s.delta_pct !== undefined
          ? `<span class="badge">${s.delta_pct >= 0 ? "+" : ""}${s.delta_pct}% vs kỳ trước</span>`
          : '<span class="badge">Kỳ gốc / Ẩn</span>';
      return `
        <div class="item-card" style="margin-bottom:8px; padding:10px;">
          <div class="item-meta">
            <strong class="mono">${escapeHtml(s.period)}</strong>
            <span>Items: ${hidden ? "[SUPPRESSED]" : s.items} | Cases: ${hidden ? "[SUPPRESSED]" : s.cases}</span>
            ${deltaBadge}
          </div>
          <div class="theme-bar-bg"><div class="theme-bar-fill" style="width:${pctWidth}%"></div></div>
          <div class="subtitle" style="font-size:11px; margin-top:4px;">
            Kênh: ${escapeHtml((s.channels || []).join(", "))} | Schema: ${escapeHtml((s.schemas || []).join(", "))}
          </div>
        </div>
      `;
    })
    .join("");
}

function renderGroups(groupData, canManage) {
  const box = document.getElementById("groups-container");
  if (!box) return;
  const suggestions = (groupData && groupData.suggestions) || [];
  const groups = (groupData && groupData.groups) || [];
  let html = "";

  if (suggestions.length) {
    html += `<div class="subtitle" style="margin-bottom:6px;"><strong>Gợi ý gom nhóm (${suggestions.length}):</strong></div>`;
    html += suggestions
      .map(
        (s, idx) => `
        <div class="item-card" style="margin-bottom:8px; padding:10px;">
          <div class="item-meta">
            <strong>${escapeHtml(s.suggested_type)}</strong>
            <span class="mono">${escapeHtml(s.member_record_ids.join(", "))}</span>
          </div>
          <div class="subtitle" style="font-size:11px; margin-bottom:6px;">${escapeHtml(s.reason)}</div>
          <button class="btn btn-ok btn-sm" data-approve-sug="${idx}" ${canManage ? "" : "disabled"}>Xác nhận gom nhóm</button>
        </div>
      `
      )
      .join("");
  }

  if (groups.length) {
    html += `<div class="subtitle" style="margin:8px 0 6px;"><strong>Nhóm đã duyệt / lịch sử hoàn tác (${groups.length}):</strong></div>`;
    html += groups
      .map(
        (g) => `
        <div class="item-card" style="margin-bottom:8px; padding:10px;">
          <div class="item-meta">
            <strong class="mono">${escapeHtml(g.group_id)} (${escapeHtml(g.group_type)})</strong>
            <span class="badge ${g.status === "active" ? "badge-status-approved" : "badge-quarantine"}">${escapeHtml(g.status.toUpperCase())}</span>
          </div>
          <div class="subtitle" style="font-size:11px; margin-bottom:6px;">
            Thành viên: ${escapeHtml((g.members || []).map((m) => m.record_id || m.item_id).join(", "))} | Lý do: ${escapeHtml(g.reason)}
          </div>
          ${g.status === "active" && canManage ? `<button class="btn btn-danger btn-sm" data-reverse-gid="${escapeHtml(g.group_id)}">Hoàn tác (Reverse)</button>` : ""}
        </div>
      `
      )
      .join("");
  }

  if (!html) {
    html = '<div class="empty-state">Chưa có nhóm chuyển tiếp/lặp lại nào được phát hiện.</div>';
  }
  box.innerHTML = html;

  box.querySelectorAll("[data-approve-sug]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const sug = suggestions[Number(btn.dataset.approveSug)];
      try {
        await api("/api/groups", {
          method: "POST",
          body: JSON.stringify({
            item_ids: sug.member_item_ids,
            group_type: sug.suggested_type,
            reason: sug.reason,
          }),
        });
        showToast("Đã xác nhận gom nhóm và vô hiệu hóa báo cáo cũ nếu có (DAT 05/08).");
        await refreshMeasurement();
      } catch (err) {
        showToast(err.message, true);
      }
    });
  });

  box.querySelectorAll("[data-reverse-gid]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        await api(`/api/groups/${btn.dataset.reverseGid}/reverse`, {
          method: "POST",
          body: JSON.stringify({ reason: "Hoàn tác từ giao diện 03_MEASURE" }),
        });
        showToast(`Đã hoàn tác nhóm ${btn.dataset.reverseGid}.`);
        await refreshMeasurement();
      } catch (err) {
        showToast(err.message, true);
      }
    });
  });
}

document.getElementById("toggle-shared-mode").addEventListener("change", refreshMeasurement);
mountTopbar("measurement", refreshMeasurement);
refreshMeasurement();
