from jobradar.core.schemas import RawJob
from jobradar.core.quality import quality

def test_invalid_url_lowers_quality():
    q,_=quality(RawJob("x",None,"Job","Co",url="bad",description="short"))
    assert q < 60
