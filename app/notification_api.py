"""Admin-only email state/retries and in-portal notifications. No raw email/token previews."""
import os
from fastapi import APIRouter,Depends,HTTPException,Query
from sqlalchemy import select,func
from .database import get_db
from .models import EmailOutbox,AdminNotification,utcnow
from .security import require_role
from . import mail_service
router=APIRouter(prefix='/api/admin')
admin=require_role('admin')

@router.get('/email-outbox')
def outbox(status:str='',page:int=Query(default=1,ge=1),user=Depends(admin),db=Depends(get_db)):
    query=select(EmailOutbox)
    if status:
        if status not in ('QUEUED','SENDING','SENT','FAILED'):raise HTTPException(422,'Invalid email status')
        query=query.where(EmailOutbox.status==status)
    count=db.scalar(select(func.count()).select_from(query.subquery()))
    rows=db.scalars(query.order_by(EmailOutbox.id.desc()).offset((page-1)*30).limit(30)).all()
    return {'items':[{k:getattr(r,k) for k in ('id','event_key','recipient','template','status','attempts','retry_limit','available_at','created_at','sent_at','last_error','delivery_mode')} for r in rows],'total':count,'page':page,'per_page':30}

@router.post('/email-outbox/{job_id}/retry')
def retry(job_id:int,user=Depends(admin),db=Depends(get_db)):
    row=db.scalar(select(EmailOutbox).where(EmailOutbox.id==job_id).with_for_update())
    if not row:raise HTTPException(404,'Email job not found')
    if row.status!='FAILED':raise HTTPException(409,'Only failed email jobs can be retried')
    if mail_service.recipient_policy()=='public':
        try:mail_service.authorize_recipient(db,row.event_key,row.recipient,row.template)
        except mail_service.MailConfigurationError:raise HTTPException(409,'Saved email recipient requires administrative review') from None
    if row.event_key.startswith('admission:'):
        from .models import Admission,AdmissionHistory
        record=db.get(Admission,int(row.event_key.split(':')[1]))
        if record:db.add(AdmissionHistory(admission_id=record.id,reference=record.reference,previous_status=record.status,new_status=record.status,admin_id=user.id,reason=f'Email job {row.id} retry queued'))
    row.status='QUEUED';row.available_at=utcnow();row.retry_limit=row.attempts+int(os.getenv('EMAIL_MAX_ATTEMPTS','5'));row.last_error=None;row.delivery_mode=mail_service.config().mode
    db.commit();return {'queued':True}

@router.get('/email-configuration')
def configuration(user=Depends(admin)):
    cfg=mail_service.config()
    required=('BREVO_API_KEY','MAIL_FROM_EMAIL','ADMISSIONS_ADMIN_EMAIL') if cfg.mode=='brevo' else ('SMTP_USERNAME','SMTP_PASSWORD','MAIL_FROM_EMAIL','ADMISSIONS_ADMIN_EMAIL')
    missing=[key for key in required if not os.getenv(key)]
    return {'recipient_policy':mail_service.recipient_policy(),'key_status':mail_service.brevo_key_status() if cfg.mode=='brevo' else None,'mode':cfg.mode,'enabled':cfg.enabled,'smtp_configured':cfg.mode=='smtp' and not missing,'https_configured':cfg.mode=='brevo' and not missing,'missing_settings':missing,'capture_notice':'SENT means accepted by the selected provider, not proven inbox delivery. Capture mode saves locally only. Free hosting may delay processing while asleep.'}

@router.post('/email-provider-check')
def provider_check(user=Depends(admin),db=Depends(get_db)):
    from .security import rate_limit
    rate_limit(db,'email_provider_check',str(user.id),3,60)
    return mail_service.check_brevo_provider()

@router.get('/notifications')
def notifications(user=Depends(admin),db=Depends(get_db)):
    rows=db.scalars(select(AdminNotification).order_by(AdminNotification.id.desc()).limit(100)).all()
    return [{'id':r.id,'kind':r.kind,'title':r.title,'created_at':r.created_at,'read_at':r.read_at,'link':f'/portal/admin/{"admissions?application=" if r.kind=="admission" else "enquiries?inquiry="}{r.record_id}'} for r in rows]

@router.post('/notifications/{notification_id}/read')
def read(notification_id:int,user=Depends(admin),db=Depends(get_db)):
    row=db.get(AdminNotification,notification_id)
    if not row:raise HTTPException(404,'Notification not found')
    if not row.read_at:row.read_at,row.read_by=utcnow(),user.id;db.commit()
    return {'read':True}
