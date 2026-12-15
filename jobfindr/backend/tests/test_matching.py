from types import SimpleNamespace as NS
from app.services.matching import Snapshot, compute, suggest_resume
from .helpers import discover, fill_profile

def job(**kw):
    base = dict(title="Senior Python Developer", category="software_development", experience_min_years=5, seniority="senior", work_mode="remote", location="",
                country="", salary_min=90000, salary_max=120000, salary_currency="USD", salary_period="year", employment_type="full_time")
    return NS(**{**base, **kw})

def snap(**kw):
    base = dict(skills={"python", "docker", "postgresql"}, years=6, seniority="senior", remote_pref="any", desired_roles=["Python Developer"], employment_types=["full_time"],
                salary_min=80000, salary_max=None, currency="USD", location="Berlin", country="Germany", preferred_locations=[])
    return Snapshot(**{**base, **kw})

def test_strong_match_is_explained():
    r = compute(snap(), job(), ["python", "docker", "aws"])
    assert r["score"] >= 85 and r["category"] == "excellent"
    assert r["matched_skills"] == ["docker", "python"] and r["missing_skills"] == ["aws"]
    assert "2 of 3 listed skills" in r["explanation"] and set(r["breakdown"]) == {"skills", "role", "experience", "seniority", "location", "salary", "employment"}

def test_unknown_information_is_not_a_mismatch():
    full = compute(snap(), job(), ["python"])
    sparse = compute(snap(), job(experience_min_years=None, seniority="", salary_min=None, salary_max=None, employment_type=""), ["python"])
    assert sparse["breakdown"]["experience"]["score"] is None and sparse["score"] >= full["score"] - 5
    assert sparse["confidence"] < full["confidence"] and "Not enough information" in sparse["explanation"]

def test_genuine_mismatches_lower_the_score_and_raise_concerns():
    r = compute(snap(years=1, seniority="junior", remote_pref="remote_only", salary_min=200000), job(work_mode="onsite", location="Lagos", country="Nigeria"), ["rust", "go"])
    assert r["score"] < 40 and r["category"] == "low"
    text = " ".join(r["concerns"])
    assert "years" in text and "remote" in text.lower() and "Seniority" in text and "below your minimum" in text

def test_empty_profile_never_fabricates_a_score():
    r = compute(Snapshot(), job(experience_min_years=None, seniority="", work_mode="", salary_min=None, employment_type=""), [])
    assert r["score"] == 0 and "not enough" in r["explanation"].lower()
    r2 = compute(Snapshot(), job(), ["python"])
    assert "Add skills" in " ".join(r2["concerns"])

def test_currency_mismatch_is_flagged_not_compared():
    r = compute(snap(currency="EUR"), job(), ["python"])
    assert r["breakdown"]["salary"]["score"] is None and any("currency" in c for c in r["concerns"])

def test_resume_suggestion_prefers_category_then_skills():
    rs = [("a", "content_writing", False, {"seo"}), ("b", "software_development", False, {"python"}), ("c", "other", True, set())]
    s = Snapshot(resumes=rs)
    assert suggest_resume(s, "software_development", {"python"}) == "b"
    assert suggest_resume(s, "design", {"seo"}) == "a"
    assert suggest_resume(s, "design", set()) == "c"

def test_matches_api_end_to_end(client, ada, fake_network):
    fill_profile(client, ada)
    discover(client, ada, fake_network)
    m = client.get("/api/matches", headers=ada).json()
    assert m["total"] == 1
    item = m["items"][0]["match"]
    assert item["score"] >= 70 and "python" in item["matched_skills"] and item["method"] == "heuristic-v1" and "not an AI judgement" in item["method_note"]
    jid = m["items"][0]["job"]["id"]
    assert client.get(f"/api/matches/{jid}", headers=ada).status_code == 200
    assert client.get("/api/matches?category=low", headers=ada).json()["total"] == 0
    client.post(f"/api/jobs/{jid}/dismiss", headers=ada)
    assert client.get("/api/matches", headers=ada).json()["total"] == 0
    assert client.post("/api/matches/recompute", headers=ada).status_code == 202
