const ALL_THEMES = [
  "response_time",
  "quotation_clarity",
  "delivery_communication",
  "product_documentation",
  "service_coordination",
  "reported_product_concern",
];

const THEME_LABELS = {
  response_time: "Thời gian phản hồi",
  quotation_clarity: "Rõ ràng báo giá",
  delivery_communication: "Thông tin giao hàng",
  product_documentation: "Tài liệu sản phẩm",
  service_coordination: "Phối hợp dịch vụ",
  reported_product_concern: "Vấn đề sản phẩm",
};

const SENTIMENT_LABELS = {
  negative: "Tiêu cực",
  positive: "Tích cực",
  mixed: "Hỗn hợp",
  neutral: "Trung lập",
};

function getThemeLabel(key) {
  return THEME_LABELS[key] || key || "";
}

function getSentimentLabel(key) {
  return SENTIMENT_LABELS[key] || key || "";
}

function getActiveRole() {
  const saved = localStorage.getItem("voc_role");
  return ["analyst", "reviewer", "admin"].includes(saved) ? saved : "admin";
}

function setActiveRole(role) {
  localStorage.setItem("voc_role", role);
}

function escapeHtml(text) {
  return String(text || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function showToast(message, isError = false) {
  const el = document.getElementById("toast");
  if (!el) return;
  el.textContent = message;
  el.classList.toggle("error", isError);
  el.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => el.classList.add("hidden"), 4500);
}

async function api(url, options = {}) {
  const headers = {
    "Content-Type": "application/json",
    "X-Voc-Role": getActiveRole(),
    ...(options.headers || {}),
  };
  const res = await fetch(url, { ...options, headers });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(data.error || "Yêu cầu thất bại.");
  }
  return data;
}

function highlightText(text, evidence) {
  if (!text) return "(Không có nội dung văn bản)";
  if (!evidence || evidence.length === 0) return escapeHtml(text);

  const sorted = [...evidence].sort((a, b) => {
    if (a.start !== b.start) return a.start - b.start;
    if (a.type === "priority" && b.type !== "priority") return -1;
    if (b.type === "priority" && a.type !== "priority") return 1;
    return b.end - a.end;
  });

  const merged = [];
  let cursor = 0;
  for (const span of sorted) {
    if (span.start < cursor || span.end <= span.start) continue;
    merged.push(span);
    cursor = span.end;
  }

  let html = "";
  let pos = 0;
  for (const span of merged) {
    html += escapeHtml(text.slice(pos, span.start));
    const cls = span.type === "priority" ? "hl-priority" : "hl-theme";
    html += `<mark class="${cls}" title="${escapeHtml(span.label)}">${escapeHtml(text.slice(span.start, span.end))}</mark>`;
    pos = span.end;
  }
  html += escapeHtml(text.slice(pos));
  return html;
}

function debounce(fn, waitMs = 250) {
  let timer = null;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), waitMs);
  };
}

function mountTopbar(activeKey, onRoleChange) {
  const navItems = [
    { key: "intake", href: "/employee", label: "01_INTAKE" },
    { key: "classification", href: "/employee/classification", label: "02_CLASSIFY" },
    { key: "measurement", href: "/employee/measurement", label: "03_MEASURE" },
    { key: "reports", href: "/employee/reports", label: "04_REPORTS" },
    { key: "review", href: "/employee/review", label: "05_REVIEW" },
    { key: "lexicon", href: "/employee/lexicon", label: "06_LEXICON" },
    { key: "compliance", href: "/employee/compliance", label: "07_RFP_MAP" },
    { key: "customer", href: "/customer", label: "CUSTOMER_PORTAL", extra: "nav-sim" },
  ];

  const header = document.getElementById("app-topbar");
  if (!header) return;

  const linksHtml = navItems
    .map((n) => {
      const cls = [
        "nav-link",
        n.key === activeKey ? "active" : "",
        n.extra || "",
      ].filter(Boolean).join(" ");
      return `<a class="${cls}" href="${n.href}">${n.label}</a>`;
    })
    .join("");

  header.innerHTML = `
    <a class="brand brand-link" href="/">
      <div class="brand-title">VOC_ENGINE // EMPLOYEE</div>
      <div class="brand-sub">DETERMINISTIC + GROUNDED + SEC_01/SEC_04</div>
    </a>
    <nav class="nav-links">${linksHtml}</nav>
    <div class="role-box">
      <span>ROLE:</span>
      <select id="global-role-select" class="role-select">
        <option value="analyst">analyst (no restricted)</option>
        <option value="reviewer">reviewer (full + approve)</option>
        <option value="admin">admin (full + reset)</option>
      </select>
    </div>
  `;

  const sel = document.getElementById("global-role-select");
  sel.value = getActiveRole();
  sel.addEventListener("change", () => {
    setActiveRole(sel.value);
    showToast(`Đã chuyển vai trò server-side sang: ${sel.value}`);
    if (typeof onRoleChange === "function") {
      onRoleChange(sel.value);
    }
  });
}

function mountCustomerTopbar() {
  const header = document.getElementById("app-topbar");
  if (!header) return;

  header.innerHTML = `
    <div class="brand">
      <div class="brand-title">SONGNHAT VIETNAM // CUSTOMER CARE</div>
      <div class="brand-sub">CỔNG TIẾP NHẬN Ý KIẾN &amp; HỖ TRỢ KHÁCH HÀNG</div>
    </div>
    <div class="customer-topbar-badge">KÊNH TIẾP NHẬN CHÍNH THỨC</div>
  `;
}

function renderSec04Grid(containerId, disclosure) {
  const el = document.getElementById(containerId);
  if (!el || !disclosure) return;

  const c1Pass = disclosure.overall_threshold_met;
  const c2Applied = disclosure.complementary_suppression_applied;
  const c3Safe = disclosure.ranking_safe;
  const c4Safe = disclosure.period_differencing_safe;
  const c5Allowed = disclosure.quote_preview_allowed;

  el.innerHTML = `
    <div class="sec04-card ${c1Pass ? "sec-pass" : "sec-block"}">
      <span class="sec04-code">SEC_04.1 // K-ANONYMITY</span>
      <span class="sec04-title">Ngưỡng >= ${disclosure.min_customers_k} khách</span>
      <span class="sec04-detail">Hiện có ${disclosure.overall_known_customers} khách định danh (${c1Pass ? "ĐẠT" : "CHẶN CHIA SẺ"})</span>
    </div>
    <div class="sec04-card ${c2Applied ? "sec-block" : "sec-pass"}">
      <span class="sec04-code">SEC_04.2 // COMPLEMENTARY</span>
      <span class="sec04-title">Ẩn ô bù trừ</span>
      <span class="sec04-detail">${c2Applied ? "Đang ẩn thêm ô nhỏ kế tiếp để chống trừ tổng" : "Không có ô lẻ đơn độc"}</span>
    </div>
    <div class="sec04-card ${c3Safe ? "sec-pass" : "sec-block"}">
      <span class="sec04-code">SEC_04.3 // RANKING_GUARD</span>
      <span class="sec04-title">Chặn xếp hạng & diễn giải</span>
      <span class="sec04-detail">${disclosure.suppressed_segments.length} phân khúc bị ẩn khỏi xếp hạng</span>
    </div>
    <div class="sec04-card ${c4Safe ? "sec-pass" : "sec-block"}">
      <span class="sec04-code">SEC_04.4 // PERIOD_DIFF</span>
      <span class="sec04-title">Chống suy luận chênh kỳ</span>
      <span class="sec04-detail">${c4Safe ? "So sánh đa kỳ an toàn" : "Chưa đủ >= 5 khách cho mỗi kỳ/chênh lệch"}</span>
    </div>
    <div class="sec04-card ${c5Allowed ? "sec-pass" : "sec-alert"}">
      <span class="sec04-code">SEC_04.5 // QUOTE_ACCESS</span>
      <span class="sec04-title">Quyền xem trích dẫn gốc</span>
      <span class="sec04-detail">${c5Allowed ? "Được phép xem trích dẫn (Reviewer/Admin)" : "Đã ẩn trích dẫn trong báo cáo chia sẻ"}</span>
    </div>
  `;
}
