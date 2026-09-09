from jobradar.core.schemas import SearchCriteria, RawJob
from jobradar.core.matching import score

CASES=[
    (SearchCriteria("Python Backend Developer",["Lagos"],"remote",500000,"NGN",None,None,None,["Python","FastAPI","PostgreSQL"],[]), RawJob("test", "1", "Senior Python Backend Developer", "A", url="https://x/1", location="Lagos / Remote", remote_type="remote", salary_max=900000, salary_currency="NGN", skills=["Python","FastAPI","PostgreSQL"]), True),
    (SearchCriteria("Python Backend Developer",["Lagos"],"remote",500000,"NGN",None,None,None,["Python","FastAPI","PostgreSQL"],[]), RawJob("test", "2", "Junior Graphic Designer", "B", url="https://x/2", location="Lagos", remote_type="onsite", skills=["Photoshop"]), False),
]
passed=0
for c,j,expected in CASES:
    got=score(c,j).score>=75
    print(j.title, score(c,j).score, "PASS" if got==expected else "FAIL")
    passed += got==expected
print(f"Backtest: {passed}/{len(CASES)} passed")
raise SystemExit(0 if passed==len(CASES) else 1)
