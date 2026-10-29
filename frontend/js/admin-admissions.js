/* Admissions/inquiries use server-side filters, pagination and authorized detail views. */
window.NexoraAdmissions={
async mount({api,post,esc,table},kind='admissions'){
  const applications=kind==='admissions',root=document.querySelector('#staff-form'),output=document.querySelector('#staff-table');
  const [courses,cycles]=applications?await Promise.all([api('/api/courses'),api('/api/admin/admission-cycles')]):[[],[]];
  let page=1;const perPage=20;
  root.innerHTML=`<div id="admission-counts" class="staff-counts"></div><form id="admission-filters" class="erp-form"><label>Search<input name="q" type="search" placeholder="${applications?'Name, email, reference or Student ID':'Name, email, reference or subject'}" maxlength="120"></label><label>Status<select name="status"><option value="">All statuses</option>${(applications?['pending','approved','rejected']:['open','in_progress','resolved']).map(v=>`<option value="${v}">${v.replace('_',' ').toUpperCase()}</option>`).join('')}</select></label>${applications?`<label>Programme<select name="course_id"><option value="">All programmes</option>${courses.map(c=>`<option value="${c.id}">${esc(c.code)}</option>`).join('')}</select></label><label>Cycle<select name="cycle_id"><option value="">All cycles</option>${cycles.map(c=>`<option value="${c.id}">${esc(c.name)}</option>`).join('')}</select></label>`:''}<label>From date<input name="from_date" type="date"></label><label>To date<input name="to_date" type="date"></label><button>Apply Filters</button></form>`;
  const filters=root.querySelector('form');
  const dialog=document.createElement('dialog');dialog.className='erp-detail-dialog';dialog.setAttribute('aria-label',applications?'Application details':'Inquiry details');document.body.append(dialog);
  function time(value){return value?esc(new Date(value.endsWith('Z')?value:value+'Z').toLocaleString('en-IN')):'—';}
  function emailTable(rows){return table(['Email','State','Attempts','Mode','Action'],rows.map(m=>[esc(m.template),esc(m.status),m.attempts,esc(m.delivery_mode||'—'),m.status==='FAILED'?`<button class="erp-button small" data-email-retry="${m.id}">Retry</button>`:'—']));}
  async function show(id){
    try{
      const data=await api(`/api/admin/${applications?'admissions':'enquiries'}/${id}`);
      dialog.innerHTML=`<div class="erp-dialog-heading"><h2>${esc(data.reference)}</h2><button class="erp-button small" id="close-record">Close</button></div><div class="record-facts">${[['Name',data.name],['Email',data.email],['Mobile',data.phone],['Programme',data.programme],['Cycle',data.cycle],['Status',data.status],['Student ID',data.student_number],['Account',data.account_status],['Subject',data.subject]].filter(([,v])=>v!==undefined&&v!==null).map(([k,v])=>`<p><strong>${esc(k)}:</strong> ${esc(v)}</p>`).join('')}</div>${!applications?'<div class="notice-body">'+esc(data.message)+'</div>':''}<div id="record-actions"></div><p id="record-message" role="status"></p><h3>History</h3>${applications?table(['From','To','Admin','When','Internal reason'],data.history.map(h=>[esc(h.previous_status),esc(h.new_status),esc(h.admin_id),time(h.created_at),esc(h.reason)])):table(['From','To','Admin','When','Internal note'],data.history.map(h=>[esc(h.previous_status),esc(h.new_status),esc(h.admin_id),time(h.created_at),esc(h.note)]))}<h3>Email notifications</h3>${emailTable(data.emails)}<p class="table-note">SENT means accepted by the provider, not proven inbox delivery. Capture mode saves locally only. Free hosting can delay processing while asleep.</p>`;
      dialog.querySelector('#close-record').addEventListener('click',()=>dialog.close());
      const actions=dialog.querySelector('#record-actions');
      if(applications&&data.status==='pending'){
        actions.innerHTML='<label>Internal decision note (optional)<textarea id="decision-note" maxlength="1000"></textarea></label><label>Message to applicant on rejection (optional)<textarea id="applicant-message" maxlength="1000"></textarea></label><div class="inline-actions"><button class="erp-button" data-decision="approved">Approve &amp; Enroll</button><button class="erp-button secondary" data-decision="rejected">Reject</button></div>';
        for(const button of actions.querySelectorAll('[data-decision]'))button.addEventListener('click',async()=>{
          const decision=button.dataset.decision;
          if(!confirm(decision==='approved'?'Approve this application and create its Student ID, enrollment and activation email?':'Reject this application? The applicant will receive an update email.'))return;
          for(const b of actions.querySelectorAll('button'))b.disabled=true;
          try{await post(`/api/admin/admissions/${id}/review`,{decision,note:dialog.querySelector('#decision-note').value,applicant_message:decision==='rejected'?dialog.querySelector('#applicant-message').value||null:null});await load();await show(id);}
          catch(error){dialog.querySelector('#record-message').textContent=error.message;for(const b of actions.querySelectorAll('button'))b.disabled=false;}
        });
      }else if(applications&&data.status==='approved'){
        if(!data.student_number)actions.innerHTML='<button class="erp-button" id="legacy-enrollment">Create Secure Enrollment</button>';
        if(data.account_status==='PENDING_ACTIVATION')actions.innerHTML='<button class="erp-button" id="resend-activation">Resend Activation</button><p class="table-note">Resends have a five-minute cooldown and invalidate earlier activation links.</p>';
        const resend=actions.querySelector('#resend-activation'),legacy=actions.querySelector('#legacy-enrollment');
        for(const [button,endpoint]of [[resend,'resend-activation'],[legacy,'enroll']])if(button)button.addEventListener('click',async()=>{button.disabled=true;try{await post(`/api/admin/admissions/${id}/${endpoint}`,{});await show(id);await load();}catch(error){dialog.querySelector('#record-message').textContent=error.message;button.disabled=false;}});
      }else if(!applications){
        actions.innerHTML=`<form id="inquiry-status" class="erp-form"><label>Status<select name="status">${['open','in_progress','resolved'].map(s=>`<option value="${s}" ${s===data.status?'selected':''}>${s.replace('_',' ').toUpperCase()}</option>`).join('')}</select></label><label>Internal note (optional)<textarea name="note" maxlength="1000"></textarea></label><button class="erp-button">Update Inquiry</button></form>`;
        actions.querySelector('form').addEventListener('submit',async event=>{event.preventDefault();try{await post(`/api/admin/enquiries/${id}/status`,Object.fromEntries(new FormData(event.target)));await show(id);await load();}catch(error){dialog.querySelector('#record-message').textContent=error.message;}});
      }
      for(const button of dialog.querySelectorAll('[data-email-retry]'))button.addEventListener('click',async()=>{try{await post(`/api/admin/email-outbox/${button.dataset.emailRetry}/retry`,{});await show(id);}catch(error){dialog.querySelector('#record-message').textContent=error.message;}});
      if(!dialog.open)dialog.showModal();
    }catch(error){document.querySelector('#page-status').textContent=error.message;}
  }
  async function load(){
    const params=new URLSearchParams(new FormData(filters));for(const[key,value]of [...params])if(!value)params.delete(key);params.set('page',page);params.set('per_page',perPage);
    const result=await api(`/api/admin/${applications?'admissions':'enquiries'}/search?${params}`);
    if(applications){const c=result.counts;document.querySelector('#admission-counts').innerHTML=[['Total',c.total],['Pending',c.pending],['Approved',c.approved],['Rejected',c.rejected]].map(([label,n])=>`<div><strong>${n}</strong>${label}</div>`).join('');}
    output.innerHTML=applications?table(['Reference','Applicant','Email / Mobile','Programme','Submitted','Status','Review'],result.items.map(r=>[esc(r.reference),esc(r.name),esc(r.email)+'<br>'+esc(r.phone),esc(r.programme),time(r.created_at),esc(r.status.toUpperCase()),`<button class="erp-button small" data-detail="${r.id}">Details</button>`])):table(['Reference','From','Subject','Received','Status','Review'],result.items.map(r=>[esc(r.reference),esc(r.name)+'<br>'+esc(r.email),esc(r.subject||'General inquiry'),time(r.created_at),esc(r.status.replace('_',' ').toUpperCase()),`<button class="erp-button small" data-detail="${r.id}">Details</button>`]));
    const pages=Math.max(1,Math.ceil(result.total/perPage));output.insertAdjacentHTML('beforeend',`<div class="erp-pagination"><button class="erp-button small" id="previous-page" ${page<=1?'disabled':''}>Previous</button><span>Page ${page} of ${pages} · ${result.total} records</span><button class="erp-button small" id="next-page" ${page>=pages?'disabled':''}>Next</button></div>`);
    for(const button of output.querySelectorAll('[data-detail]'))button.addEventListener('click',()=>show(Number(button.dataset.detail)));
    output.querySelector('#previous-page').addEventListener('click',()=>{page--;load().catch(e=>document.querySelector('#page-status').textContent=e.message);});output.querySelector('#next-page').addEventListener('click',()=>{page++;load().catch(e=>document.querySelector('#page-status').textContent=e.message);});
  }
  filters.addEventListener('submit',event=>{event.preventDefault();page=1;load().catch(error=>document.querySelector('#page-status').textContent=error.message);});
  await load();const selected=new URLSearchParams(location.search).get(applications?'application':'inquiry');if(selected&&/^\d+$/.test(selected))await show(Number(selected));
}
};
window.NexoraAdmissionTools={
async mount({api,post,esc,table,bindForm,formField},section){
  const target=document.querySelector('#staff-table'),forms=document.querySelector('#staff-form');
  if(section==='email-outbox'){
    const config=await api('/api/admin/email-configuration');
    forms.innerHTML=`<p class="table-note">Mode: ${esc(config.mode)}. ${esc(config.capture_notice)}</p><form id="email-filter" class="erp-form"><label>State<select name="status"><option value="">All</option>${['QUEUED','SENDING','SENT','FAILED'].map(s=>`<option>${s}</option>`).join('')}</select></label><button>Filter</button></form>`;
    forms.insertAdjacentHTML('beforeend',`<p class="table-note">Recipient policy: ${esc(config.recipient_policy)}. Key format: ${esc(config.key_status||'not applicable')}.</p><button type="button" id="provider-check" class="erp-button">Check Brevo (no email sent)</button><p id="provider-check-result" role="status"></p>`);
    forms.querySelector('#provider-check').addEventListener('click',async e=>{
      const button=e.currentTarget,result=forms.querySelector('#provider-check-result');button.disabled=true;result.textContent='Checking provider…';
      try{const r=await post('/api/admin/email-provider-check',{});result.textContent=`Policy: ${r.recipient_policy}; key format: ${r.key_status}; account HTTP: ${r.account_http??'not checked'}; senders HTTP: ${r.senders_http??'not checked'}; sender active: ${r.sender_active??'not confirmed'}; transactional enabled: ${r.transactional_enabled??'not confirmed'}. ${(r.errors||[]).join('; ')}`;}
      catch(error){result.textContent=error.message;}finally{button.disabled=false;}
    });
    let page=1;
    const load=async()=>{const state=forms.querySelector('select').value;const result=await api('/api/admin/email-outbox?page='+page+'&status='+state);target.innerHTML=table(['ID','Event','Recipient','Template','State / mode','Attempts','Last error','Action'],result.items.map(r=>[r.id,esc(r.event_key),esc(r.recipient),esc(r.template),esc(r.status)+' / '+esc(r.delivery_mode),r.attempts,esc(r.last_error),r.status==='FAILED'?`<button class="erp-button small" data-retry="${r.id}">Retry</button>`:'—']));target.insertAdjacentHTML('beforeend',`<div class="erp-pagination"><button id="outbox-prev" class="erp-button small" ${page<=1?'disabled':''}>Previous</button><span>Page ${page} · ${result.total} jobs</span><button id="outbox-next" class="erp-button small" ${page*result.per_page>=result.total?'disabled':''}>Next</button></div>`);for(const b of target.querySelectorAll('[data-retry]'))b.addEventListener('click',async()=>{try{await post('/api/admin/email-outbox/'+b.dataset.retry+'/retry',{});await load();}catch(e){document.querySelector('#page-status').textContent=e.message;}});target.querySelector('#outbox-prev').onclick=()=>{page--;load();};target.querySelector('#outbox-next').onclick=()=>{page++;load();};};
    forms.querySelector('form').addEventListener('submit',e=>{e.preventDefault();page=1;load();});await load();
  }else if(section==='notifications'){
    const rows=await api('/api/admin/notifications');target.innerHTML=table(['Notification','Received','Status','Record'],rows.map(r=>[esc(r.title),esc(r.created_at),r.read_at?'Read':`<button class="erp-button small" data-read="${r.id}">Mark Read</button>`,`<a href="${esc(r.link)}">Open Record</a>`]));for(const b of target.querySelectorAll('[data-read]'))b.addEventListener('click',async()=>{await post('/api/admin/notifications/'+b.dataset.read+'/read',{});await this.mount({api,post,esc,table,bindForm,formField},section);});
  }else if(section==='admission-cycles'){
    const rows=await api('/api/admin/admission-cycles');target.innerHTML=table(['Code','Name','Active','Action'],rows.map(r=>[esc(r.code),esc(r.name),r.active?'Yes':'No',r.active?'—':`<button class="erp-button small" data-cycle="${r.id}">Activate</button>`]));
    bindForm(forms,formField('code','Cycle code (e.g. 2027)')+formField('name','Cycle name'),'Create and Activate Cycle',async body=>{await post('/api/admin/admission-cycles',{...body,active:true});await this.mount({api,post,esc,table,bindForm,formField},section);});
    for(const b of target.querySelectorAll('[data-cycle]'))b.addEventListener('click',async()=>{if(!confirm('Activate this admission cycle? The current cycle will stop accepting applications.'))return;await post('/api/admin/admission-cycles/'+b.dataset.cycle+'/activate',{});await this.mount({api,post,esc,table,bindForm,formField},section);});
  }
}
};
