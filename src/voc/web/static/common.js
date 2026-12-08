let ALL_THEMES = [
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

window.__vocUser = null;
window.__vocOnAuthChange = null;

function getThemeLabel(key) {
  return THEME_LABELS[key] || key || "";
}

function getSentimentLabel(key) {
  return SENTIMENT_LABELS[key] || key || "";
}

function getActiveRole() {
  return (window.__vocUser && window.__vocUser.role) || "analyst";
}

function getActiveUser() {
  return window.__vocUser;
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
    ...(options.headers || {}),
  };
  const res = await fetch(url, {
    credentials: "same-origin",
    ...options,
    headers,
  });
  let data = {};
  try {
    data = await res.json();
  } catch {
    data = {};
  }
  if (res.status === 401) {
    window.__vocUser = null;
    updateAuthBadge();
    if (!options.suppressAuthModal) {
      openLoginModal(data.error || "Yêu cầu đăng nhập hợp lệ (SEC 01/02).");
    }
    throw new Error(data.error || "Yêu cầu đăng nhập hợp lệ hoặc phiên đã bị thu hồi.");
  }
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

function ensureLoginModal() {
  if (document.getElementById("voc-auth-modal")) return;
  const wrap = document.createElement("div");
  wrap.id = "voc-auth-modal";
  wrap.className = "auth-modal-backdrop hidden";
  wrap.innerHTML = `
    <div class="auth-modal-card">
      <div class="auth-modal-head">
        <strong>ĐĂNG NHẬP HỆ THỐNG (SEC 01 / SEC 02)</strong>
        <button type="button" id="auth-modal-close" class="btn btn-secondary btn-sm">Đóng</button>
      </div>
      <p id="auth-modal-msg" class="subtitle" style="margin-bottom:10px;">
        Mọi API nội bộ yêu cầu phiên đăng nhập hợp lệ được xác thực phía server.
      </p>
      <form id="voc-login-form" class="auth-form">
        <label>Tên đăng nhập</label>
        <input id="auth-username" type="text" placeholder="admin / reviewer / analyst" required />
        <label>Mật khẩu</label>
        <input id="auth-password" type="password" placeholder="Nhập mật khẩu..." required />
        <button type="submit" class="btn btn-ok" style="margin-top:8px;">Đăng nhập</button>
      </form>
      <div id="auth-demo-box" class="auth-demo-box hidden">
        <div class="subtitle" style="font-size:11px; margin-bottom:6px;">
          Đăng nhập nhanh tài khoản Demo (tắt được bằng biến môi trường <code>VOC_DEMO_ACCOUNTS_ENABLED=false</code>):
        </div>
        <div id="auth-demo-buttons" class="auth-demo-buttons"></div>
      </div>
    </div>
  `;
  document.body.appendChild(wrap);

  document.getElementById("auth-modal-close").addEventListener("click", () => {
    wrap.classList.add("hidden");
  });

  document.getElementById("voc-login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const username = document.getElementById("auth-username").value.trim();
    const password = document.getElementById("auth-password").value;
    await performLogin(username, password);
  });
}

async function performLogin(username, password) {
  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const data = await res.json();
    if (!res.ok) {
      throw new Error(data.error || "Đăng nhập thất bại.");
    }
    window.__vocUser = data;
    updateAuthBadge();
    closeLoginModal();
    await syncTaxonomyThemes();
    showToast(`Đăng nhập thành công: ${data.username} (${data.role})`);
    if (typeof window.__vocOnAuthChange === "function") {
      window.__vocOnAuthChange(data.role);
    }
  } catch (err) {
    const msg = document.getElementById("auth-modal-msg");
    if (msg) msg.textContent = err.message;
    showToast(err.message, true);
  }
}

async function openLoginModal(message = "") {
  ensureLoginModal();
  const modal = document.getElementById("voc-auth-modal");
  const msg = document.getElementById("auth-modal-msg");
  if (msg && message) msg.textContent = message;
  modal.classList.remove("hidden");

  try {
    const res = await fetch("/api/auth/demo-accounts", { credentials: "same-origin" });
    const data = await res.json();
    const box = document.getElementById("auth-demo-box");
    const btnWrap = document.getElementById("auth-demo-buttons");
    if (data.enabled && Array.isArray(data.accounts) && data.accounts.length) {
      box.classList.remove("hidden");
      btnWrap.innerHTML = data.accounts
        .map(
          (a) =>
            `<button type="button" class="btn btn-secondary btn-sm" data-demo-user="${escapeHtml(a.username)}" data-demo-pass="${escapeHtml(a.demo_password || "")}">${escapeHtml(a.username)} (${escapeHtml(a.role)})</button>`
        )
        .join("");
      btnWrap.querySelectorAll("button").forEach((btn) => {
        btn.addEventListener("click", async () => {
          document.getElementById("auth-username").value = btn.dataset.demoUser;
          document.getElementById("auth-password").value = btn.dataset.demoPass;
          await performLogin(btn.dataset.demoUser, btn.dataset.demoPass);
        });
      });
    } else {
      box.classList.add("hidden");
    }
  } catch {
    // ignore demo metadata fetch failure
  }
}

function closeLoginModal() {
  const modal = document.getElementById("voc-auth-modal");
  if (modal) modal.classList.add("hidden");
}

function updateAuthBadge() {
  const box = document.getElementById("auth-status-box");
  if (!box) return;
  const user = window.__vocUser;
  if (user) {
    box.innerHTML = `
      <span class="mono" style="font-size:11px;">${escapeHtml(user.username)} [${escapeHtml(user.role)}]</span>
      <button type="button" id="btn-switch-account" class="btn btn-secondary btn-sm">Đổi TK</button>
      <button type="button" id="btn-logout" class="btn btn-danger btn-sm">Thoát</button>
    `;
    document.getElementById("btn-switch-account").addEventListener("click", () => {
      openLoginModal("Đăng nhập bằng tài khoản khác để kiểm thử phân quyền SEC 01.");
    });
    document.getElementById("btn-logout").addEventListener("click", async () => {
      await fetch("/api/auth/logout", { method: "POST", credentials: "same-origin" });
      window.__vocUser = null;
      updateAuthBadge();
      showToast("Đã đăng xuất và thu hồi phiên hiện tại (SEC 02).");
      openLoginModal("Phiên đã được thu hồi. Vui lòng đăng nhập lại.");
    });
  } else {
    box.innerHTML = `
      <span class="mono" style="font-size:11px; color:var(--yellow);">CHƯA ĐĂNG NHẬP</span>
      <button type="button" id="btn-open-login" class="btn btn-ok btn-sm">Đăng nhập</button>
    `;
    document.getElementById("btn-open-login").addEventListener("click", () => openLoginModal());
  }
}

async function syncTaxonomyThemes() {
  try {
    const lex = await api("/api/lexicon", { suppressAuthModal: true });
    if (Array.isArray(lex.taxonomy) && lex.taxonomy.length) {
      ALL_THEMES = lex.taxonomy.map((t) => t.theme_name);
    }
  } catch {
    // keep default 6 themes
  }
}

async function initAuthSession() {
  try {
    const me = await api("/api/auth/me", { suppressAuthModal: true });
    window.__vocUser = me;
    updateAuthBadge();
    await syncTaxonomyThemes();
    return me;
  } catch {
    window.__vocUser = null;
    updateAuthBadge();
    openLoginModal("Vui lòng đăng nhập (hoặc chọn 1 trong 3 tài khoản Demo bên dưới).");
    return null;
  }
}

function mountTopbar(activeKey, onRoleChange) {
  window.__vocOnAuthChange = onRoleChange;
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
    <a class="brand brand-link brand-with-logo" href="/">
      <img src="/static/songnhat-logo.png" alt="Song Nhật Logo" class="brand-logo" />
      <div class="brand-text">
        <div class="brand-title">SONG NHẬT // VOC ENGINE</div>
        <div class="brand-sub">DETERMINISTIC + GROUNDED + SEC 01/04</div>
      </div>
    </a>
    <nav class="nav-links">${linksHtml}</nav>
    <div id="auth-status-box" class="role-box"></div>
  `;

  ensureLoginModal();
  initAuthSession();
  mountSiteFooter("employee");
}

function mountCustomerTopbar() {
  const header = document.getElementById("app-topbar");
  if (!header) return;

  header.innerHTML = `
    <a class="brand brand-link brand-with-logo" href="/">
      <img src="/static/songnhat-logo.png" alt="Song Nhật Logo" class="brand-logo" />
      <div class="brand-text">
        <div class="brand-title">SONG NHẬT VIỆT NAM // CHĂM SÓC KHÁCH HÀNG</div>
        <div class="brand-sub">CỔNG TIẾP NHẬN Ý KIẾN &amp; HỖ TRỢ KỸ THUẬT</div>
      </div>
    </a>
    <div class="customer-topbar-badge">KÊNH TIẾP NHẬN CHÍNH THỨC</div>
  `;
  mountSiteFooter("customer");
}

function mountSiteFooter(mode = "employee") {
  if (document.querySelector("footer.site-footer")) return;
  const isCustomer = mode === "customer";
  const footer = document.createElement("footer");
  footer.className = "site-footer";
  footer.innerHTML = `
    <div class="footer-inner">
      <div class="footer-grid">
        <div class="footer-col">
          <div class="footer-brand-row">
            <span class="footer-logo-wrap">
              <img src="/static/songnhat-logo.png" alt="Song Nhật" class="footer-logo" />
            </span>
            <div>
              <div class="footer-brand-name">SONG NHẬT VIỆT NAM</div>
              <div class="footer-brand-sub">Voice of Customer Insight Engine</div>
            </div>
          </div>
          <p class="footer-desc">
            ${
              isCustomer
                ? "Kênh tiếp nhận chính thức ý kiến khách hàng doanh nghiệp, phản ánh kỹ thuật thiết bị và khảo sát hài lòng dịch vụ của Công ty TNHH TM DV Song Nhật."
                : "Không gian vận hành nội bộ VoC: nạp dữ liệu có đối soát, phân loại tiếng Việt tích hợp Gemini 3.5 Flash Lite, đo lường SEC 04 và báo cáo 3 khối trích dẫn nguồn."
            }
          </p>
          <span class="footer-status-pill">
            <span class="live-dot"></span>
            ${isCustomer ? "Kênh tiếp nhận trực tuyến 24/7" : "SEC 01/04 Active · Gemini 3.5 Flash Lite"}
          </span>
        </div>

        <div class="footer-col">
          <h4>Truy cập nhanh</h4>
          <ul class="footer-links">
            <li><a href="/">Cổng chính hệ thống</a></li>
            <li><a href="/customer">Cổng Phản Hồi Khách Hàng</a></li>
            ${
              isCustomer
                ? ""
                : '<li><a href="/employee">Không gian Nhân viên</a></li><li><a href="/employee/compliance">Bảng Đối Chiếu RFP (07)</a></li>'
            }
          </ul>
        </div>

        <div class="footer-col">
          <h4>${isCustomer ? "Cam kết dịch vụ" : "Phân hệ nội bộ"}</h4>
          <ul class="footer-links">
            ${
              isCustomer
                ? `
                  <li>Cấp mã theo dõi bản ghi tự động</li>
                  <li>Chuyển ưu tiên sự cố an toàn thiết bị</li>
                  <li>Bảo mật thông tin định danh khách hàng</li>
                  <li>Tách biệt hoàn toàn dữ liệu nội bộ</li>
                `
                : `
                  <li><a href="/employee">01_INTAKE · Nạp &amp; Hàng cách ly</a></li>
                  <li><a href="/employee/classification">02_CLASSIFY · Phân loại &amp; Sửa nhãn</a></li>
                  <li><a href="/employee/measurement">03_MEASURE · Biểu đồ &amp; SEC 04</a></li>
                  <li><a href="/employee/reports">04_REPORTS · Báo cáo 3 khối</a></li>
                  <li><a href="/employee/review">05_REVIEW · Duyệt hành động</a></li>
                  <li><a href="/employee/lexicon">06_LEXICON · Từ điển &amp; AI</a></li>
                `
            }
          </ul>
        </div>

        <div class="footer-col">
          <h4>Tiêu chuẩn &amp; Kiến trúc</h4>
          <ul class="footer-links">
            <li>Công ty TNHH TM DV Song Nhật</li>
            <li>Kỹ thuật Cơ điện &amp; Dịch vụ Công nghiệp</li>
            <li>Chuẩn bảo mật SEC 01–07 &amp; AT 01–05</li>
            <li>Python Stdlib + SQLite Zero-Dependency</li>
          </ul>
        </div>
      </div>

      <div class="footer-bottom">
        <span>&copy; 2026 Song Nhật Việt Nam (songnhat.com.vn) — Voice of Customer Insight Engine.</span>
        <div class="footer-bottom-badges">
          <span class="footer-mini-badge">Be Vietnam Pro</span>
          <span class="footer-mini-badge">60fps UI</span>
          <span class="footer-mini-badge">SEC 04 Verified</span>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(footer);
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
      <span class="sec04-detail">${c2Applied ? "Đang ẩn thêm ô nhỏ kế tiếp (server-side)" : "Không có ô lẻ đơn độc"}</span>
    </div>
    <div class="sec04-card ${c3Safe ? "sec-pass" : "sec-block"}">
      <span class="sec04-code">SEC_04.3 // RANKING_GUARD</span>
      <span class="sec04-title">Chặn xếp hạng & diễn giải</span>
      <span class="sec04-detail">${disclosure.suppressed_segments.length} phân khúc bị ẩn phía server</span>
    </div>
    <div class="sec04-card ${c4Safe ? "sec-pass" : "sec-block"}">
      <span class="sec04-code">SEC_04.4 // PERIOD_DIFF</span>
      <span class="sec04-title">Chống suy luận chênh kỳ</span>
      <span class="sec04-detail">${c4Safe ? "So sánh đa kỳ an toàn" : "Chưa đủ >= 5 khách cho mỗi kỳ/chênh lệch"}</span>
    </div>
    <div class="sec04-card ${c5Allowed ? "sec-pass" : "sec-alert"}">
      <span class="sec04-code">SEC_04.5 // QUOTE_ACCESS</span>
      <span class="sec04-title">Quyền xem trích dẫn gốc</span>
      <span class="sec04-detail">${c5Allowed ? "Được phép xem trích dẫn (Reviewer/Admin)" : "Đã ẩn trích dẫn & mã khách phía server"}</span>
    </div>
  `;
}
