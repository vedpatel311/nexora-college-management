'use strict';
const $ = s => document.querySelector(s);
const escapeText = value => String(value ?? '—').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let csrf = '';
async function api(path, options={}) {
  const response = await fetch(path, {credentials:'same-origin',...options});
  if (response.status === 401) { location.replace('/login'); throw new Error('Please sign in.'); }
  let data;
  try { data = await response.json(); } catch { throw new Error('The server could not complete the request. Please retry.'); }
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Please check the form values.');
  return data;
}
function badge(value) {
  const css = ['Present','Pass','Paid (verified)'].includes(value) ? 'positive' : ['Absent','Fail','Due'].includes(value) ? 'negative' : '';
  return `<span class="status ${css}">${escapeText(value)}</span>`;
}
function table(title,headers,rows,empty) {
  return `<table><caption>${escapeText(title)}</caption><thead><tr>${headers.map(h=>`<th scope="col">${escapeText(h)}</th>`).join('')}</tr></thead><tbody>${rows.length ? rows.map(row=>`<tr>${row.map(cell=>`<td>${cell}</td>`).join('')}</tr>`).join('') : `<tr><td class="empty-cell" colspan="${headers.length}">${escapeText(empty)}</td></tr>`}</tbody></table>`;
}
const time = value => value ? value.slice(0,5) : '—';
const date = value => value ? new Intl.DateTimeFormat('en-IN',{day:'2-digit',month:'short',year:'numeric'}).format(new Date(`${value.slice(0,10)}T12:00:00`)) : '—';
function render(section, rows, overview=false) {
  if (section === 'timetable') return table('Timetable',['Date / Time','Faculty','Course','Attendance Status'],rows.map(r=>[`${escapeText(date(r.date))}<br>${escapeText(time(r.start))} – ${escapeText(time(r.end))}`,escapeText(r.faculty),`${escapeText(r.course)}<br><small>${escapeText(r.room)}</small>`,badge(r.attendance)]),overview ? 'No lectures scheduled for today.' : 'No lectures scheduled for your programme and semester.');
  if (section === 'attendance') return table('Lecture gross attendance',['Course','Class Type','Present / Total','Percentage'],rows.map(r=>[escapeText(r.course),escapeText(r.class_type),`${r.present} / ${r.total}`,`${r.percentage}%`]),'No attendance has been recorded for you.')+'<p class="table-note">Totals include recorded attendance only; unmarked lectures are excluded.</p>';
  if (section === 'fees') return table('Fees details',['Due Date','Details','Amount','Status'],rows.map(r=>[escapeText(date(r.date)),escapeText(r.details),escapeText(new Intl.NumberFormat('en-IN',{style:'currency',currency:r.currency}).format(Number(r.amount))),badge(r.status)]),'No fee records have been issued to you.');
  if (section === 'results') return table('Published university results',['Semester / Course','Assessment','Marks','Result'],rows.map(r=>[`${r.semester} / ${escapeText(r.code)}`,escapeText(r.assessment),`${escapeText(r.score)} / ${escapeText(r.maximum)}`,`${badge(r.outcome)} <a class="download-link" href="/api/student/results/${r.id}/pdf">PDF</a>`]),'No results have been published for you.')+'<p class="table-note">Only published assessments are shown. SGPA/CGPA requires configured institutional credit and grading rules.</p>';
  if (section === 'subjects') return table('My subjects',['Code','Subject','Semester'],rows.map(r=>[escapeText(r.code),escapeText(r.name),escapeText(r.semester)]),'No subjects match your current programme and semester.');
  if (section === 'exams') return table('Published examination schedule',['Date','Time','Course','Examination','Room'],rows.map(r=>[escapeText(date(r.date)),`${escapeText(time(r.start))} – ${escapeText(time(r.end))}`,escapeText(r.course),escapeText(r.title),escapeText(r.room)]),'No examination schedules have been published for your class.');
  if (section === 'downloads') return table('My downloads',['Document','Download'],rows.map(r=>[escapeText(r.title),`<a href="${escapeText(r.url)}">Download PDF</a>`]),'No published documents are available to download.');
  if (section === 'notices') return table('Notices',['Published','Title','Message'],rows.map(r=>[escapeText(date(r.published_at)),escapeText(r.title),`<div class="notice-body">${escapeText(r.body)}</div>`]),'No notices have been published for your audience.');
  return '';
}
function bindNavigation() {
  const nav = $('#student-navigation');
  const toggle = $('#nav-toggle');
  toggle.addEventListener('click',()=>{nav.hidden = !nav.hidden; toggle.setAttribute('aria-expanded', String(!nav.hidden));});
  document.addEventListener('keydown',event=>{if(event.key==='Escape'&&!nav.hidden){nav.hidden=true;toggle.setAttribute('aria-expanded','false');toggle.focus();}});
  for (const link of nav.querySelectorAll('a')) if (link.pathname === location.pathname) link.setAttribute('aria-current','page');
  $('#logout').addEventListener('click',async()=>{
    try {await api('/api/auth/logout',{method:'POST',headers:{'X-CSRF-Token':csrf}});location.replace('/login');}
    catch(error){$('#page-status').textContent=error.message;}
  });
}
async function load() {
  bindNavigation();
  try {
    const user=await api('/api/auth/me');
    if(user.role!=='student'){location.replace('/portal');return;}
    csrf=user.csrf_token;$('#account-name').textContent=user.name;
    const section=location.pathname.split('/')[3] || 'dashboard';
    if(section==='dashboard'){
      const data=await api('/api/student/overview');
      // Preserve the reference order at every viewport.
      for(const key of ['timetable','attendance','fees','results']) $( `#${key}-table`).innerHTML=render(key,key==='timetable' ? data[key].filter(r=>r.date===data.today).slice(0,6) : data[key].slice(0,6),true);
    } else {
      $('#academic-grid').hidden=true;$('#detail-panel').hidden=false;
      const titles={profile:'Profile',subjects:'Subjects',attendance:'Lecture Gross Attendance',timetable:'Time Table',fees:'Fees Details',exams:'Examinations',results:'University Result',notices:'Notices',downloads:'Downloads'};
      if(!titles[section]) throw new Error('Page not found. Use student navigation to select a page.');
      $('#page-title').textContent=titles[section];$('#detail-title').textContent=titles[section];document.title=`${titles[section]} | Nexora`;
      const data=await api(`/api/student/${section}`);
      if(section==='profile'){
        $('#detail-content').innerHTML='<dl class="profile-list">'+[['Full name',data.name],['Email',data.email],['Enrollment',data.enrollment_no],['Programme',data.programme],['Semester',data.semester]].map(([key,value])=>`<dt>${key}</dt><dd>${escapeText(value)}</dd>`).join('')+'</dl>';
      } else $('#detail-content').innerHTML=render(section,data);
    }
  }catch(error){$('#page-status').textContent=error.message;for(const target of document.querySelectorAll('.panel-table')){if(target.textContent.startsWith('Loading'))target.innerHTML='<p class="error-cell">Unable to load records. Please refresh to retry.</p>';}}
}
load();
