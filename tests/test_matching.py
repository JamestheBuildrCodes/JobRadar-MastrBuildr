from jobradar.core.schemas import SearchCriteria, RawJob
from jobradar.core.matching import score

def test_good_match_beats_bad_match():
    c=SearchCriteria("Python Backend Developer",["Lagos"],"remote",500000,"NGN",skills=["Python","FastAPI","PostgreSQL"])
    good=RawJob("t","1","Senior Python Backend Developer","A",url="https://x/1",location="Lagos / Remote",remote_type="remote",salary_max=900000,salary_currency="NGN",skills=["Python","FastAPI","PostgreSQL"])
    bad=RawJob("t","2","Graphic Designer","B",url="https://x/2",location="Lagos",remote_type="onsite",skills=["Photoshop"])
    assert score(c,good).score > score(c,bad).score
    assert score(c,good).score >= 75
