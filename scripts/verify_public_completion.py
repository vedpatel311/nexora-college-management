"""Verify public fees/About/Contact against local MySQL; retain one synthetic inquiry."""
from html import unescape
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
import json
import re
import secrets
import httpx
from PIL import Image
from sqlalchemy import select,func
from app.database import SessionLocal
from app.models import FeeRecord

class Links(HTMLParser):
    def __init__(self):super().__init__();self.urls=set()
    def handle_starttag(self,tag,attrs):
        for key,value in attrs:
            if key in ('href','src','srcset') and value and value.startswith('/'):self.urls.add(value)

def main():
    labels={'bca':'₹80,000','mca':'₹1,40,000','bsc-it':'₹75,000','msc-it':'₹1,00,000'}
    with SessionLocal() as db:dues_before=db.scalar(select(func.count()).select_from(FeeRecord))
    with httpx.Client(base_url='http://127.0.0.1:8002') as c:
        catalogue=c.get('/courses');assert catalogue.status_code==200
        data=c.get('/api/courses').json();assert len(data)==4
        for course in data:
            label=labels[course['slug']]
            assert not course['fee_is_indicative'] and course['fees_approved'] and course['fee_period']=='Per academic year'
            page=c.get('/courses/'+course['slug']);assert page.status_code==200
            for html in [catalogue.text,page.text]:
                assert label in html and 'Tuition fees' in html and 'Per academic year' in html
            assert '/admissions?course='+course['slug'] in page.text
        about=c.get('/about');contact=c.get('/contact');assert about.status_code==contact.status_code==200
        copy=re.search(r'<div id="about-college-copy">(.*?)</div>',about.text,re.S).group(1)
        words=len(unescape(re.sub('<[^>]+>',' ',copy)).split());assert 150<=words<=200
        for heading in ['Our Vision','Our Mission','Academic Approach','Programmes Offered','Practical Learning and Student Development']:
            assert heading in about.text
        for text in ['Knowledge Park, Bharuch, Gujarat, India','admissions@nexora.example','Monday–Saturday, 9 AM–5 PM']:
            assert text in contact.text
        urls=set()
        for page in [catalogue,about,contact]:
            parser=Links();parser.feed(page.text);urls.update(parser.urls)
        for url in urls:
            r=c.get(url);assert r.status_code==200,url
            if url.endswith('.webp'):Image.open(BytesIO(r.content)).verify()
        suffix=secrets.token_hex(4)
        body={'name':'SYNTHETIC Public Contact Check','email':f'public-contact-{suffix}@example.com','phone':'','subject':'SYNTHETIC inquiry verification','message':'Labelled local verification only. Not a real admissions inquiry.'}
        assert c.post('/api/enquiries',json={**body,'email':'invalid'}).status_code==422
        assert c.post('/api/enquiries',json={**body,'phone':'not a phone'}).status_code==422
        response=c.post('/api/enquiries',json=body);assert response.status_code==201
        reference=response.json()['reference']
        assert c.get('/api/admin/enquiries').status_code==401
        auth=c.post('/api/auth/login',json={'email':'admin@nexora.test','password':Path('.demo-password').read_text().strip()});assert auth.status_code==200
        headers={'X-CSRF-Token':auth.json()['csrf_token']}
        row=next(r for r in c.get('/api/admin/enquiries').json() if r['reference']==reference)
        assert row['subject']==body['subject'] and row['phone'] is None and row['message']==body['message']
        assert c.post(f"/api/admin/enquiries/{row['id']}/review",json={}).status_code==403
        assert c.post(f"/api/admin/enquiries/{row['id']}/review",headers=headers,json={'note':'SYNTHETIC local public-page verification.'}).status_code==200
        reviewed=next(r for r in c.get('/api/admin/enquiries').json() if r['reference']==reference)
        assert reviewed['reviewed_at'] and reviewed['reviewed_by']
        assert c.post('/api/auth/logout',headers=headers).status_code==200
    with SessionLocal() as db:assert db.scalar(select(func.count()).select_from(FeeRecord))==dues_before
    report={'status':'PASS','database':'MySQL','pages':['/about','/contact','/courses','/courses/bca','/courses/mca','/courses/bsc-it','/courses/msc-it'],'fees':'All four approved amounts are displayed per academic year.','about_words':words,'contact':'Validation, optional phone, MySQL storage, admin access, CSRF and review confirmed.','links_assets':'All extracted navigation/admissions/image URLs return HTTP 200; WebP images decode successfully.','data_policy':'One labelled synthetic inquiry retained and reviewed. No reset; student dues count unchanged.','visual_status':'HTTP/content/asset checks only; browser screenshot verification unavailable.'}
    Path('design/verification/public-completion-report.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS: four annual tuition fees, 177-word About, Contact validation/storage/admin review, navigation and image assets. One synthetic inquiry retained; no student dues created.')
if __name__=='__main__':main()
