import httpx
import pytest

from hirest_integrations.contracts import IntegrationAuthError
from hirest_integrations.google_adapter import GoogleGmailAdapter


@pytest.mark.parametrize("status", [200, 400, 429, 503])
def test_google_erasure_revocation_requires_provider_confirmation(monkeypatch, status):
    real_client = httpx.Client
    seen = []

    def respond(request):
        seen.append(request)
        return httpx.Response(status)

    monkeypatch.setattr(
        httpx, "Client", lambda **kwargs: real_client(transport=httpx.MockTransport(respond), **kwargs)
    )
    adapter = GoogleGmailAdapter()
    if status == 200:
        adapter.revoke_token_checked(token="disposable-test-token")
    else:
        with pytest.raises(IntegrationAuthError, match="could not be confirmed"):
            adapter.revoke_token_checked(token="disposable-test-token")
    assert seen[0].url.query == b""
    assert seen[0].content == b"token=disposable-test-token"
