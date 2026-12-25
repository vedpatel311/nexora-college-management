'use strict';
const $=s=>document.querySelector(s);
const esc=value=>String(value??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let csrf='',role='',section='';
async function api(url,options={}){
  const response=await fetch(url,{credentials:'same-origin',...options});
  if(response.status===401){location.replace('/login');throw new Error('Please sign in');}
  let data;try{data=await response.json();}catch{throw new Error('The server could not complete this request.');}
  if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:(data.detail||[]).map(e=>e.msg).join('; ')||'Request failed');
  return data;
}
const post=(url,body)=>api(url,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(body)});
function table(headers,rows){return `<table><thead><tr>${headers.map(h=>`<th scope="col">${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.length?rows.map(row=>`<tr>${row.map(v=>`<td>${v}</td>`).join('')}</tr>`).join(''):`<tr><td class="empty-cell" colspan="${headers.length}">No records match this view.</td></tr>`}</tbody></table>`;}
function recordTable(rows){
  if(!rows.length)return table(['Records'],[]);
  const keys=Object.keys(rows[0]);
  return table(keys.map(k=>k.replaceAll('_',' ')),rows.map(row=>keys.map(k=>esc(typeof row[k]==='boolean'?(row[k]?'Yes':'No'):row[k]))));
}
const adminLinks={dashboard:'Dashboard',admissions:'Admissions',students:'Students',faculty:'Faculty',programmes:'Programmes / Semesters',subjects:'Subjects',assignments:'Faculty Assignments',lectures:'Timetable',attendance:'Attendance Oversight',exams:'Examinations','hall-tickets':'Hall Tickets',assessments:'Assessments',marks:'Review / Publish Results',fees:'Fees Records',notices:'Notices',enquiries:'Contact Enquiries',courses:'Public Course Information',contact:'Contact Configuration','email-outbox':'Email Outbox',notifications:'Notifications','admission-cycles':'Admission Cycles'};
const facultyLinks={dashboard:'Dashboard',subjects:'My Subjects',lectures:'My Timetable',students:'Student Directory',roster:'Student Rosters',attendance:'Attendance Entry',assessments:'Marks Entry',marks:'Submission Status',notices:'Notices'};
function panel(title,content,url){return `<section class="academic-panel"><header class="panel-title"><h2>${esc(title)}</h2></header><div class="panel-table">${content}</div>${url?`<footer><a href="${url}">View All</a></footer>`:''}</section>`;}
function formField(name,label,type='text',options={}){
  const attrs=Object.entries(options).filter(([k])=>!['choices','optional'].includes(k)).map(([k,v])=>`${k}="${esc(v)}"`).join(' ');
  const required=options.optional?'':'required';
  const control=type==='select'?`<select name="${name}" ${required}><option value="">Select ${esc(label.toLowerCase())}</option>${(options.choices||[]).map(([id,text])=>`<option value="${esc(id)}">${esc(text)}</option>`).join('')}</select>`:type==='textarea'?`<textarea name="${name}" ${required} ${attrs}></textarea>`:`<input name="${name}" type="${type}" ${required} ${attrs}>`;
  return `<label>${esc(label)}${control}</label>`;
}
function bindForm(container,fields,button,handler){
  container.innerHTML=`<form class="erp-form">${fields}<button>${esc(button)}</button><p class="form-status" role="status"></p></form>`;
  const form=container.querySelector('form');
  form.addEventListener('submit',async event=>{event.preventDefault();const button=form.querySelector('button');const status=form.querySelector('[role=status]');button.disabled=true;status.textContent='Saving…';try{await handler(Object.fromEntries(new FormData(form)),form);status.textContent='Saved successfully.';}catch(error){status.textContent=error.message;}finally{button.disabled=false;}});
  return form;
}
async function adminData(name){if(name==='courses')return api('/api/courses');if(name==='contact')return api('/api/site-contact').then(data=>Object.entries(data).map(([key,value])=>({key,value})));return api(`/api/admin/records/${name}`);}
async function renderDashboard(){
  const node=$('#staff-dashboard');
  if(role==='admin'){
    const [counts,admissions,notices]=await Promise.all([api('/api/dashboard/admin'),api('/api/admin/admissions'),adminData('notices')]);
    node.innerHTML=`<div class="staff-dashboard-full staff-counts">${[['Programmes',counts.programmes],['Students',counts.students],['Faculty Members',counts.faculty],['Pending Admissions',counts.pending_admissions]].map(([k,v])=>`<div><strong>${v}</strong>${esc(k)}</div>`).join('')}</div>`+
      panel('Recent Admissions',table(['Name','Programme','Date','Status'],admissions.slice(0,8).map(a=>[esc(a.name),esc(a.course_code||a.programme_id),esc(a.created_at.slice(0,10)),esc(a.status)])),'/portal/admin/admissions')+
      panel('Notices',table(['Title','Audience','Published'],notices.slice(0,8).map(n=>[esc(n.title),esc(n.audience),esc(n.published_at.slice(0,10))])),'/portal/admin/notices');
  }else{
    const [subjects,lectures,marks]=await Promise.all([api('/api/faculty/subjects'),api('/api/faculty/lectures'),api('/api/faculty/marks')]);
    const today=new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
    node.innerHTML=panel('My Subjects',table(['Code','Subject','Programme','Semester'],subjects.map(s=>[esc(s.code),esc(s.name),esc(s.programme),esc(s.semester)])),'/portal/faculty/subjects')+
      panel("Today's Lectures",table(['Time','Subject','Room'],lectures.filter(l=>l.date===today).map(l=>[esc(l.start.slice(0,5)+' – '+l.end.slice(0,5)),esc(l.course),esc(l.room)])),'/portal/faculty/lectures')+
      panel('Attendance Entry',table(['Date','Subject','Room'],lectures.slice(-6).map(l=>[esc(l.date),esc(l.course),esc(l.room)])),'/portal/faculty/attendance')+
      panel('Marks Submission Status',table(['Student','Assessment','Score','Status'],marks.slice(0,6).map(m=>[esc(m.enrollment_no),esc(m.assessment),esc(m.score),esc(m.status)])),'/portal/faculty/marks');
  }
}
async function renderAdmissions(){await window.NexoraAdmissions.mount({api,post,esc,table});}
async function adminForm(){
  const f=formField;
  if(section==='hall-tickets'){
    const [students,exams]=await Promise.all([adminData('students'),adminData('exams')]);
    bindForm($('#staff-form'),f('student_id','Student','select',{choices:students.map(s=>[s.id,s.enrollment_no+' — '+s.name])})+f('examination_id','Published examination','select',{choices:exams.filter(e=>e.published).map(e=>[e.id,e.title+' / '+e.exam_date])}),'Authorize Hall Ticket',async body=>{await post('/api/admin/hall-tickets',{student_id:Number(body.student_id),examination_id:Number(body.examination_id)});await refreshTable();});return;
  }
  if(section==='courses'){
    const [courses,programmes]=await Promise.all([api('/api/courses'),adminData('programmes')]);
    const images=[['/assets/images/bca-programming.webp','Programming laboratory'],['/assets/images/mca-development.webp','Software development'],['/assets/images/bsc-it-networking.webp','Networking laboratory'],['/assets/images/msc-it-research.webp','IT research']];
    const fields=f('course_id','Public course','select',{choices:courses.map(c=>[c.id,c.code])})+
      f('accepts_applications','Applications','select',{choices:[['true','Open'],['false','Closed']]})+f('degree_level','Degree level','select',{choices:[['Undergraduate','Undergraduate'],['Postgraduate','Postgraduate']]})+
      f('introduction','Short introduction','textarea',{maxlength:2000})+f('description','Programme overview','textarea',{minlength:10,maxlength:3000})+
      f('duration','Approved Nexora duration (optional)','text',{optional:true,maxlength:80})+
      f('honours_route','Nexora Honours route (optional)','text',{optional:true,maxlength:200})+
      f('honours_verified','Honours approval','select',{choices:[['false','Draft — do not publish'],['true','Approved for Nexora — publish']]})+
      f('tuition_amount_inr','Tuition amount (INR, optional)','number',{optional:true,min:0,step:0.01})+
      f('fee_is_indicative','Fee status','select',{choices:[['true','Indicative — billing period may be unconfirmed'],['false','Finalized — explicit billing period required']]})+
      f('fee_summary','Legacy fee label (optional)','text',{optional:true,maxlength:160})+
      f('fee_period','Explicit fee period (optional)','text',{optional:true,maxlength:80})+
      f('fees_approved','Nexora tuition fee approval','select',{choices:[['false','Unapproved — keep amount unpublished'],['true','Approve fee for publication']]})+
      f('programme_id','Academic programme link (optional)','select',{choices:programmes.map(p=>[p.id,p.name]),optional:true})+
      f('learning_areas','Indicative learning areas — one per line','textarea')+f('practical_opportunities','Possible practical learning/projects — one per line','textarea')+
      f('career_paths','Potential career paths — one per line','textarea')+f('curriculum','Confirmed curriculum/semester subjects (optional)','textarea',{optional:true,maxlength:6000})+
      f('curriculum_verified','Curriculum verification','select',{choices:[['false','Unverified — do not publish'],['true','Verified — publish curriculum']]})+
      f('eligibility','Confirmed eligibility/admission requirements (optional)','textarea',{optional:true,maxlength:6000})+
      f('eligibility_verified','Eligibility verification','select',{choices:[['false','Unverified — do not publish'],['true','Verified — publish requirements']]})+
      f('image_path','Programme image','select',{choices:images})+f('image_alt','Accessible image description','text',{maxlength:255});
    const form=bindForm($('#staff-form'),fields,'Save Course Information',async body=>{
      const courseId=body.course_id;delete body.course_id;
      for(const key of ['learning_areas','practical_opportunities','career_paths'])body[key]=body[key].split('\n').map(s=>s.trim()).filter(Boolean);
      for(const key of ['curriculum_verified','eligibility_verified','honours_verified','fees_approved','fee_is_indicative','accepts_applications'])body[key]=body[key]==='true';
      body.programme_id=body.programme_id?Number(body.programme_id):null;body.duration=body.duration||null;body.tuition_amount_inr=body.tuition_amount_inr||null;body.fee_period=body.fee_period||null;
      await post('/api/admin/courses/'+courseId,body);await refreshTable();
    });
    async function loadCourse(){
      const id=form.elements.course_id.value;if(!id)return;
      try{const data=await api('/api/admin/courses/'+id);if(form.elements.course_id.value!==id)return;
        for(const[key,value]of Object.entries(data))if(form.elements[key])form.elements[key].value=Array.isArray(value)?value.join('\n'):typeof value==='boolean'?String(value):(value??'');
      }catch(error){$('#page-status').textContent=error.message;}
    }
    form.elements.course_id.addEventListener('change',loadCourse);
    if(courses.length){form.elements.course_id.value=courses[0].id;await loadCourse();}
    return;
  }
  if(section==='contact'){
    const data=await api('/api/site-contact');const form=bindForm($('#staff-form'),f('address','Campus address','textarea',{optional:true})+f('phone','Telephone (optional)','text',{optional:true})+f('email','Contact email (placeholder allowed)','email',{optional:true})+f('office_hours','Office hours','text',{optional:true})+f('contact_note','Contact information note','textarea',{optional:true,maxlength:1000}),'Save Contact Details',async body=>{await post('/api/admin/site-contact',body);await refreshTable();});for(const[key,value]of Object.entries(data))if(form.elements[key])form.elements[key].value=value;return;
  }
  const definitions={
    programmes:()=>f('code','Code')+f('name','Programme name')+f('semesters','Number of semesters','number',{min:1,max:20}),
    faculty:()=>f('name','Full name')+f('email','Email','email')+f('password','Initial password — share privately','password',{minlength:12,maxlength:128,autocomplete:'new-password'}),
  };
  let fields='',endpoint=section;
  if(definitions[section])fields=definitions[section]();
  else if(['subjects','assignments','lectures','assessments','fees','exams','notices'].includes(section)){
    const [programmes,subjects,faculty,students]=await Promise.all(['programmes','subjects','faculty','students'].map(adminData));
    const programmeOptions=programmes.map(p=>[p.id,p.name]);const subjectOptions=subjects.map(s=>[s.id,`${s.code} — ${s.name}`]);const facultyOptions=faculty.map(u=>[u.id,u.name]);const studentOptions=students.map(s=>[s.id,`${s.enrollment_no} — ${s.name}`]);
    if(section==='subjects')fields=f('programme_id','Programme','select',{choices:programmeOptions})+f('code','Code')+f('name','Subject name')+f('semester','Semester','number',{min:1});
    if(section==='assignments')fields=f('faculty_id','Faculty','select',{choices:facultyOptions})+f('subject_id','Subject','select',{choices:subjectOptions});
    if(section==='lectures')fields=f('subject_id','Subject','select',{choices:subjectOptions})+f('faculty_id','Assigned faculty','select',{choices:facultyOptions})+f('lecture_date','Date','date')+f('start_time','Start time','time')+f('end_time','End time','time')+f('room','Room')+f('class_type','Class type','select',{choices:[['Theory','Theory'],['Practical','Practical']]});
    if(section==='assessments')fields=f('subject_id','Subject','select',{choices:subjectOptions})+f('title','Assessment name')+f('maximum','Maximum marks','number',{min:0.01,step:0.01})+f('pass_mark','Configured pass mark','number',{min:0,step:0.01});
    if(section==='fees')fields=f('student_id','Student','select',{choices:studentOptions})+f('description','Description')+f('amount','Amount (INR)','number',{min:0,step:0.01})+f('due_date','Due date','date');
    if(section==='exams')fields=f('subject_id','Subject','select',{choices:subjectOptions})+f('title','Exam title')+f('exam_date','Exam date','date')+f('start_time','Start time','time')+f('end_time','End time','time')+f('room','Room')+f('published','Visibility','select',{choices:[['false','Draft'],['true','Published']]});
    if(section==='notices')fields=f('title','Title')+f('body','Message','textarea',{maxlength:6000})+f('audience','Audience','select',{choices:[['all','All'],['student','Students'],['faculty','Faculty']]})+f('programme_id','Programme (optional)','select',{choices:programmeOptions,optional:true})+f('semester','Semester (optional)','number',{min:1,optional:true});
  }
  if(fields)bindForm($('#staff-form'),fields,'Create Record',async body=>{for(const key of ['programme_id','subject_id','faculty_id','student_id','semester','semesters'])if(key in body)body[key]=body[key]?Number(body[key]):null;if('published'in body)body.published=body.published==='true';await post('/api/admin/'+endpoint,body);await refreshTable();});
}
async function refreshTable(){
  const rows=await (section==='enquiries'?api('/api/admin/enquiries'):adminData(section));
  if(section==='enquiries'){
    $('#staff-table').innerHTML=table(['Reference / Date','From','Subject','Message','Review'],rows.map(r=>[esc(r.reference)+'<br>'+esc(r.created_at.slice(0,10)),esc(r.name)+'<br>'+esc(r.email)+(r.phone?'<br>'+esc(r.phone):''),esc(r.subject||'General inquiry'),'<div class="notice-body">'+esc(r.message)+'</div>',r.reviewed_at?'Reviewed<br>'+esc(r.reviewed_at.slice(0,10)):`<button class="erp-button small" data-enquiry="${r.id}">Mark Reviewed</button>`]));
    for(const button of document.querySelectorAll('[data-enquiry]'))button.addEventListener('click',async()=>{button.disabled=true;try{await post(`/api/admin/enquiries/${button.dataset.enquiry}/review`,{});await refreshTable();}catch(error){$('#page-status').textContent=error.message;button.disabled=false;}});
  }else if(section==='marks'){
    $('#staff-table').innerHTML=table(['ID','Enrollment','Assessment','Score','Status','Review'],rows.map(r=>[r.id,esc(r.enrollment_no),esc(r.assessment),esc(r.score)+' / '+esc(r.maximum),esc(r.status),r.status==='submitted'?`<button class="erp-button small" data-publish="${r.id}">Publish Result</button>`:'—']));
    for(const button of document.querySelectorAll('[data-publish]'))button.addEventListener('click',async()=>{try{await post(`/api/admin/marks/${button.dataset.publish}/publish`,{});await refreshTable();}catch(error){$('#page-status').textContent=error.message;}});
  }else if(section==='fees'){
    $('#staff-table').innerHTML=table(['ID','Student ID','Details','Due','Amount','Verification'],rows.map(r=>[r.id,r.student_id,esc(r.description),esc(r.due_date),esc(r.amount),r.verified_at?esc('Verified '+r.verified_at.slice(0,10)):`<button class="erp-button small" data-fee="${r.id}">Verify Payment</button>`]));
    for(const button of document.querySelectorAll('[data-fee]'))button.addEventListener('click',()=>{
      bindForm($('#staff-form'),'<p class="wide-field">Confirm payment only after reviewing transaction evidence or an authorized administrative confirmation.</p>'+formField('note','Evidence / authorized confirmation','textarea',{minlength:10,maxlength:500}),'Confirm Verified Payment',async body=>{await post(`/api/admin/fees/${button.dataset.fee}/verify`,body);await refreshTable();});
    });
  }else if(section==='courses')$('#staff-table').innerHTML=table(['Course','Programme name','Duration','Academic programme'],rows.map(r=>[esc(r.code),esc(r.name),esc(r.duration||'Not configured'),esc(r.programme_id)]));
  else $('#staff-table').innerHTML=recordTable(rows);
  if(rows.length){const search=document.createElement('input');search.type='search';search.className='table-filter';search.placeholder='Filter displayed records';search.setAttribute('aria-label','Filter displayed records');search.addEventListener('input',()=>{for(const row of $('#staff-table').querySelectorAll('tbody tr'))row.hidden=!row.textContent.toLowerCase().includes(search.value.toLowerCase());});$('#staff-table').prepend(search);}
}
async function facultySection(){
  if(['subjects','lectures','notices','marks'].includes(section)){
    const rows=await api('/api/faculty/'+section);
    $('#staff-table').innerHTML=recordTable(rows);
    if(section==='marks'){
      $('#staff-table').innerHTML=table(['Student','Assessment','Score','Status','Submit'],rows.map(m=>[esc(m.enrollment_no),esc(m.assessment),esc(m.score)+' / '+esc(m.maximum),esc(m.status),m.status==='draft'?`<button class="erp-button small" data-mark="${m.id}">Submit for Review</button>`:'—']));
      for(const button of document.querySelectorAll('[data-mark]'))button.addEventListener('click',async()=>{try{await post(`/api/faculty/marks/${button.dataset.mark}/submit`,{});await facultySection();}catch(error){$('#page-status').textContent=error.message;}});
    }
    return;
  }
  if(section==='roster'){
    const subjects=await api('/api/faculty/subjects');
    bindForm($('#staff-form'),formField('subject_id','Assigned subject','select',{choices:subjects.map(s=>[s.id,`${s.code} — ${s.name}`])}),'Load Roster',async body=>{$('#staff-table').innerHTML=recordTable(await api(`/api/faculty/subjects/${body.subject_id}/roster`));});
  }
  if(section==='attendance'){
    const lectures=await api('/api/faculty/lectures');
    const form=bindForm($('#staff-form'),formField('lecture_id','Lecture','select',{choices:lectures.map(l=>[l.id,`${l.date} ${l.start.slice(0,5)} — ${l.course}`])})+'<div class="roster-attendance" id="roster-entry"></div>','Save Attendance',async(body)=>{
      const entries=[...form.querySelectorAll('[data-student]')].map(field=>({student_id:Number(field.dataset.student),present:form.querySelector(`input[name="present-${field.dataset.student}"]:checked`)?.value==='true'}));
      if(!entries.length)throw new Error('Choose a lecture and load its roster.');
      await post(`/api/faculty/lectures/${body.lecture_id}/attendance`,{entries});
    });
    form.elements.lecture_id.addEventListener('change',async()=>{
      try{const lecture=lectures.find(l=>l.id===Number(form.elements.lecture_id.value));if(!lecture){$('#roster-entry').innerHTML='';return;}const students=await api(`/api/faculty/subjects/${lecture.subject_id}/roster`);$('#roster-entry').innerHTML=students.map(s=>`<fieldset data-student="${s.id}"><legend>${esc(s.enrollment_no)} — ${esc(s.name)}</legend><label><input type="radio" name="present-${s.id}" value="true" required>Present</label><label><input type="radio" name="present-${s.id}" value="false" required>Absent</label></fieldset>`).join('')||'<p>No students match this class roster.</p>';}catch(error){$('#page-status').textContent=error.message;}
    });
  }
  if(section==='assessments'){
    const assessments=await api('/api/faculty/assessments');
    const form=bindForm($('#staff-form'),formField('assessment_id','Assessment','select',{choices:assessments.map(a=>[a.id,`${a.course} — ${a.title} (max ${a.maximum})`])})+formField('student_id','Student','select',{choices:[]})+formField('score','Marks','number',{min:0,step:0.01}),'Save Draft Mark',async body=>{await post(`/api/faculty/assessments/${body.assessment_id}/marks`,{student_id:Number(body.student_id),score:body.score});$('#staff-table').innerHTML='<p>Draft saved. Open Submission Status to submit for administrative review.</p>';});
    form.elements.assessment_id.addEventListener('change',async()=>{try{const a=assessments.find(a=>a.id===Number(form.elements.assessment_id.value));form.elements.student_id.innerHTML='<option value="">Select student</option>';if(!a)return;form.elements.score.max=a.maximum;for(const s of await api(`/api/faculty/subjects/${a.subject_id}/roster`))form.elements.student_id.add(new Option(`${s.enrollment_no} — ${s.name}`,s.id));}catch(error){$('#page-status').textContent=error.message;}});
  }
}
async function load(){
  try{
    const user=await api('/api/auth/me');role=user.role;if(role==='student'){location.replace('/portal/student');return;}
    csrf=user.csrf_token;document.querySelector('.erp-logo').href='/portal/'+role;const expected=location.pathname.split('/')[2];if(role!==expected){location.replace('/portal/'+role);return;}section=location.pathname.split('/')[3]||'dashboard';
    $('#account-name').textContent=user.name;const links=role==='admin'?adminLinks:facultyLinks;if(!links[section])throw new Error('Page not found.');
    const nav=$('#staff-navigation');nav.innerHTML=Object.entries(links).map(([key,label])=>`<a href="/portal/${role}${key==='dashboard'?'':'/'+key}" ${section===key?'aria-current="page"':''}>${esc(label)}</a>`).join('');nav.hidden=innerWidth<900;
    matchMedia('(min-width:900px)').addEventListener('change',event=>{nav.hidden=!event.matches;$('#nav-toggle').setAttribute('aria-expanded',String(!nav.hidden));});
    $('#nav-toggle').setAttribute('aria-controls','staff-navigation');$('#nav-toggle').setAttribute('aria-expanded',String(!nav.hidden));$('#nav-toggle').addEventListener('click',()=>{nav.hidden=!nav.hidden;$('#nav-toggle').setAttribute('aria-expanded',String(!nav.hidden));});
    document.addEventListener('keydown',event=>{if(event.key==='Escape'){nav.hidden=true;$('#nav-toggle').setAttribute('aria-expanded','false');$('#nav-toggle').focus();}});
    $('#logout').addEventListener('click',async()=>{try{await post('/api/auth/logout',{});location.replace('/login');}catch(error){$('#page-status').textContent=error.message;}});
    const title=section==='dashboard'?(role==='admin'?'Admin Dashboard':'Faculty Dashboard'):links[section];$('#page-title').textContent=title;document.title=title+' | Nexora';
    if(section==='dashboard')await renderDashboard();else{
      $('#staff-dashboard').hidden=true;$('#staff-panel').hidden=false;$('#staff-title').textContent=title;
      if(role==='faculty'&&section==='students')await window.NexoraStudents.mountFaculty({api,post,esc,table});else if(role==='faculty')await facultySection();else if(section==='students')await window.NexoraStudents.mountAdmin({api,post,esc,table});else if(section==='admissions')await renderAdmissions();else if(section==='enquiries')await window.NexoraAdmissions.mount({api,post,esc,table},'enquiries');else if(['email-outbox','notifications','admission-cycles'].includes(section))await window.NexoraAdmissionTools.mount({api,post,esc,table,bindForm,formField},section);else{await adminForm();await refreshTable();}
    }
  }catch(error){$('#page-status').textContent=error.message;}
}
load();
