"""Pluggable Local & External AI Provider Layer for SongNhat VoC (ANL-01..ANL-05).

Designed for clean team collaboration:
- AI/NLP Eng M1/M2/M3 can add/update models here without modifying Flask routes or Layer 1-5 core.
- Prioritizes local execution (Deterministic Lexicon Baseline, Local Ollama, Colab-trained PhoBERT).
- Enforces RFP limits:
  - ANL-05: Deterministic safety/outage priority scan ALWAYS runs independently of AI confidence.
  - Output token budget: max 600 output tokens per item pass.
  - Never fabricates AI output when an optional local/cloud provider is offline or unconfigured.
"""

from __future__ import annotations

import importlib.util
import json
import os
import urllib.error
import urllib.request
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional


class AIProviderRegistry:
    """Manages local-first and pluggable AI classifiers over Layer 2 `BaseClassifier`."""

    # RFP Section 2 & NFR 05 token and pass limits
    MAX_ITEM_PASSES = 2
    MAX_ITEM_INPUT_TOKENS = 4000
    MAX_ITEM_OUTPUT_TOKENS = 600
    MAX_REPORT_INPUT_TOKENS = 24000
    MAX_REPORT_OUTPUT_TOKENS = 3500

    def __init__(self, project_root: Path, nlp_mod: Any, intake_mod: Any) -> None:
        self.root = project_root
        self.nlp_mod = nlp_mod
        self.intake_mod = intake_mod
        self.taxonomy_json_path = (
            self.root / "5_layer_core" / "2_nlp_classification" / "taxonomy_v1.json"
        )
        self.phobert_dir = self.root / "models" / "phobert_voc"
        self.ollama_url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        self.ollama_model = os.environ.get("OLLAMA_MODEL", "qwen2.5:3b")
        self.ext_api_url = os.environ.get("VOC_AI_API_URL", "").strip()
        self.ext_api_key = os.environ.get("VOC_AI_API_KEY", "").strip()
        self.ext_api_model = os.environ.get("VOC_AI_MODEL", "gpt-4o-mini").strip()

        self._lexicon_clf = self.nlp_mod.DeterministicLexiconClassifier(self.taxonomy_json_path)
        self._hybrid_clf: Any = None
        train_split = self.root / "5_layer_core" / "2_nlp_classification" / "splits" / "train.jsonl"
        if train_split.exists():
            try:
                from voc_app.hybrid_classifier import HybridVietnameseClassifier

                self._hybrid_clf = HybridVietnameseClassifier(train_split)
            except Exception:
                self._hybrid_clf = None

    def _probe_ollama(self) -> Dict[str, Any]:
        try:
            req = urllib.request.Request(f"{self.ollama_url}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=1.2) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                models = [m.get("name", "") for m in data.get("models", [])]
                return {"available": True, "models": models, "endpoint": self.ollama_url}
        except Exception as exc:
            return {"available": False, "models": [], "endpoint": self.ollama_url, "detail": str(exc)}

    def _probe_phobert(self) -> Dict[str, Any]:
        has_weights = self.phobert_dir.exists() and (
            (self.phobert_dir / "config.json").exists()
            or any(self.phobert_dir.glob("*.safetensors"))
            or any(self.phobert_dir.glob("*.bin"))
        )
        has_transformers = importlib.util.find_spec("transformers") is not None
        has_torch = importlib.util.find_spec("torch") is not None
        return {
            "available": bool(has_weights and has_transformers and has_torch),
            "weights_present": has_weights,
            "transformers_installed": has_transformers,
            "torch_installed": has_torch,
            "checkpoint_dir": str(self.phobert_dir),
        }

    def list_providers(self) -> List[Dict[str, Any]]:
        ollama = self._probe_ollama()
        phobert = self._probe_phobert()
        ext_ok = bool(self.ext_api_url and self.ext_api_key)
        return [
            {
                "id": "auto_llm",
                "name": "Auto Zero-Shot LLM (Gemini / ChatGPT / Ollama qwen2.5:3b)",
                "type": "auto_zero_shot_llm",
                "available": True,
                "model_version": (
                    f"api-{self.ext_api_model}"
                    if ext_ok
                    else (f"ollama-{self.ollama_model}" if ollama["available"] else "hybrid-fallback")
                ),
                "description": "Tự động ưu tiên Zero-Shot LLM (Gemini/ChatGPT API → Ollama qwen2.5:3b offline → Hybrid fallback), không cần dữ liệu mẫu huấn luyện.",
            },
            {
                "id": "hybrid_vietnamese",
                "name": "Hybrid Vietnamese AI (TF-IDF Ridge + Negation/Sarcasm + Rule)",
                "type": "local_hybrid_ml",
                "available": self._hybrid_clf is not None,
                "model_version": self._hybrid_clf.model_version if self._hybrid_clf else "unavailable",
                "description": "Mô hình lai (Supervised TF-IDF Ridge + luật phủ định/mỉa mai + quét an toàn ANL-05), chạy local CPU.",
            },
            {
                "id": "lexicon_baseline",
                "name": "Vietnamese Lexicon + Negation Baseline (Local CPU)",
                "type": "local_deterministic",
                "available": True,
                "model_version": self._lexicon_clf.model_version,
                "description": "Bộ phân loại từ điển công nghiệp + luật phủ định tiếng Việt (Layer 2). Chạy offline 100%.",
            },
            {
                "id": "ollama_local",
                "name": f"Ollama Local LLM ({self.ollama_model})",
                "type": "local_llm",
                "available": ollama["available"],
                "models": ollama["models"],
                "endpoint": ollama["endpoint"],
                "description": "Mô hình LLM chạy local qua Ollama API (không gửi dữ liệu ra ngoài).",
            },
            {
                "id": "phobert_colab",
                "name": "PhoBERT Fine-tuned (Colab Pro Checkpoint)",
                "type": "local_pytorch",
                "available": phobert["available"],
                "details": phobert,
                "description": "Nạp trọng số PhoBERT huấn luyện trên Colab Pro từ thư mục models/phobert_voc/.",
            },
            {
                "id": "openai_compatible_api",
                "name": f"External AI API ({self.ext_api_model})",
                "type": "external_api",
                "available": ext_ok,
                "description": "Cổng tương thích OpenAI API (cấu hình qua VOC_AI_API_URL & VOC_AI_API_KEY).",
            },
        ]

    def analyze_text(self, text: str, provider_id: str = "lexicon_baseline") -> Dict[str, Any]:
        """Run real classification + deterministic priority scan on Vietnamese feedback text."""
        clean_text = self.nlp_mod.normalize_nfc(text or "").strip()
        if not clean_text:
            raise ValueError("Văn bản đầu vào không được để trống.")
        if len(clean_text) > self.intake_mod.MAX_ANALYZABLE_CHARS:
            raise ValueError(
                f"Vượt giới hạn {self.intake_mod.MAX_ANALYZABLE_CHARS} ký tự Unicode (DAT-03: không cắt cụt ngầm)."
            )

        redacted_text = self.intake_mod.redact_pii(clean_text)
        # ANL-05: Deterministic safety/outage scan always runs independently
        priority_flag, priority_keywords = self.intake_mod.scan_priority(redacted_text)

        # DAT-03 / NFR-05: Enforce per-pass token limit; if exceeded, hold model analysis
        # while retaining the deterministic priority scan on parseable text.
        est_input_tokens = max(1, len(redacted_text) // 4)
        if est_input_tokens > self.MAX_ITEM_INPUT_TOKENS:
            self._record_token_usage("item_analysis_held", provider_id, "held_token_limit", est_input_tokens, 0, 0)
            return {
                "provider_id": provider_id,
                "model_version": "held-token-limit",
                "taxonomy_version": self._lexicon_clf.taxonomy_version,
                "redacted_text": redacted_text,
                "aspects": [],
                "needs_review": True,
                "uncertainty_reason": "exceeds_pass_token_limit_DAT03",
                "priority_flag": bool(priority_flag),
                "priority_keywords": priority_keywords,
                "token_usage": {
                    "input_tokens": est_input_tokens,
                    "output_tokens": 0,
                    "pass_count": 0,
                    "limit_input_tokens": self.MAX_ITEM_INPUT_TOKENS,
                    "limit_output_tokens": self.MAX_ITEM_OUTPUT_TOKENS,
                },
            }

        if provider_id == "auto_llm":
            preds = []
            model_version = "auto-llm"
            if self.ext_api_url and self.ext_api_key:
                try:
                    preds, model_version = self._predict_via_external_api(redacted_text)
                except Exception:
                    preds = []
            if not preds and self._probe_ollama()["available"]:
                try:
                    preds, model_version = self._predict_via_ollama(redacted_text)
                except Exception:
                    preds = []
            if not preds:
                if self._hybrid_clf is not None:
                    out = self._hybrid_clf.predict_one(redacted_text)
                    preds = out["aspects"]
                    priority_flag = bool(priority_flag or out["priority_flag"])
                    model_version = f"fallback-{self._hybrid_clf.model_version}"
                else:
                    preds = [asdict(p) for p in self._lexicon_clf.predict(redacted_text)]
                    model_version = f"fallback-{self._lexicon_clf.model_version}"
        elif provider_id == "hybrid_vietnamese":
            if self._hybrid_clf is None:
                raise RuntimeError("HybridVietnameseClassifier chưa sẵn sàng (thiếu splits/train.jsonl).")
            out = self._hybrid_clf.predict_one(redacted_text)
            preds = out["aspects"]
            priority_flag = bool(priority_flag or out["priority_flag"])
            model_version = self._hybrid_clf.model_version
        elif provider_id == "lexicon_baseline":
            preds = [asdict(p) for p in self._lexicon_clf.predict(redacted_text)]
            model_version = self._lexicon_clf.model_version
        elif provider_id == "ollama_local":
            preds, model_version = self._predict_via_ollama(redacted_text)
        elif provider_id == "phobert_colab":
            preds, model_version = self._predict_via_phobert(redacted_text)
        elif provider_id == "openai_compatible_api":
            preds, model_version = self._predict_via_external_api(redacted_text)
        else:
            raise ValueError(f"Unknown AI provider: {provider_id}")

        needs_review = False
        uncertainty_reason = ""
        if priority_flag:
            needs_review = True
            uncertainty_reason = "priority_safety_review_required"
        elif not preds:
            needs_review = True
            uncertainty_reason = "no_theme_matched"
        elif len(preds) > 5:
            needs_review = True
            uncertainty_reason = "exceeds_5_themes_limit"
        elif any(p.get("confidence", 0.0) < 0.75 for p in preds):
            needs_review = True
            uncertainty_reason = "low_confidence_sentiment"
        elif any(p.get("sentiment") == "mixed" for p in preds):
            needs_review = True
            uncertainty_reason = "mixed_sentiment_review"

        est_output_tokens = min(self.MAX_ITEM_OUTPUT_TOKENS, max(16, len(json.dumps(preds, ensure_ascii=False)) // 4))
        self._record_token_usage("item_analysis", provider_id, model_version, est_input_tokens, est_output_tokens, 1)

        return {
            "provider_id": provider_id,
            "model_version": model_version,
            "taxonomy_version": self._lexicon_clf.taxonomy_version,
            "redacted_text": redacted_text,
            "aspects": preds,
            "needs_review": needs_review,
            "uncertainty_reason": uncertainty_reason,
            "priority_flag": bool(priority_flag),
            "priority_keywords": priority_keywords,
            "token_usage": {
                "input_tokens": est_input_tokens,
                "output_tokens": est_output_tokens,
                "pass_count": 1,
                "limit_passes": self.MAX_ITEM_PASSES,
                "limit_input_tokens": self.MAX_ITEM_INPUT_TOKENS,
                "limit_output_tokens": self.MAX_ITEM_OUTPUT_TOKENS,
            },
        }

    def _record_token_usage(
        self,
        operation: str,
        provider_id: str,
        model_version: str,
        input_tokens: int,
        output_tokens: int,
        pass_count: int,
    ) -> None:
        """Record token usage into PostgreSQL token_usage_ledger (NFR 05)."""
        db_url = os.environ.get("DATABASE_URL", "").strip()
        if not db_url:
            return
        try:
            import psycopg2  # type: ignore

            # Local deterministic/hybrid models incur 0 external API token cost
            est_cost_vnd = 0.0 if provider_id in {"lexicon_baseline", "hybrid_vietnamese", "ollama_local", "phobert_colab"} else round((input_tokens * 0.004 + output_tokens * 0.015), 2)
            with psycopg2.connect(db_url) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO token_usage_ledger
                            (operation, provider_id, model_version, input_tokens, output_tokens, pass_count, estimated_cost_vnd)
                        VALUES (%s, %s, %s, %s, %s, %s, %s)
                        """,
                        (operation, provider_id, model_version, input_tokens, output_tokens, pass_count, est_cost_vnd),
                    )
        except Exception:
            pass

    def _build_absa_prompt(self, redacted_text: str) -> str:
        themes_desc = "\n".join(
            f"- {t['theme_id']}: {t['label']}" for t in self._lexicon_clf.themes
        )
        return (
            "Bạn là bộ phân tích VoC tiếng Việt cho SongNhat. "
            "Chỉ chọn theme_id trong danh sách sau:\n"
            f"{themes_desc}\n"
            "Với mỗi khía cạnh xuất hiện, trả về JSON array các object có dạng:\n"
            '[{"theme_id":"...", "sentiment":"positive|negative|mixed|neutral", "quote":"trích đoạn ngắn", "confidence":0.85}]\n'
            "Chỉ trả về duy nhất JSON array hợp lệ, không giải thích thêm, không tự suy diễn nguyên nhân gốc rễ. Văn bản:\n"
            f"{redacted_text[:3000]}"
        )

    def _ground_llm_predictions(
        self, raw_json_text: str, redacted_text: str
    ) -> List[Dict[str, Any]]:
        theme_map = {t["theme_id"]: t["label"] for t in self._lexicon_clf.themes}
        valid_sentiments = {"positive", "negative", "mixed", "neutral"}
        start = raw_json_text.find("[")
        end = raw_json_text.rfind("]")
        if start == -1 or end == -1:
            return []
        parsed = json.loads(raw_json_text[start : end + 1])
        results: List[Dict[str, Any]] = []
        for item in parsed:
            tid = item.get("theme_id", "")
            if tid not in theme_map:
                continue
            sent = item.get("sentiment", "neutral")
            if sent not in valid_sentiments:
                sent = "neutral"
            quote = str(item.get("quote", "")).strip()
            s_idx, e_idx, span = self.nlp_mod.find_evidence_span(redacted_text, quote or tid)
            results.append(
                {
                    "theme_id": tid,
                    "theme_label": theme_map[tid],
                    "sentiment": sent,
                    "evidence_span": span,
                    "span_start": s_idx,
                    "span_end": e_idx,
                    "confidence": float(item.get("confidence", 0.75)),
                }
            )
        return results

    def _predict_via_ollama(self, redacted_text: str) -> tuple[List[Dict[str, Any]], str]:
        probe = self._probe_ollama()
        if not probe["available"]:
            raise RuntimeError(
                f"Ollama chưa chạy tại {self.ollama_url}. Hãy khởi động Ollama hoặc dùng Lexicon Baseline."
            )
        payload = json.dumps(
            {
                "model": self.ollama_model,
                "prompt": self._build_absa_prompt(redacted_text),
                "stream": False,
                "options": {"num_predict": 220, "temperature": 0.1},
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.ollama_url}/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        preds = self._ground_llm_predictions(data.get("response", ""), redacted_text)
        return preds, f"ollama-{self.ollama_model}"

    def _predict_via_phobert(self, redacted_text: str) -> tuple[List[Dict[str, Any]], str]:
        probe = self._probe_phobert()
        if not probe["available"]:
            raise RuntimeError(
                f"Chưa có checkpoint PhoBERT tại {self.phobert_dir} hoặc thiếu thư viện transformers/torch."
            )
        from transformers import pipeline  # type: ignore

        clf = pipeline("text-classification", model=str(self.phobert_dir), tokenizer=str(self.phobert_dir))
        out = clf(redacted_text[:512])
        theme_map = {t["theme_id"]: t["label"] for t in self._lexicon_clf.themes}
        preds: List[Dict[str, Any]] = []
        for row in out:
            lbl = row.get("label", "")
            tid = lbl if lbl in theme_map else self._lexicon_clf.themes[0]["theme_id"]
            s_idx, e_idx, span = self.nlp_mod.find_evidence_span(redacted_text, redacted_text[:60])
            preds.append(
                {
                    "theme_id": tid,
                    "theme_label": theme_map.get(tid, tid),
                    "sentiment": self.nlp_mod.score_local_sentiment(span),
                    "evidence_span": span,
                    "span_start": s_idx,
                    "span_end": e_idx,
                    "confidence": round(float(row.get("score", 0.7)), 3),
                }
            )
        return preds, "phobert-colab-local"

    def _predict_via_external_api(self, redacted_text: str) -> tuple[List[Dict[str, Any]], str]:
        if not (self.ext_api_url and self.ext_api_key):
            raise RuntimeError("Chưa cấu hình VOC_AI_API_URL và VOC_AI_API_KEY.")
        payload = json.dumps(
            {
                "model": self.ext_api_model,
                "messages": [{"role": "user", "content": self._build_absa_prompt(redacted_text)}],
                "max_tokens": 600,
                "temperature": 0.1,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            self.ext_api_url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.ext_api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        preds = self._ground_llm_predictions(content, redacted_text)
        return preds, f"api-{self.ext_api_model}"
