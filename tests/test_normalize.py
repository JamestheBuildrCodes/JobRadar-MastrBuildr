from jobradar.core.schemas import RawJob
from jobradar.core.normalize import normalize_job, fingerprint

def test_normalization_is_stable():
    a=normalize_job(RawJob("x","1","  Python   Developer "," Acme ",url="https://example.com/job/#x",skills=["Python"," python "]))
    b=normalize_job(RawJob("x","2","Python Developer","Acme",url="https://example.com/job/",skills=["python"]))
    assert a.title=="Python Developer" and a.company=="Acme" and a.url==b.url
    assert fingerprint(a)==fingerprint(b)
