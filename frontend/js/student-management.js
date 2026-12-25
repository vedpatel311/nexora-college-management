/* Student management shares the existing ERP shell and authenticated API helper. */
(()=>{
'use strict';
const labels={first_name:'First name',middle_name:'Middle name',last_name:'Last name',date_of_birth:'Date of birth',gender:'Gender',phone:'Phone',address:'Address',city:'City',state:'State',postal_code:'Postal code',emergency_contact_name:'Emergency contact name',emergency_contact_number:'Emergency contact number',academic_year:'Academic year',batch:'Admission batch',roll_number:'Roll number',section:'Section',admission_date:'Admission date',expected_graduation_year:'Expected graduation year'};
const contacts=['phone','address','city','state','postal_code','emergency_contact_name','emergency_contact_number'];
const lengths={name:120,first_name:60,middle_name:60,last_name:60,gender:50,phone:30,address:500,city:80,state:80,postal_code:20,emergency_contact_name:120,emergency_contact_number:30,academic_year:9,batch:40,roll_number:40,section:40};
const textState=v=>String(v||'').replaceAll('_',' ');
const fieldType=k=>k.includes('date')||k==='date_of_birth'?'date':k==='expected_graduation_year'?'number':k.includes('phone')||k==='emergency_contact_number'?'tel':'text';
function field(esc,key,value,label=labels[key],options={}){
  const attrs=`${options.required?'required ':''}${options.minlength?`minlength="${options.minlength}" `:''}${lengths[key]?`maxlength="${lengths[key]}" `:''}`;
  const control=key==='address'||key==='reason'?`<textarea name="${key}" ${key==='reason'?'minlength="5" maxlength="500" required':''} ${attrs}>${esc(value??'')}</textarea>`:`<input name="${key}" type="${fieldType(key)}" value="${esc(value??'')}" ${attrs}${key==='expected_graduation_year'?' min="1900" max="2300"':''}>`;
  return `<label>${esc(label)}${control}</label>`;
}
const reason=esc=>field(esc,'reason','','Reason for this change (exclude private medical or document details)');
function options(esc,items,value,optional=true){return (optional?'<option value="">Not assigned</option>':'<option value="">Select</option>')+items.map(([id,label])=>`<option value="${esc(id)}" ${String(id)===String(value)?'selected':''}>${esc(label)}</option>`).join('');}
const message=()=>'<p class="form-status" role="status" aria-live="polite"></p>';
function bind(form,handler){
  form.addEventListener('submit',async event=>{
    event.preventDefault();const button=form.querySelector('button[type=submit]'),status=form.querySelector('[role=status]');
    if(button.disabled)return;button.disabled=true;status.textContent='Saving…';
    try{await handler(Object.fromEntries(new FormData(form)));status.textContent='Saved successfully.';}catch(error){status.textContent=error.message;}finally{button.disabled=false;}
  });
}
function facts(esc,p,faculty=false){
  const dl=entries=>'<dl class="profile-list student-facts">'+entries.map(([key,value])=>`<dt>${esc(key)}</dt><dd>${esc(value??'Not recorded')}</dd>`).join('')+'</dl>';
  const core=[['Full name',p.name],['Enrollment number / Student ID',p.enrollment_no],['Programme',p.programme],['Semester',p.semester],['Enrollment status',textState(p.enrollment_status)]];
  const academic=['academic_year','batch','section','roll_number'].map(k=>[labels[k],p[k]]);
  if(faculty)return dl([...core,...academic]);
  core.push(['Registered email',p.email],['Account status',textState(p.account_status)],['Document verification',textState(p.document_status)],['Admission status',p.admission?.status||'Not linked']);
  const personal=['first_name','middle_name','last_name','date_of_birth','gender',...contacts].map(k=>[labels[k],p[k]]);
  return dl(core)+`<details><summary>Academic details</summary>${dl([...academic,...['admission_date','expected_graduation_year'].map(k=>[labels[k],p[k]]),['Admission reference',p.admission?.reference]])}</details><details><summary>Personal and contact details</summary>${dl(personal)}</details><details><summary>Record dates</summary>${dl([['Record created',p.created_at],['Last updated',p.updated_at]])}</details>`;
}
function progress(esc,p){return `<div class="profile-completion"><label>Contact profile complete: ${p.profile_completeness}%<progress max="100" value="${p.profile_completeness}">${p.profile_completeness}%</progress></label>${p.completion_missing.length?`<p>Missing: ${esc(p.completion_missing.map(k=>labels[k]).join(', '))}</p>`:''}</div>`;}

async function mountDirectory({api,post,esc,table},faculty=false){
  const forms=document.querySelector('#staff-form'),target=document.querySelector('#staff-table');
  const prefix=faculty?'/api/faculty/students':'/api/admin/students';
  const configuration=faculty?{programmes:await api('/api/programmes'),statuses:{}}:await api(prefix+'/options');
  let page=1,lastList=0,selected=null,profileTicket=0;
  const params=new URLSearchParams(location.search);
  forms.innerHTML=(faculty?'':'<div id="student-statistics" class="student-statistics" aria-label="Student statistics"></div>')+`<form class="erp-form student-filters" id="student-filter"><label>Search ${faculty?'name, enrollment or roll':'name, enrollment, email or roll'}<input type="search" name="q" maxlength="120" value="${esc(params.get('q')||'')}"></label><label>Programme<select name="programme_id">${options(esc,configuration.programmes.map(p=>[p.id,p.name]),params.get('programme_id'))}</select></label><label>Semester<input name="semester" type="number" min="1" max="100" value="${esc(params.get('semester')||'')}"></label><label>Admission batch<input name="batch" maxlength="40" value="${esc(params.get('batch')||'')}"></label><label>Enrollment status<select name="status">${options(esc,['pending','active','on_hold','graduated','withdrawn'].map(s=>[s,textState(s)]),params.get('status'))}</select></label><label>Sort by<select name="sort">${options(esc,['enrollment_no','name','roll_number','semester','batch','created_at'].map(s=>[s,textState(s)]),params.get('sort')||'enrollment_no',false)}</select></label><label>Order<select name="direction"><option value="asc">Ascending</option><option value="desc">Descending</option></select></label><label>Rows per page<select name="per_page"><option>25</option><option>50</option><option>100</option></select></label><div class="inline-actions"><button type="submit" class="erp-button">Apply filters</button><button type="button" class="erp-button secondary" id="clear-student-filter">Clear</button>${faculty?'':'<button type="button" class="erp-button secondary" id="student-export">Export filtered CSV</button>'}</div><p id="student-directory-status" role="status"></p></form>`;
  const filter=forms.querySelector('form'),status=forms.querySelector('#student-directory-status');
  filter.elements.programme_id.options[0].textContent='All programmes';filter.elements.status.options[0].textContent='All statuses';
  if(params.get('direction')==='desc')filter.elements.direction.value='desc';
  const getQuery=()=>new URLSearchParams([...new FormData(filter)].filter(([,value])=>value!==''));
  async function refreshStatistics(){
    if(faculty)return;
    const data=await api(prefix+'/statistics');
    forms.querySelector('#student-statistics').innerHTML=[['Total',data.total],['Active',data.active],['Documents pending review',data.pending_documents],['Inactive / graduated',data.inactive_or_graduated],...data.by_course.map(v=>[v.key,v.count]),...data.by_semester.map(v=>['Semester '+v.key,v.count])].map(([label,value])=>`<span><strong>${value}</strong> ${esc(label)}</span>`).join('');
  }
  async function loadList(){
    const ticket=++lastList;status.textContent='Loading students…';const query=getQuery();query.set('page',page);
    try{
      const data=await api(prefix+'?'+query);if(ticket!==lastList)return;
      status.textContent=`${data.total} student record${data.total===1?'':'s'}.`;
      target.innerHTML=table(['Enrollment','Student',...(faculty?[]:['Email']), 'Programme / Semester','Batch / Roll','Enrollment status',...(faculty?[]:['Documents / Account']),'Profile'],data.items.map(r=>[esc(r.enrollment_no),esc(r.name),...(faculty?[]:[esc(r.email)]),esc(r.programme)+'<br>Semester '+r.semester,esc(r.batch??'Not assigned')+' / '+esc(r.roll_number??'Not assigned'),esc(textState(r.enrollment_status)),...(faculty?[]:[esc(textState(r.document_status))+' / '+esc(textState(r.account_status))]),`<button type="button" class="erp-button small" data-student="${r.id}">Open profile</button>`]));
      target.insertAdjacentHTML('beforeend',`<div class="erp-pagination"><button type="button" class="erp-button" id="students-prev" ${page<=1?'disabled':''}>Previous</button><span>Page ${page} of ${Math.max(1,Math.ceil(data.total/data.per_page))}</span><button type="button" class="erp-button" id="students-next" ${page*data.per_page>=data.total?'disabled':''}>Next</button></div>`);
      target.querySelector('#students-prev').onclick=()=>{page--;loadList();};target.querySelector('#students-next').onclick=()=>{page++;loadList();};
      for(const button of target.querySelectorAll('[data-student]'))button.onclick=()=>show(Number(button.dataset.student));
    }catch(error){if(ticket===lastList){status.textContent=error.message;target.innerHTML='<p class="error-cell">Unable to load students. Apply filters to retry.</p>';}}
  }
  filter.addEventListener('submit',event=>{event.preventDefault();page=1;loadList();});
  forms.querySelector('#clear-student-filter').onclick=()=>{filter.reset();filter.elements.q.value='';filter.elements.programme_id.value='';filter.elements.semester.value='';filter.elements.batch.value='';filter.elements.status.value='';page=1;loadList();};
  if(!faculty)forms.querySelector('#student-export').onclick=async event=>{
    const button=event.currentTarget;button.disabled=true;
    try{const response=await fetch(prefix+'/export?'+getQuery(),{credentials:'same-origin'});
      if(!response.ok){const body=await response.json();throw new Error(typeof body.detail==='string'?body.detail:'Export failed');}
      const url=URL.createObjectURL(await response.blob()),anchor=document.createElement('a');anchor.href=url;anchor.download='nexora-students.csv';document.body.append(anchor);anchor.click();anchor.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);status.textContent='CSV downloaded.';
    }catch(error){status.textContent=error.message;}finally{button.disabled=false;}
  };
  const dialog=document.createElement('dialog');dialog.className='erp-detail-dialog student-detail';dialog.setAttribute('aria-label','Student profile');document.body.append(dialog);
  dialog.addEventListener('close',()=>{selected=null;profileTicket++;});
  async function show(id){
    const ticket=++profileTicket;selected=id;
    dialog.innerHTML='<p role="status">Loading profile…</p><button type="button" class="erp-button" id="close-student">Close</button>';dialog.querySelector('button').onclick=()=>dialog.close();if(!dialog.open)dialog.showModal();
    try{
      const p=await api(prefix+'/'+id);if(ticket!==profileTicket||selected!==id)return;
      dialog.innerHTML=`<div class="erp-dialog-heading"><h2>${esc(p.enrollment_no)} — ${esc(p.name)}</h2><button type="button" class="erp-button" id="close-student">Close</button></div><p id="student-save-status" role="status"></p>${faculty?'':progress(esc,p)}${facts(esc,p,faculty)}`;
      dialog.querySelector('#close-student').onclick=()=>dialog.close();
      if(faculty)return;
      if(p.admission)dialog.insertAdjacentHTML('beforeend',`<p><a href="/portal/admin/admissions?application=${p.admission.id}">Admission ${esc(p.admission.reference)}</a> · ${esc(p.admission.status)}</p>`);
      const profileKeys=['name','first_name','middle_name','last_name','date_of_birth','gender',...contacts];
      dialog.insertAdjacentHTML('beforeend',`<details><summary>Edit personal and contact information</summary><p>Registered email and enrollment number are protected account identifiers.</p><form class="erp-form" id="edit-student-profile">${profileKeys.map(k=>field(esc,k,p[k],k==='name'?'Full name':labels[k],{required:k==='name'})).join('')}${reason(esc)}<button type="submit" class="erp-button">Save profile correction</button>${message()}</form></details>`);
      async function save(endpoint,body){
        await post(prefix+'/'+id+'/'+endpoint,{...body,expected_version:p.version});
        if(selected!==id)return;await show(id);await Promise.all([loadList(),refreshStatistics()]);
        if(selected===id)dialog.querySelector('#student-save-status').textContent='Saved successfully.';
      }
      bind(dialog.querySelector('#edit-student-profile'),body=>{if(body.first_name&&body.last_name)delete body.name;return save('profile',body);});
      dialog.insertAdjacentHTML('beforeend',`<details><summary>Academic enrollment correction</summary><p>Corrections change the current academic scope. Original admission and result history is retained.</p><form class="erp-form" id="edit-student-enrollment"><label>Programme<select name="programme_id" required>${options(esc,configuration.programmes.map(x=>[x.id,x.name]),p.programme_id,false)}</select></label><label>Semester<select name="semester" required>${options(esc,p.allowed_semesters.map(s=>[s,'Semester '+s]),p.semester,false)}</select></label>${['academic_year','batch','roll_number','section','admission_date','expected_graduation_year'].map(k=>field(esc,k,p[k])).join('')}${reason(esc)}<button type="submit" class="erp-button">Save enrollment correction</button>${message()}</form></details>`);
      const academic=dialog.querySelector('#edit-student-enrollment');academic.elements.programme_id.onchange=()=>{const programme=configuration.programmes.find(x=>x.id===Number(academic.elements.programme_id.value));academic.elements.semester.innerHTML=options(esc,Array.from({length:programme?.semesters||0},(_,i)=>[i+1,'Semester '+(i+1)]),'',false);};
      bind(academic,body=>save('enrollment',{...body,programme_id:Number(body.programme_id),semester:Number(body.semester),expected_graduation_year:body.expected_graduation_year?Number(body.expected_graduation_year):null}));
      const next=configuration.statuses[p.enrollment_status]||[];
      dialog.insertAdjacentHTML('beforeend',`<details><summary>Enrollment status</summary><form class="erp-form" id="edit-student-status"><label>New enrollment status<select name="status" required>${options(esc,next.map(s=>[s,textState(s)]),'',false)}</select></label>${reason(esc)}<label class="student-confirm"><input type="checkbox" name="confirm" required> I confirm this enrollment status change.</label><button type="submit" class="erp-button" ${next.length?'':'disabled'}>Confirm status change</button>${message()}</form>${next.length?'':'<p>No transition is available from this terminal state. Re-enrollment requires separate administrative review.</p>'}</details><details><summary>Document verification</summary><form class="erp-form" id="edit-student-documents"><label>Verification status<select name="status" required>${options(esc,['pending','needs_review','verified'].map(s=>[s,textState(s)]),p.document_status,false)}</select></label>${reason(esc)}<button type="submit" class="erp-button">Save verification</button>${message()}</form></details>`);
      bind(dialog.querySelector('#edit-student-status'),body=>save('status',{...body,confirm:body.confirm==='on'}));bind(dialog.querySelector('#edit-student-documents'),body=>save('documents',body));
      if(p.admission?.status==='approved'){
        dialog.insertAdjacentHTML('beforeend',`<details><summary>Fill missing admission details</summary><p>Only missing phone, admission date and batch are copied from this linked admission. Existing values are preserved.</p><form id="reconcile-student" class="erp-form">${reason(esc)}<button type="submit" class="erp-button">Fill missing details</button>${message()}</form></details>`);
        bind(dialog.querySelector('#reconcile-student'),body=>save('reconcile',body));
      }
      dialog.insertAdjacentHTML('beforeend','<section><h3>Student record audit</h3><div id="student-history" role="status">Loading audit…</div></section><section><h3>Admission history</h3><div id="student-admission-history" role="status">Loading admission history…</div></section>');
      async function loadHistory(historyPage=1){
        try{const data=await api(prefix+'/'+id+'/history?page='+historyPage);if(selected!==id||ticket!==profileTicket)return;
          const area=dialog.querySelector('#student-history');area.innerHTML=table(['Action','Fields','Actor','Timestamp','Reason'],data.items.map(h=>[esc(textState(h.action)),esc(h.changed_fields.join(', ')),h.actor_id,esc(h.created_at),esc(h.reason)]))+`<div class="erp-pagination"><button type="button" class="erp-button small" id="history-prev" ${historyPage<=1?'disabled':''}>Previous audit</button><span>Page ${historyPage}</span><button type="button" class="erp-button small" id="history-next" ${historyPage*data.per_page>=data.total?'disabled':''}>Next audit</button></div>`;
          area.querySelector('#history-prev').onclick=()=>loadHistory(historyPage-1);area.querySelector('#history-next').onclick=()=>loadHistory(historyPage+1);
        }catch(error){if(selected===id&&ticket===profileTicket)dialog.querySelector('#student-history').textContent=error.message;}
      }
      await loadHistory();
      try{const history=await api(prefix+'/'+id+'/admission-history');if(selected===id&&ticket===profileTicket)dialog.querySelector('#student-admission-history').innerHTML=table(['From','To','Actor','Timestamp','Reason'],history.items.map(h=>[esc(h.from),esc(h.to),esc(h.actor_id),esc(h.created_at),esc(h.reason)]));}
      catch(error){if(selected===id&&ticket===profileTicket)dialog.querySelector('#student-admission-history').textContent=error.message;}
    }catch(error){if(selected===id){dialog.innerHTML=`<p role="alert">${esc(error.message)}</p><button type="button" class="erp-button">Close</button>`;dialog.querySelector('button').onclick=()=>dialog.close();}}
  }
  if(!faculty){
    forms.insertAdjacentHTML('beforeend','<details id="legacy-students"><summary>Review unlinked legacy admissions</summary><p>This links only an existing registered student account to an approved admission. No password, activation email or duplicate account is created.</p><button type="button" id="load-legacy" class="erp-button secondary">Load legacy admissions</button><div id="legacy-list" role="status"></div></details>');
    async function loadLegacy(legacyPage=1){
      const area=forms.querySelector('#legacy-list');area.textContent='Loading…';
      try{const data=await api('/api/admin/student-reconciliation?page='+legacyPage);area.innerHTML=table(['Admission','Applicant','Account / Profile','Action'],data.items.map(a=>[esc(a.reference),esc(a.name),esc(a.account_status||'No registered student account'),a.can_link?`<button type="button" class="erp-button small" data-link-admission="${a.id}" data-version="${a.version}">Review link</button>`:'Review account, programme and cycle first']));
        area.insertAdjacentHTML('beforeend',`<div class="erp-pagination"><button type="button" id="legacy-prev" class="erp-button small" ${legacyPage<=1?'disabled':''}>Previous</button><span>Page ${legacyPage}</span><button type="button" id="legacy-next" class="erp-button small" ${legacyPage*25>=data.total?'disabled':''}>Next</button></div>`);area.querySelector('#legacy-prev').onclick=()=>loadLegacy(legacyPage-1);area.querySelector('#legacy-next').onclick=()=>loadLegacy(legacyPage+1);
        for(const button of area.querySelectorAll('[data-link-admission]'))button.onclick=()=>{
          const id=Number(button.dataset.linkAdmission),record=data.items.find(a=>a.id===id);
          const review=document.createElement('dialog');review.className='erp-detail-dialog';review.setAttribute('aria-label','Review legacy admission link');review.innerHTML=`<h2>Link ${esc(record.reference)}</h2><p>${esc(record.name)} · Existing profile: ${esc(record.enrollment_no||'Create from registered student account')}</p><form class="erp-form">${reason(esc)}<button type="submit" class="erp-button">Confirm reviewed link</button>${message()}</form><button type="button" class="erp-button secondary" id="close-legacy">Cancel</button>`;document.body.append(review);review.querySelector('#close-legacy').onclick=()=>review.close();review.addEventListener('close',()=>review.remove());
          bind(review.querySelector('form'),async body=>{await post('/api/admin/admissions/'+id+'/reconcile-student',{...body,expected_version:Number(button.dataset.version)});review.close();await Promise.all([loadLegacy(legacyPage),loadList(),refreshStatistics()]);});review.showModal();
        }
      }catch(error){area.textContent=error.message;}
    }
    forms.querySelector('#load-legacy').onclick=()=>loadLegacy();
  }
  await Promise.all([loadList(),refreshStatistics()]);
  const initial=params.get('student');if(initial&&/^\d+$/.test(initial))await show(Number(initial));
}

async function mountSelf({api,esc,csrf},container){
  let profile=await api('/api/student/profile');
  function draw(){
    container.innerHTML=progress(esc,profile)+facts(esc,profile)+`<h3>Edit contact information</h3><p>To correct your name, registered email or academic information, contact the college office.</p><form id="self-contact" class="erp-form">${contacts.map(k=>field(esc,k,profile[k])).join('')}<button type="submit" class="erp-button">Save contact information</button>${message()}</form>`;
    bind(container.querySelector('#self-contact'),async body=>{profile=await api('/api/student/profile/contact',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify({...body,expected_version:profile.version})});draw();container.querySelector('[role=status]').textContent='Contact information saved.';});
  }
  draw();
}
window.NexoraStudents={mountAdmin:helpers=>mountDirectory(helpers,false),mountFaculty:helpers=>mountDirectory(helpers,true),mountSelf};
})();
