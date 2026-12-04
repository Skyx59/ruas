import pytest

from src.errors import ContractUnavailable
from src.lumiseal import LumiSealAdapter


def never_called(*args, **kwargs):
    raise AssertionError("no request may be sent while the contract is unknown")


@pytest.mark.parametrize("base_url,api_key", [(None, None), ("https://lumiseal.test", None), (None, "key")])
def test_unconfigured_adapter_is_contract_unavailable(base_url, api_key):
    adapter = LumiSealAdapter(base_url, api_key, never_called)
    assert not adapter.configured
    with pytest.raises(ContractUnavailable, match="LUMISEAL_BASE_URL and LUMISEAL_API_KEY"):
        adapter.create_session(reference="u", guide_version="v1", guide_pdf_url="https://x/p.pdf", callback_url=None)
    with pytest.raises(ContractUnavailable):
        adapter.get_session("s")
    with pytest.raises(ContractUnavailable):
        adapter.verify_webhook(b"{}", {})


def test_configured_adapter_sends_nothing_until_the_contract_is_confirmed():
    adapter = LumiSealAdapter("https://lumiseal.test", "key", never_called)
    assert adapter.configured
    calls = [
        lambda: adapter.create_session(reference="u", guide_version="v1", guide_pdf_url="https://x/p.pdf", callback_url=None),
        lambda: adapter.get_session("s"),
        lambda: adapter.verify_webhook(b"{}", {}),
        lambda: adapter.parse_webhook(b"{}"),
    ]
    for call in calls:
        with pytest.raises(ContractUnavailable, match="not confirmed yet"):
            call()
