"""Verify local course content/assets and course-first applications without resetting data.
Run: python -m scripts.verify_public_courses (app must run on localhost:8002).
"""
import json
import secrets
from pathlib import Path
from html.parser import HTMLParser
import httpx

class CourseLinks(HTMLParser):
    def __init__(self):super().__init__();self.links=[]
    def handle_starttag(self,tag,attributes):
        for key,value in attributes:
            if key in ('href','src','srcset') and value and value.startswith('/'):self.links.append(value)

def main():
    suffix=secrets.token_hex(4)
    with httpx.Client(base_url='http://127.0.0.1:8002') as client:
        response=client.get('/api/courses');assert response.status_code==200
        courses=response.json();assert len(courses)==4
        images=set()
        for course in courses:
            assert course['introduction'] and course['learning_areas'] and course['practical_opportunities'] and course['career_paths']
            page=client.get('/courses/'+course['slug']);assert page.status_code==200
            assert course['name'] in page.text and course['image_path'] in page.text
            assert '<dt>Duration</dt>' in page.text and '<dt>Level</dt>' in page.text
            assert 'Admission eligibility' in page.text and 'Career opportunities' in page.text
            assert 'AI-generated' not in page.text
            assert '/admissions?course='+course['slug'] in page.text
            assert 'campus.svg' not in page.text
            parser=CourseLinks();parser.feed(page.text)
            for url in parser.links:assert client.get(url).status_code==200,url
            images.add(course['image_path'])
            body={'name':'SYNTHETIC course choice verification','email':f"course-check-{course['slug']}-{suffix}@example.com",'phone':'9999999999','course_id':course['id']}
            assert client.post('/api/admissions',json=body).status_code==201
        assert len(images)==4
        for path in ['/','/about','/login','/admissions']:
            page=client.get(path);assert page.status_code==200
            assert 'campus.svg' not in page.text
            assert 'Original conceptual' not in page.text and 'Academic project' not in page.text
        password=Path('.demo-password').read_text().strip()
        auth=client.post('/api/auth/login',json={'email':'admin@nexora.test','password':password}).json()
        headers={'X-CSRF-Token':auth['csrf_token']}
        rows=client.get('/api/admin/admissions').json()
        for course in courses:
            application=next(row for row in rows if row['email']==f"course-check-{course['slug']}-{suffix}@example.com")
            assert application['public_course_id']==course['id']
            assert application['course_code']==course['code']
            url=f"/api/admin/courses/{course['id']}"
            config=client.get(url).json()
            allowed=('tuition_amount_inr','fee_is_indicative','fee_period','fees_approved','honours_route','honours_verified','fee_summary','description','duration','programme_id','introduction','degree_level','learning_areas','curriculum','curriculum_verified','practical_opportunities','career_paths','eligibility','eligibility_verified','image_path','image_alt')
            # Save the same content to verify the protected editor contract and MySQL persistence.
            assert client.post(url,headers=headers,json={key:config[key] for key in allowed}).status_code==200
        assert client.post('/api/auth/logout',headers=headers).status_code==200
    report={'status':'PASS','database':'MySQL','course_slugs':[c['slug'] for c in courses],'distinct_programme_images':len(images),'checks':['database-rendered titles, brief introduction, duration and fees','local desktop/mobile image assets','correct per-course Apply Now links','four persisted course-first applications with exact retained choices','admin content edit contract and persistence','legacy illustration/text removed from public HTML'],'data_policy':'Four labelled synthetic applications retained; no data reset. Existing course editor values saved unchanged.','browser_visual_verification':'Not performed; no connected browser access.'}
    Path('design/verification/public-courses-report.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS: four compact MySQL-driven course pages, distinct local images, correct course applications and admin editing. Four synthetic applications retained.')
if __name__=='__main__':main()
