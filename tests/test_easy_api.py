from easy_agent import EasyAgent, Profile, ask, create


def test_public_api_symbols():
    assert EasyAgent is not None
    assert Profile is not None
    assert callable(create)
    assert callable(ask)
