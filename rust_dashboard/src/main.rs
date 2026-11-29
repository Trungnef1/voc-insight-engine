use std::env;
use std::fs;
use std::io::{BufRead, BufReader, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::thread;

fn json_escape(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 8);
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => out.push(' '),
            c => out.push(c),
        }
    }
    out
}

fn parse_csv_line(line: &str) -> Vec<String> {
    let mut fields = Vec::new();
    let mut current = String::new();
    let mut in_quotes = false;
    let mut chars = line.chars().peekable();
    while let Some(c) = chars.next() {
        if c == '"' {
            if in_quotes && chars.peek() == Some(&'"') {
                current.push('"');
                chars.next();
            } else {
                in_quotes = !in_quotes;
            }
        } else if c == ',' && !in_quotes {
            fields.push(current);
            current = String::new();
        } else {
            current.push(c);
        }
    }
    fields.push(current);
    fields
}

fn read_csv_as_json(path: &Path, limit: usize, source_tag: Option<&str>) -> String {
    let content = match fs::read_to_string(path) {
        Ok(c) => c,
        Err(_) => return "[]".to_string(),
    };
    let mut lines = content.lines();
    let headers: Vec<String> = match lines.next() {
        Some(h) => parse_csv_line(h),
        None => return "[]".to_string(),
    };

    let mut rows_json = Vec::new();
    for line in lines.take(limit) {
        if line.trim().is_empty() {
            continue;
        }
        let values = parse_csv_line(line);
        let mut pairs = Vec::new();
        if let Some(tag) = source_tag {
            pairs.push(format!("\"_source_file\":\"{}\"", json_escape(tag)));
        }
        for (idx, key) in headers.iter().enumerate() {
            let val = values.get(idx).map(|s| s.as_str()).unwrap_or("");
            pairs.push(format!("\"{}\":\"{}\"", json_escape(key), json_escape(val)));
        }
        rows_json.push(format!("{{{}}}", pairs.join(",")));
    }
    format!("[{}]", rows_json.join(","))
}

fn read_quarantine_json(root: &Path) -> String {
    let qdir = root.join("5_layer_core/1_controlled_intake/intake_output_b2b_pilot/quarantine_queue");
    let entries = match fs::read_dir(&qdir) {
        Ok(e) => e,
        Err(_) => return "[]".to_string(),
    };
    let mut all_items = Vec::new();
    for entry in entries.flatten() {
        let p = entry.path();
        if p.extension().and_then(|s| s.to_str()) == Some("csv") {
            let fname = p.file_name().and_then(|s| s.to_str()).unwrap_or("quarantine.csv");
            let arr = read_csv_as_json(&p, 100, Some(fname));
            let trimmed = arr.trim_start_matches('[').trim_end_matches(']');
            if !trimmed.is_empty() {
                all_items.push(trimmed.to_string());
            }
        }
    }
    format!("[{}]", all_items.join(","))
}

fn send_response(mut stream: TcpStream, status: &str, content_type: &str, body: &str) {
    let response = format!(
        "HTTP/1.1 {status}\r\nContent-Type: {content_type}\r\nContent-Length: {}\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n{body}",
        body.len()
    );
    let _ = stream.write_all(response.as_bytes());
    let _ = stream.flush();
}

fn handle_client(stream: TcpStream, workspace_root: PathBuf) {
    let mut reader = BufReader::new(&stream);
    let mut request_line = String::new();
    if reader.read_line(&mut request_line).is_err() {
        return;
    }
    let path = request_line
        .split_whitespace()
        .nth(1)
        .unwrap_or("/")
        .split('?')
        .next()
        .unwrap_or("/");

    match path {
        "/" | "/index.html" => {
            let html_path = workspace_root.join("rust_dashboard/static/index.html");
            match fs::read_to_string(&html_path) {
                Ok(html) => send_response(stream, "200 OK", "text/html; charset=utf-8", &html),
                Err(e) => send_response(
                    stream,
                    "500 Internal Server Error",
                    "text/plain; charset=utf-8",
                    &format!("Failed to load UI: {e}"),
                ),
            }
        }
        "/api/layer1" => serve_json_file(
            stream,
            &workspace_root.join("5_layer_core/1_controlled_intake/intake_output_b2b_pilot/normalized_store/coverage_report.json"),
        ),
        "/api/quarantine" => {
            let body = read_quarantine_json(&workspace_root);
            send_response(stream, "200 OK", "application/json; charset=utf-8", &body);
        }
        "/api/layer2" => serve_json_file(
            stream,
            &workspace_root.join("5_layer_core/2_nlp_classification/nlp_output/classification_summary.json"),
        ),
        "/api/review" => {
            let p = workspace_root.join("5_layer_core/2_nlp_classification/nlp_output/review_candidates.csv");
            let body = read_csv_as_json(&p, 50, None);
            send_response(stream, "200 OK", "application/json; charset=utf-8", &body);
        }
        "/api/layer3" => serve_json_file(
            stream,
            &workspace_root.join("5_layer_core/3_measurement_service/measurement_output/measurement_snapshot.json"),
        ),
        "/api/layer4" => serve_json_file(
            stream,
            &workspace_root.join("5_layer_core/4_insight_workspace/workspace_output/report_bundle.json"),
        ),
        "/api/layer5" => serve_json_file(
            stream,
            &workspace_root.join("5_layer_core/5_human_review_governance/governance_output/report_registry.json"),
        ),
        _ => send_response(
            stream,
            "404 Not Found",
            "application/json; charset=utf-8",
            "{\"error\":\"Not found\"}",
        ),
    }
}

fn serve_json_file(stream: TcpStream, path: &Path) {
    match fs::read_to_string(path) {
        Ok(content) => send_response(stream, "200 OK", "application/json; charset=utf-8", &content),
        Err(e) => {
            let msg = format!(
                "{{\"error\":\"File not found\",\"path\":\"{}\",\"detail\":\"{}\"}}",
                json_escape(&path.display().to_string()),
                json_escape(&e.to_string())
            );
            send_response(stream, "404 Not Found", "application/json; charset=utf-8", &msg);
        }
    }
}

fn resolve_workspace_root() -> PathBuf {
    let cwd = env::current_dir().unwrap_or_else(|_| PathBuf::from("."));
    if cwd.join("5_layer_core").exists() {
        return cwd;
    }
    if let Some(parent) = cwd.parent() {
        if parent.join("5_layer_core").exists() {
            return parent.to_path_buf();
        }
    }
    cwd
}

fn main() {
    let port = env::var("PORT").unwrap_or_else(|_| "8080".to_string());
    let addr = format!("127.0.0.1:{port}");
    let workspace_root = resolve_workspace_root();
    let listener = TcpListener::bind(&addr).expect("Failed to bind TCP listener");

    println!("SongNhat VoC 5-Layer Dashboard running at http://{addr}");
    println!("Workspace root: {}", workspace_root.display());

    for stream in listener.incoming().flatten() {
        let root = workspace_root.clone();
        thread::spawn(move || handle_client(stream, root));
    }
}
