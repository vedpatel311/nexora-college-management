"""Provider diagnostics are fixed categories, numeric statuses and allowlisted codes."""
import httpx
import pytest
from sqlalchemy import select
from test_workflows import client
from test_render_free import prepare_brevo_job,mock_http
from app import email_worker
from app.models import EmailOutbox


@pytest.mark.parametrize('status,body,category,code',[
    (401,{'code':'unauthorized','message':'PRIVATE_KEY_AND_LINK'},'authentication','unauthorized'),
    (403,{'code':'permission_denied','message':'PRIVATE_KEY_AND_LINK'},'permission_or_account_restriction','permission_denied'),
    (400,{'code':'invalid_parameter','message':'PRIVATE_KEY_AND_LINK'},'request_rejected','invalid_parameter'),
    (400,{'code':'PRIVATE_KEY_AND_LINK'},'request_rejected','unrecognized'),
    (400,{'code':['PRIVATE_KEY_AND_LINK']},'request_rejected','unrecognized'),
    (429,{},'rate_limit','unrecognized'),
    (503,{},'provider_unavailable','unrecognized'),
    (201,{},'invalid_provider_response','unrecognized'),
])
def test_safe_provider_status_in_outbox(client,monkeypatch,status,body,category,code):
    prepare_brevo_job(client,monkeypatch)
    mock_http(monkeypatch,lambda request:httpx.Response(status,json=body))
    assert email_worker.process_one(client.factory)
    with client.factory() as db:
        job=db.scalar(select(EmailOutbox))
        assert f'Brevo HTTP {status}; category={category}; code={code}' in job.last_error
        assert 'PRIVATE' not in job.last_error and 'SYNTHETIC_TEST_KEY' not in job.last_error
        assert job.status==('FAILED' if status in (400,401,403) else 'QUEUED')
