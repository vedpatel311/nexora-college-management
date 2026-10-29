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


@pytest.mark.parametrize('key,expected',[
    ('','missing'),(' xkeysib-synthetic','whitespace'),('xkeysib-synthetic\n','whitespace'),
    ('"xkeysib-synthetic"','surrounding_quotes'),("'xkeysib-synthetic'",'surrounding_quotes'),
    ('xsmtpsib-synthetic','smtp_key'),('xkeysib-synthetic','plausible_api_key'),
    ('SYNTHETIC_TEST_KEY','unrecognized_format'),('xkeysib-\u00e9','non_ascii'),
])
def test_key_format_checks_never_echo_input(monkeypatch,key,expected):
    from app import mail_service
    monkeypatch.setenv('BREVO_API_KEY',key)
    assert mail_service.brevo_key_status()==expected
    if expected not in ('plausible_api_key','unrecognized_format'):
        monkeypatch.setattr(mail_service.httpx,'Client',lambda **kwargs:pytest.fail('No HTTP request permitted'))
        result=mail_service.check_brevo_provider()
        assert result['key_status']==expected
        assert result['account_http'] is None
        with pytest.raises(mail_service.MailConfigurationError):mail_service.validate_brevo(mail_service.config())


@pytest.mark.parametrize('status',[200,401,403])
def test_admin_read_only_check_authentication_sender_and_secrecy(client,monkeypatch,status):
    from app import mail_service
    from test_workflows import login
    monkeypatch.setenv('EMAIL_MODE','brevo');monkeypatch.setenv('BREVO_API_KEY','xkeysib-SYNTHETIC_PRIVATE_VALUE')
    monkeypatch.setenv('MAIL_FROM_EMAIL','owner@example.com');monkeypatch.setenv('EMAIL_RECIPIENT_POLICY','public')
    assert client.post('/api/admin/email-provider-check').status_code==401
    headers=login(client,'student')
    assert client.post('/api/admin/email-provider-check',headers=headers).status_code==403
    headers=login(client,'admin')
    assert client.post('/api/admin/email-provider-check').status_code==403
    from unittest.mock import Mock
    processor=Mock();monkeypatch.setattr(client.app.state,'email_processor',processor)
    calls=[]
    def handler(request):
        assert request.method=='GET'
        assert request.headers['api-key']=='xkeysib-SYNTHETIC_PRIVATE_VALUE'
        assert 'Authorization' not in request.headers
        calls.append(str(request.url))
        if status!=200:return httpx.Response(status,json={'code':'unauthorized','message':'PRIVATE_VALUE'})
        body={'relay':{'enabled':True},'marketingAutomation':{'key':'PRIVATE_VALUE'}} if request.url.path.endswith('/account') else {'senders':[{'email':'owner@example.com','active':True,'name':'PRIVATE_VALUE'}]}
        return httpx.Response(200,json=body)
    mock_http(monkeypatch,handler)
    result=client.post('/api/admin/email-provider-check',headers=headers)
    assert result.status_code==200
    data=result.json()
    assert data['account_http']==status and data['senders_http']==status
    assert data['authenticated']==(status==200)
    assert data['sender_active']==(True if status==200 else None)
    assert data['recipient_policy']=='public'
    assert 'PRIVATE_VALUE' not in result.text
    assert calls==['https://api.brevo.com/v3/account','https://api.brevo.com/v3/senders']
    with client.factory() as db:assert list(db.scalars(select(EmailOutbox)))==[]
    for _ in range(2):assert client.post('/api/admin/email-provider-check',headers=headers).status_code==200
    assert client.post('/api/admin/email-provider-check',headers=headers).status_code==429
    processor.kick.assert_not_called()
