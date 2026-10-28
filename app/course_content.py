"""Editable Nexora course content, with independent publication of institutional policies."""
from html import escape
from urllib.parse import quote

def format_inr(amount):
    whole,fraction=f'{amount:.2f}'.split('.')
    if len(whole)>3:
        head,tail=whole[:-3],whole[-3:]
        groups=[]
        while head:
            groups.insert(0,head[-2:]);head=head[:-2]
        whole=','.join(groups)+','+tail
    return '₹'+whole+('' if fraction=='00' else '.'+fraction)

def fee_presentation(data):
    if not data['fees_approved'] or not data['fee_summary']:return ''
    period=data['fee_period']
    if not data['fee_is_indicative'] and not period:return ''
    period_html='<small>'+escape(period)+'</small>' if period else ''
    return '<div class="tuition-display"><span class="fee-caption">Tuition fees</span><strong>'+escape(data['fee_summary'])+'</strong>'+period_html+'</div>'

def course_data(course,semesters=None,admin=False):
    data={key:getattr(course,key) for key in ('accepts_applications','id','slug','code','name','description','programme_id','introduction','degree_level','learning_areas','practical_opportunities','career_paths','image_path','image_alt','curriculum_verified','eligibility_verified')}
    data['duration']=course.duration or (f'{semesters} semesters' if semesters else None)
    data['curriculum']=course.curriculum if admin or course.curriculum_verified else None
    data['eligibility']=course.eligibility if admin or course.eligibility_verified else None
    data['honours_verified']=course.honours_verified
    data['honours_route']=course.honours_route if admin or course.honours_verified else None
    data['fees_approved']=course.fees_approved
    data['fee_is_indicative']=course.fee_is_indicative
    data['tuition_amount_inr']=str(course.tuition_amount_inr) if course.tuition_amount_inr is not None and (admin or course.fees_approved) else None
    public_label=format_inr(course.tuition_amount_inr) if course.tuition_amount_inr is not None else course.fee_summary
    data['fee_summary']=course.fee_summary if admin else public_label if course.fees_approved else None
    data['fee_period']=course.fee_period if admin or course.fees_approved else None
    if admin:
        data['duration']=course.duration
        for key in ('updated_by','updated_at','fees_approved_by','fees_approved_at'):data[key]=getattr(course,key)
    return data

def render_course(course,semesters=None):
    d=course_data(course,semesters)
    safe=lambda value:escape(str(value or ''),quote=True)
    paragraphs=lambda text:''.join('<p>'+safe(line)+'</p>' for line in str(text or '').split('\n') if line.strip())
    listing=lambda values:'<ul>'+''.join('<li>'+safe(item)+'</li>' for item in (values or []))+'</ul>'
    apply='/admissions?course='+quote(course.slug,safe='')
    image=f'''<figure class="programme-image"><picture><source media="(max-width: 600px)" srcset="{safe(d['image_path'].replace('.webp','-small.webp'))}"><img src="{safe(d['image_path'])}" alt="{safe(d['image_alt'])}" width="1200" height="800" fetchpriority="high"></picture></figure>''' if d['image_path'] else ''
    facts='<div><dt>Level</dt><dd>'+safe(d['degree_level'] or 'Contact admissions')+'</dd></div>'
    facts+='<div><dt>Duration</dt><dd>'+safe(d['duration'] or 'Confirm with admissions')+'</dd></div>'
    if d['honours_route']:facts+='<div><dt>Honours option</dt><dd>'+safe(d['honours_route'])+'</dd></div>'
    fee=fee_presentation(d)
    if fee:facts+='<div><dt>Fees</dt><dd>'+fee+'</dd></div>'
    eligibility=paragraphs(d['eligibility']) if d['eligibility'] else '<p>Contact admissions for confirmed entry requirements, qualifying subjects and application guidance.</p>'
    return f'''<section class="page-heading programme-heading"><div class="container"><h1>{safe(d['code'])} — {safe(d['name'])}</h1></div></section>
<section class="container section programme-lead programme-compact">{image}<div class="programme-summary"><p class="programme-overview">{safe(d['description'])}</p><dl class="programme-facts">{facts}</dl><a class="button" href="{apply}">Apply Now</a></div></section>
<div class="container course-information"><section><h2>Admission eligibility</h2>{eligibility}<a class="text-link" href="/contact">Contact admissions →</a></section><section><h2>Academic learning areas</h2><p class="content-note">Indicative areas of study; not an official semester-wise syllabus.</p>{listing(d['learning_areas'])}</section><section><h2>Career opportunities</h2>{listing(d['career_paths'])}<p class="content-note">Possible pathways depend on skills, experience, further study and employer requirements; employment is not guaranteed.</p></section></div>'''


def render_course_cards(courses,show_fees=False):
    cards=[]
    icon='<svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M3 4h18v13H3zM1 21h22M8 17v4M16 17v4"/></svg>'
    for course in courses:
        safe=lambda v:escape(str(v or ''),quote=True)
        fee=fee_presentation(course) if show_fees else ''
        cards.append('<article class="course-card"><span class="course-icon">'+icon+'</span><div><span class="kicker">'+safe(course['degree_level'])+'</span><h2>'+safe(course['code'])+'</h2><p>'+safe(course['name'])+'</p><p class="duration">'+safe(course['duration'] or 'Confirm with admissions')+'</p>'+fee+'<a class="button small" href="/courses/'+quote(course['slug'],safe='')+'">View Details</a></div></article>')
    return '<div class="course-grid" data-server-rendered="true">'+''.join(cards)+'</div>'
