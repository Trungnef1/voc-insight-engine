import unittest

from voc.rules import analyze_text


class RulesTests(unittest.TestCase):
    def test_priority_flags_and_exact_spans(self):
        text = "Motor MTR-100 bị nóng bất thường, có mùi khét khi chạy."
        result = analyze_text(text)

        rule_ids = {f["rule_id"] for f in result["priority_flags"]}
        self.assertIn("P06", rule_ids)
        self.assertIn("P07", rule_ids)
        self.assertIn("reported_product_concern", result["themes"])
        self.assertEqual(result["sentiment_hint"], "negative")

        for ev in result["evidence"]:
            self.assertEqual(text[ev["start"]:ev["end"]], ev["quote"])

    def test_accent_insensitive_matching_preserves_original_span(self):
        text = "giao hang tre qua, khong ai bao truoc"
        result = analyze_text(text)

        self.assertIn("delivery_communication", result["themes"])
        self.assertTrue(len(result["evidence"]) > 0)
        for ev in result["evidence"]:
            self.assertEqual(text[ev["start"]:ev["end"]], ev["quote"])

    def test_neutral_text_has_no_priority_flags(self):
        result = analyze_text("Cảm ơn bộ phận hỗ trợ đã gửi thông tin.")
        self.assertEqual(result["priority_flags"], [])

    def test_no_false_positive_on_diacritics_or_substrings(self):
        text = "Sản phẩm tôi vừa mua hôm qua, hôm nay tôi mở lên mà nó không lên"
        result = analyze_text(text)

        self.assertEqual(result["priority_flags"], [])
        self.assertIn("reported_product_concern", result["themes"])
        quotes = [e["quote"] for e in result["evidence"]]
        self.assertIn("không lên", quotes)
        self.assertNotIn("nó", quotes)
        self.assertNotIn("hông", quotes)

    def test_running_machine_does_not_trigger_fire_priority(self):
        result = analyze_text("Máy chạy ổn định, không có vấn đề gì.")
        self.assertEqual(result["priority_flags"], [])

    def test_aspect_sentiments_for_mixed_feedback(self):
        text = "Báo giá rõ ràng lắm nhưng giao hàng trễ quá."
        result = analyze_text(text)
        self.assertIn("quotation_clarity", result["themes"])
        self.assertIn("delivery_communication", result["themes"])
        self.assertEqual(result["aspect_sentiments"]["quotation_clarity"], "positive")
        self.assertEqual(result["aspect_sentiments"]["delivery_communication"], "negative")

    def test_mixed_diacritic_multiword_safety_and_mechanical_failure(self):
        # Mixed-diacritic typo: 'qua nhiệt' instead of 'quá nhiệt' must still trigger P05
        r1 = analyze_text("bị qua nhiệt khi mới hoạt động")
        self.assertIn("P05", {f["rule_id"] for f in r1["priority_flags"]})
        self.assertIn("reported_product_concern", r1["themes"])
        self.assertEqual(r1["sentiment_hint"], "negative")

        # Mechanical motor failure wording
        r2 = analyze_text("motor bị kẹt không quay")
        self.assertIn("reported_product_concern", r2["themes"])
        self.assertEqual(r2["sentiment_hint"], "negative")


if __name__ == "__main__":
    unittest.main()
