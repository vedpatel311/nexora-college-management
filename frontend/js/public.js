if (location.pathname === '/' && ['#login','#admissions'].includes(location.hash)) location.replace(location.hash === '#login' ? '/login' : '/admissions');
const navigation = document.querySelector('.site-nav');
const menuButton = document.querySelector('.menu-toggle');
const menu = document.querySelector('#public-menu');
navigation.dataset.enhanced = 'true';
menuButton.addEventListener('click', () => {
  const open = menuButton.getAttribute('aria-expanded') !== 'true';
  menuButton.setAttribute('aria-expanded', String(open));
  menu.classList.toggle('is-open', open);
});
menu.addEventListener('keydown', event => {
  if (event.key === 'Escape') {
    menu.classList.remove('is-open');
    menuButton.setAttribute('aria-expanded', 'false');
    menuButton.focus();
  }
});
for (const link of menu.querySelectorAll('a')) {
  if (link.getAttribute('href') === location.pathname || (link.getAttribute('href') === '/courses' && location.pathname.startsWith('/courses/'))) link.setAttribute('aria-current', 'page');
}
const contactForm = document.querySelector('#contact-form');
let inquiryKey='',inquiryPayload='';
if (contactForm) contactForm.addEventListener('submit', async event => {
  event.preventDefault();
  const button = contactForm.querySelector('button');
  const status = document.querySelector('#contact-status');
  button.disabled = true;
  status.className = '';
  status.textContent = 'Submitting your message…';
  try {
    const body=JSON.stringify(Object.fromEntries(new FormData(contactForm)));
    if(body!==inquiryPayload){inquiryKey=globalThis.crypto?.randomUUID?.()||Date.now()+'-'+Math.random().toString(36).slice(2);inquiryPayload=body;}
    const response = await fetch('/api/enquiries', {method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':inquiryKey},body});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Please check the fields and try again.');
    status.className = 'form-message success';
    status.textContent = `Message received. Your reference is ${data.reference}. Keep this for your records.`;
    contactForm.reset();inquiryKey='';inquiryPayload='';
  } catch (error) { status.className = 'form-message error'; status.textContent = error.message || 'Unable to submit. Please try again.'; }
  finally { button.disabled = false; }
});

async function loadCatalogue(){
  const grids=[...document.querySelectorAll('.course-grid:not([data-server-rendered])')];
  if(!grids.length)return;
  const safe=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  try{
    const response=await fetch('/api/courses');if(!response.ok)throw new Error('Course information could not be loaded. Please retry.');
    const courses=await response.json();
    for(const grid of grids)grid.innerHTML=courses.map(course=>`<article class="course-card"><span class="course-icon" aria-hidden="true"><svg width="38" height="38" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M3 4h18v13H3zM1 21h22M8 17v4M16 17v4M8 8l-3 3 3 3M16 8l3 3-3 3"/></svg></span><div><h2>${safe(course.code)}</h2><p>${safe(course.name)}</p><p class="duration">${safe(course.duration||'Duration: contact admissions')}</p><a class="button small" href="/courses/${safe(course.slug)}">View Details</a></div></article>`).join('');
  }catch(error){for(const grid of grids)grid.textContent=error.message;}
}
loadCatalogue();
