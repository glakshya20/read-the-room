from app.limits import Bucket


def test_burst_is_limited_then_refills():
    bucket = Bucket()
    assert all(bucket.allow(0) for _ in range(10))
    assert not bucket.allow(0)
    assert bucket.allow(1)
