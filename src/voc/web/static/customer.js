const customerState = {
  schema: "service_case_feedback",
  rating: "",
};

const PRESETS = {
  safety: {
    schema: "service_case_feedback",
    customer_key: "C201",
    case_key: "CASE-SAFE-01",
    rating: "",
    text: "Motor MTR-100 bị nóng bất thường, có mùi khét khi chạy. Đề nghị kỹ thuật kiểm tra gấp trước khi phải dừng sản xuất.",
  },
  delivery: {
    schema: "service_case_feedback",
    customer_key: "C202",
    case_key: "CASE-DEL-09",
    rating: "",
    text: "Báo giá rõ ràng nhưng giao hàng trễ, không ai báo trước và gửi yêu cầu 3 ngày rồi chưa ai trả lời.",
  },
  survey: {
    schema: "survey_response",
    customer_key: "C203",
    case_key: "",
    rating: "9",
    text: "Kỹ thuật viên hẹn lịch đúng giờ, tài liệu hướng dẫn đầy đủ và dễ hiểu.",
  },
  quarantine: {
    schema: "service_case_feedback",
    customer_key: "C204",
    case_key: "CASE-EMPTY-01",
    rating: "",
    text: "",
  },
};

function setMode(schema) {
  customerState.schema = schema;
  document.querySelectorAll("[data-mode]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.mode === schema);
  });
  const ratingGroup = document.getElementById("survey-rating-group");
  ratingGroup.classList.toggle("hidden", schema !== "survey_response");
  if (schema !== "survey_response") {
    setRating("");
  }
}

function setRating(val) {
  customerState.rating = String(val);
  document.querySelectorAll(".rating-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.rating === customerState.rating);
  });
}

function initRatingPicker() {
  const picker = document.getElementById("rating-picker");
  const buttons = [];
  for (let i = 0; i <= 10; i++) {
    buttons.push(`<button type="button" class="rating-btn" data-rating="${i}">${i}</button>`);
  }
  picker.innerHTML = buttons.join("");
  picker.querySelectorAll(".rating-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const next = customerState.rating === btn.dataset.rating ? "" : btn.dataset.rating;
      setRating(next);
    });
  });
}

function renderFlowTrace(intakeRes, summary) {
  const item = (intakeRes.created_items && intakeRes.created_items[0]) || null;
  if (!item) return;

  const isQ = item.status === "quarantined";
  const hasPriority = item.priority_flags && item.priority_flags.length > 0;

  const step1 = `
    <div class="flow-step step-ok">
      <div class="flow-step-header">
        <span class="flow-step-title">Bước 1: Tiếp nhận từ Cổng khách hàng (Intake API)</span>
        <span class="badge badge-status-approved">Đã nhận</span>
      </div>
      <div class="flow-step-body">
        Batch: <strong>${escapeHtml(intakeRes.batch_id)}</strong> |
        Record: <strong>${escapeHtml(item.record_id)}</strong> |
        Schema: <strong>${escapeHtml(item.schema_name)}</strong> |
        Customer: <strong>${escapeHtml(item.customer_key || "unknown")}</strong> |
        Case: <strong>${escapeHtml(item.case_key || "unknown")}</strong>
      </div>
    </div>
  `;

  const step2 = isQ
    ? `
      <div class="flow-step step-quarantine">
        <div class="flow-step-header">
          <span class="flow-step-title">Bước 2: Kiểm soát chất lượng & Cách ly (validator.py)</span>
          <span class="badge badge-quarantine">Cách ly (Quarantined)</span>
        </div>
        <div class="flow-step-body">
          Bản ghi bị chặn lại vì lý do: <strong>${escapeHtml(item.quarantine_reason)}</strong>.
          Đối soát manifest: nhận ${intakeRes.manifest.received} = hợp lệ ${intakeRes.manifest.accepted} + cách ly ${intakeRes.manifest.quarantined} + trùng ${intakeRes.manifest.duplicate_retries}.
        </div>
      </div>
    `
    : `
      <div class="flow-step step-ok">
        <div class="flow-step-header">
          <span class="flow-step-title">Bước 2: Kiểm soát chất lượng & Cách ly (validator.py)</span>
          <span class="badge badge-status-approved">Hợp lệ (Accepted)</span>
        </div>
        <div class="flow-step-body">
          Đạt đầy đủ kiểm tra schema, độ dài văn bản và vai trò tác giả. Đối soát manifest: <strong>${intakeRes.reconciled ? "Khớp 100%" : "Lỗi"}</strong>.
        </div>
      </div>
    `;

  let step3Body = "";
  let step3Cls = "step-ok";
  let step3Badge = '<span class="badge badge-status-approved">Đã trích dẫn</span>';
  if (isQ) {
    step3Cls = "step-quarantine";
    step3Badge = '<span class="badge badge-quarantine">Bỏ qua phân tích</span>';
    step3Body = "Bản ghi đang ở hàng cách ly nên không đưa vào phân loại hay thống kê.";
  } else {
    if (hasPriority) {
      step3Cls = "step-warn";
      step3Badge = `<span class="badge badge-priority">Cảnh báo ưu tiên (${item.priority_flags.length} luật)</span>`;
    }
    const flagsHtml = item.priority_flags
      .map((f) => `<span class="badge badge-priority">${escapeHtml(f.rule_id)} ${escapeHtml(f.group)}: ${escapeHtml(f.keyword)}</span>`)
      .join(" ");
    const themesHtml = item.themes.length
      ? item.themes.map((t) => `<span class="badge badge-theme">${escapeHtml(t)}</span>`).join(" ")
      : '<span class="badge badge-status-pending">Chưa khớp chủ đề nào</span>';

    step3Body = `
      <div class="item-text" style="margin-top: 6px;">${highlightText(item.text, item.evidence)}</div>
      <div class="badge-row">${flagsHtml} ${themesHtml} <span class="badge badge-status-pending">Gợi ý cảm xúc: ${escapeHtml(item.sentiment_hint)}</span></div>
    `;
  }

  const step3 = `
    <div class="flow-step ${step3Cls}">
      <div class="flow-step-header">
        <span class="flow-step-title">Bước 3: Cờ ưu tiên & Trích dẫn bằng chứng (rules.py)</span>
        ${step3Badge}
      </div>
      <div class="flow-step-body">${step3Body}</div>
    </div>
  `;

  const step4 = `
    <div class="flow-step step-ok">
      <div class="flow-step-header">
        <span class="flow-step-title">Bước 4: Đếm xác định toàn hệ thống (counting.py)</span>
        <span class="badge badge-status-approved">Đã cập nhật</span>
      </div>
      <div class="flow-step-body">
        Items hợp lệ: <strong>${summary.units.items}</strong> |
        Cases: <strong>${summary.units.cases}</strong> |
        Customers định danh: <strong>${summary.units.known_customers}</strong> |
        Cờ ưu tiên: <strong>${summary.priority_count}</strong> |
        NPS (chỉ từ rating thật): <strong>${summary.nps === null ? "N/A" : summary.nps}</strong>
      </div>
    </div>
  `;

  const step5 = `
    <div class="flow-step ${isQ ? "step-quarantine" : "step-ok"}">
      <div class="flow-step-header">
        <span class="flow-step-title">Bước 5: Hàng đợi nhân viên duyệt (Human-in-the-loop)</span>
        <span class="badge badge-status-pending">${isQ ? "Nằm ở tab Cách ly" : "Trạng thái: pending"}</span>
      </div>
      <div class="flow-step-body">
        ${isQ
          ? "Nhân viên cần mở tab Cách ly (Quarantine) trong Không gian nhân viên để kiểm tra dữ liệu lỗi."
          : `Bản ghi <strong>${escapeHtml(item.record_id)}</strong> đang chờ nhân viên SongNhat xem bằng chứng trích dẫn và bấm <strong>Duyệt / Từ chối</strong>. Hệ thống không tự gửi phản hồi lại cho khách hàng.`}
      </div>
    </div>
  `;

  document.getElementById("flow-steps").innerHTML = step1 + step2 + step3 + step4 + step5;
}

document.querySelectorAll("[data-mode]").forEach((btn) => {
  btn.addEventListener("click", () => setMode(btn.dataset.mode));
});

document.querySelectorAll("[data-preset]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const p = PRESETS[btn.dataset.preset];
    if (!p) return;
    setMode(p.schema);
    document.getElementById("c-customer").value = p.customer_key;
    document.getElementById("c-case").value = p.case_key;
    document.getElementById("c-text").value = p.text;
    setRating(p.rating);
  });
});

document.getElementById("customer-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    schema: customerState.schema,
    customer_key: document.getElementById("c-customer").value,
    case_key: document.getElementById("c-case").value,
    author_role: "customer",
    channel: "customer_portal",
    rating: customerState.schema === "survey_response" ? customerState.rating : "",
    text: document.getElementById("c-text").value,
  };

  try {
    const res = await fetch("/api/intake/single", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const intakeData = await res.json();
    if (!res.ok) throw new Error(intakeData.error || "Gửi phản hồi thất bại.");

    const sumRes = await fetch("/api/summary");
    const summaryData = await sumRes.json();

    const item = intakeData.created_items && intakeData.created_items[0];
    const receipt = document.getElementById("customer-receipt");
    receipt.innerHTML = `<strong>Phía khách hàng nhận được:</strong> Cảm ơn quý khách đã gửi phản hồi. Mã tiếp nhận của quý khách là <strong>${escapeHtml(item ? item.record_id : intakeData.batch_id)}</strong>.`;
    receipt.classList.remove("hidden");

    renderFlowTrace(intakeData, summaryData);
    showToast("Đã gửi phản hồi từ Cổng khách hàng và cập nhật luồng xử lý VoC.");
  } catch (err) {
    showToast(err.message, true);
  }
});

mountCustomerTopbar();
initRatingPicker();
