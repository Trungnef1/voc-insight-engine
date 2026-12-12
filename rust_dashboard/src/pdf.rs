//! Minimal standards-compliant PDF 1.4 generator for internal VoC reports (DEL 03).
//! Uses built-in Helvetica font with ASCII-safe Vietnamese transliteration so every
//! PDF reader renders cleanly with zero external binary dependencies.

use serde_json::Value;

fn to_pdf_ascii(input: &str) -> String {
    let mut out = String::with_capacity(input.len());
    for ch in input.chars() {
        let mapped = match ch {
            'à' | 'á' | 'ả' | 'ã' | 'ạ' | 'ă' | 'ằ' | 'ắ' | 'ẳ' | 'ẵ' | 'ặ' | 'â' | 'ầ'
            | 'ấ' | 'ẩ' | 'ẫ' | 'ậ' => 'a',
            'À' | 'Á' | 'Ả' | 'Ã' | 'Ạ' | 'Ă' | 'Ằ' | 'Ắ' | 'Ẳ' | 'Ẵ' | 'Ặ' | 'Â' | 'Ầ'
            | 'Ấ' | 'Ẩ' | 'Ẫ' | 'Ậ' => 'A',
            'è' | 'é' | 'ẻ' | 'ẽ' | 'ẹ' | 'ê' | 'ề' | 'ế' | 'ể' | 'ễ' | 'ệ' => 'e',
            'È' | 'É' | 'Ẻ' | 'Ẽ' | 'Ẹ' | 'Ê' | 'Ề' | 'Ế' | 'Ể' | 'Ễ' | 'Ệ' => 'E',
            'ì' | 'í' | 'ỉ' | 'ĩ' | 'ị' => 'i',
            'Ì' | 'Í' | 'Ỉ' | 'Ĩ' | 'Ị' => 'I',
            'ò' | 'ó' | 'ỏ' | 'õ' | 'ọ' | 'ô' | 'ồ' | 'ố' | 'ổ' | 'ỗ' | 'ộ' | 'ơ' | 'ờ'
            | 'ớ' | 'ở' | 'ỡ' | 'ợ' => 'o',
            'Ò' | 'Ó' | 'Ỏ' | 'Õ' | 'Ọ' | 'Ô' | 'Ồ' | 'Ố' | 'Ổ' | 'Ỗ' | 'Ộ' | 'Ơ' | 'Ờ'
            | 'Ớ' | 'Ở' | 'Ỡ' | 'Ợ' => 'O',
            'ù' | 'ú' | 'ủ' | 'ũ' | 'ụ' | 'ư' | 'ừ' | 'ứ' | 'ử' | 'ữ' | 'ự' => 'u',
            'Ù' | 'Ú' | 'Ủ' | 'Ũ' | 'Ụ' | 'Ư' | 'Ừ' | 'Ứ' | 'Ử' | 'Ữ' | 'Ự' => 'U',
            'ỳ' | 'ý' | 'ỷ' | 'ỹ' | 'ỵ' => 'y',
            'Ỳ' | 'Ý' | 'Ỷ' | 'Ỹ' | 'Ỵ' => 'Y',
            'đ' => 'd',
            'Đ' => 'D',
            '—' | '–' => '-',
            '“' | '”' => '"',
            '‘' | '’' => '\'',
            c if c.is_ascii() && !c.is_control() => c,
            _ => ' ',
        };
        match mapped {
            '(' => out.push_str("\\("),
            ')' => out.push_str("\\)"),
            '\\' => out.push_str("\\\\"),
            c => out.push(c),
        }
    }
    out
}

fn wrap_line(text: &str, max_chars: usize) -> Vec<String> {
    let mut lines = Vec::new();
    let mut current = String::new();
    for word in text.split_whitespace() {
        if current.len() + word.len() + 1 > max_chars && !current.is_empty() {
            lines.push(current);
            current = word.to_string();
        } else {
            if !current.is_empty() {
                current.push(' ');
            }
            current.push_str(word);
        }
    }
    if !current.is_empty() {
        lines.push(current);
    }
    if lines.is_empty() {
        lines.push(String::new());
    }
    lines
}

pub fn build_report_pdf(
    report_id: &str,
    snapshot_id: &str,
    status: &str,
    named_owner: &str,
    role: &str,
    bundle: &Value,
) -> Vec<u8> {
    let mut raw_lines: Vec<String> = Vec::new();

    raw_lines.push("SONGNHAT VOICE OF CUSTOMER INSIGHT REPORT (RFP AI-12)".to_string());
    raw_lines.push("==================================================================".to_string());
    raw_lines.push(format!("Report ID    : {report_id}"));
    raw_lines.push(format!("Snapshot ID  : {snapshot_id}"));
    raw_lines.push(format!("Status       : {status}"));
    raw_lines.push(format!("Named Owner  : {named_owner}"));
    raw_lines.push(format!("Exported Role: {role}"));
    raw_lines.push("Disclosure   : Shared segments with < 5 known customers suppressed (SEC 04).".to_string());
    raw_lines.push("Governance   : Cited customer reports are signals, not root-cause determinations.".to_string());
    raw_lines.push(String::new());
    raw_lines.push("SOURCE-CITED CLAIMS & EVIDENCE APPENDIX (INS 01 / INS 02 / DEL 03)".to_string());
    raw_lines.push("------------------------------------------------------------------".to_string());

    if let Some(claims) = bundle.get("claims").and_then(|c| c.as_array()) {
        for (idx, c) in claims.iter().enumerate() {
            let cid = c.get("claim_id").and_then(|v| v.as_str()).unwrap_or("CLAIM");
            let ctype = c.get("claim_type").and_then(|v| v.as_str()).unwrap_or("observed");
            let stmt = c.get("statement").and_then(|v| v.as_str()).unwrap_or("");
            let evs = c
                .get("evidence_links")
                .and_then(|v| v.as_array())
                .map(|arr| {
                    arr.iter()
                        .filter_map(|e| e.get("record_id").and_then(|r| r.as_str()))
                        .take(5)
                        .collect::<Vec<_>>()
                        .join(", ")
                })
                .unwrap_or_else(|| "deterministic_aggregate".to_string());
            for l in wrap_line(&format!("{}. [{} | {}] {}", idx + 1, cid, ctype, stmt), 84) {
                raw_lines.push(l);
            }
            for l in wrap_line(&format!("   Evidence: {evs}"), 84) {
                raw_lines.push(l);
            }
            raw_lines.push(String::new());
        }
    } else {
        raw_lines.push("No claims recorded in this report bundle.".to_string());
    }

    // Paginate ~48 lines per A4 page
    let lines_per_page = 48;
    let pages: Vec<&[String]> = raw_lines.chunks(lines_per_page).collect();
    let page_count = pages.len().max(1);

    // PDF objects:
    // 1: Catalog
    // 2: Pages
    // 3: Font (Helvetica)
    // For each page i in 0..page_count:
    //   page obj = 4 + 2*i
    //   content obj = 5 + 2*i
    let mut objects: Vec<String> = Vec::new();
    objects.push("1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n".to_string());

    let kids: Vec<String> = (0..page_count)
        .map(|i| format!("{} 0 R", 4 + 2 * i))
        .collect();
    objects.push(format!(
        "2 0 obj\n<< /Type /Pages /Kids [{}] /Count {} >>\nendobj\n",
        kids.join(" "),
        page_count
    ));
    objects.push(
        "3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n".to_string(),
    );

    for (i, chunk) in pages.iter().enumerate() {
        let page_id = 4 + 2 * i;
        let content_id = 5 + 2 * i;

        let mut stream = String::from("BT\n/F1 10 Tf\n48 790 Td\n14 TL\n");
        for line in *chunk {
            let safe = to_pdf_ascii(line);
            stream.push_str(&format!("({safe}) Tj\nT*\n"));
        }
        stream.push_str(&format!(
            "(--- Page {} of {} ---) Tj\nET\n",
            i + 1,
            page_count
        ));

        objects.push(format!(
            "{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>\nendobj\n"
        ));
        objects.push(format!(
            "{content_id} 0 obj\n<< /Length {} >>\nstream\n{}endstream\nendobj\n",
            stream.len(),
            stream
        ));
    }

    let mut pdf = Vec::new();
    pdf.extend_from_slice(b"%PDF-1.4\n");
    let mut offsets: Vec<usize> = vec![0];
    for obj in &objects {
        offsets.push(pdf.len());
        pdf.extend_from_slice(obj.as_bytes());
    }
    let xref_offset = pdf.len();
    pdf.extend_from_slice(format!("xref\n0 {}\n", objects.len() + 1).as_bytes());
    pdf.extend_from_slice(b"0000000000 65535 f \n");
    for off in offsets.iter().skip(1) {
        pdf.extend_from_slice(format!("{off:010} 00000 n \n").as_bytes());
    }
    pdf.extend_from_slice(
        format!(
            "trailer\n<< /Size {} /Root 1 0 R >>\nstartxref\n{}\n%%EOF\n",
            objects.len() + 1,
            xref_offset
        )
        .as_bytes(),
    );
    pdf
}
