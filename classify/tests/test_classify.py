import importlib.util, os, sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
import main as c  # noqa: E402

spec = importlib.util.spec_from_file_location("score", os.path.join(HERE, "..", "..", "eval", "score.py"))
score_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(score_mod)


def lab(cid, root="fees_charges", sev=3, flag=False, conf=0.9):
    return {"complaint_id": cid, "root_cause": root, "severity": sev, "regulatory_flag": flag, "confidence": conf}


def test_validate_keeps_good_rejects_bad():
    raw = [lab(1), lab(2, root="made_up"), lab(3, sev=9), lab(99), lab(1, root="other"), "junk"]
    good, rejected = c.validate(raw, {1, 2, 3})
    assert [g.complaint_id for g in good] == [1]          # 2 bad enum, 3 bad severity, 99 not in batch, dup 1 ignored
    assert good[0].root_cause == "fees_charges"
    assert rejected == 2


def test_quota_detection():
    assert c.is_daily_quota(Exception("429 RESOURCE_EXHAUSTED: quota exceeded GenerateRequestsPerDay"))
    assert not c.is_daily_quota(Exception("429 RESOURCE_EXHAUSTED: per minute"))
    assert c.is_retryable(Exception("503 UNAVAILABLE"))
    assert not c.is_retryable(Exception("400 INVALID_ARGUMENT"))


def test_prompt_truncates_long_narratives():
    p = c.build_prompt("T", [{"complaint_id": 1, "product": "P", "issue": "I", "narrative": "x" * 10000}])
    assert p.count("x") == 6000


def test_score_metrics():
    rows = []
    for i in range(10):   # product A: 9/10 right, share 0.9
        rows.append({"product": "A", "product_share": 0.9, "h_root": "credit_report_error",
                     "m_root": "credit_report_error" if i else "other", "h_sev": 3, "m_sev": 4, "h_flag": True, "m_flag": True})
    for i in range(10):   # product B: 5/10 right, share 0.1
        rows.append({"product": "B", "product_share": 0.1, "h_root": "fees_charges",
                     "m_root": "fees_charges" if i < 5 else "other", "h_sev": 2, "m_sev": 2, "h_flag": False, "m_flag": i == 0})
    s = score_mod.score(rows)
    assert abs(s["accuracy"] - 0.70) < 1e-9
    assert abs(s["weighted_accuracy"] - (0.9 * 0.9 + 0.1 * 0.5)) < 1e-9
    assert abs(s["severity_mae"] - 0.5) < 1e-9
    assert s["per_product"]["B"] == (0.5, 10)
    assert s["top_confusions"][0] == (("fees_charges", "other"), 5)
