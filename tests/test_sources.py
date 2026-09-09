from jobradar.sources.remoteok import RemoteOKAdapter
from jobradar.sources.wwr import WWRAdapter
from jobradar.sources.arbeitnow import ArbeitnowAdapter

def test_source_names():
    assert {RemoteOKAdapter().name, WWRAdapter().name, ArbeitnowAdapter().name} == {"remoteok","weworkremotely","arbeitnow"}
