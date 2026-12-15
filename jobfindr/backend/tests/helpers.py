from .conftest import JOB_DESC, RSS, rss_item
FEED = "https://feed.example.test/jobs.xml"

def discover(client, h, pages, items=None, feed=FEED, name="Feed"):
    """Add an RSS source, scan it, and return the job ids found."""
    pages[feed] = RSS % (items or rss_item("Senior Python Developer at Acme", "https://acme.test/j/1", JOB_DESC))
    sid = client.post("/api/sources", headers=h, json={"kind": "rss", "name": name, "location": feed}).json()["id"]
    assert client.post(f"/api/sources/{sid}/scan", headers=h).status_code == 202
    return sid, [j["id"] for j in client.get("/api/jobs", headers=h).json()["items"]]

def fill_profile(client, h, **extra):
    client.put("/api/profile", headers=h, json={"headline": "Backend developer", "years_experience": 6, "seniority": "senior", "remote_preference": "any",
                                              "desired_roles": ["Python Developer"], "location": "Berlin, Germany", **extra})
    for s in ("Python", "Docker", "PostgreSQL"):
        client.post("/api/profile/skills", headers=h, json={"name": s})
