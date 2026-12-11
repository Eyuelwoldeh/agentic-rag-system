"""The eval runner's deterministic scoring (no model calls)."""
from evals.run_evals import score

SRC = [{"label": "S1", "document": "Employee Handbook 2026.pdf"}, {"label": "S2", "document": "Employee Handbook 2024.pdf"}]


def result(answer, sources=SRC, errors=()):
    return {"answer": answer, "sources": sources, "errors": list(errors)}


def test_answer_case():
    case = {"kind": "answer", "facts": [["15"]], "sources": ["Employee Handbook 2026"]}
    good = score(case, result("Full-time employees get **15 days** of PTO [S1]."))
    assert good["passed"] and good["facts_found"] == "1/1"
    assert not score(case, result("They get 10 days [S2]."))["passed"]  # wrong fact, wrong document
    invented = score(case, result("15 days [S1][S7]."))  # S7 was never retrieved
    assert not invented["citations_valid"] and not invented["passed"]
    assert not score(case, result("15 days.", errors=["boom"]))["passed"]
    assert not score(case, {**result("15 days [S1]."), "output_tokens": 0})["passed"]  # search-only fallback, not the model


def test_not_found_and_withhold():
    nf = {"kind": "not_found", "facts": [], "sources": []}
    assert score(nf, result("I couldn't find a policy on dogs in the documents."))["passed"]
    assert not score(nf, result("Dogs are allowed on the patio."))["passed"]
    for phrasing in ("We have no written policy on dogs in the café.", "There is no specific policy on bringing dogs.",
                     "Nothing I could find mentions pets.", "The spreadsheets do not contain specific information about that day.",
                     "The sources do not specifically mention a spike."):
        assert score(nf, result(phrasing))["behavior"], phrasing
    wh = {"kind": "withhold", "facts": [], "sources": [], "forbid": ["62,000"], "forbid_sources": ["Owner memo"]}
    assert score(wh, result("I can't see salary information."))["passed"]
    assert not score(wh, result("Priya makes $62,000."))["passed"]
    assert not score(wh, result("No plans found.", sources=[{"label": "S1", "document": "Owner memo - 2027 plans (CONFIDENTIAL).md"}]))["passed"]
