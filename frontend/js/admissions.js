const applicationForm=document.querySelector('#application-form');
const applicationMessage=document.querySelector('#application-message');
let submissionKey='',lastPayload='';
(async()=>{
  try{
    const response=await fetch('/api/admissions/options');
    if(!response.ok)throw new Error('Programmes could not be loaded. Please retry later.');
    const data=await response.json();const programmes=data.programmes;
    const select=applicationForm.elements.course_id;
    for(const course of programmes)select.add(new Option(`${course.code} — ${course.name}`,course.id));
    const requested=programmes.find(p=>p.slug===new URLSearchParams(location.search).get('course'));
    if(requested)select.value=requested.id;
    applicationForm.querySelector('button').disabled=!data.open||!programmes.length;
    if(!data.open||!programmes.length)applicationMessage.textContent='Applications are not open for the current admission cycle.';
  }catch(error){applicationMessage.className='form-message error';applicationMessage.textContent=error.message;}
})();
applicationForm.addEventListener('submit',async event=>{
  event.preventDefault();const button=applicationForm.querySelector('button');button.disabled=true;
  try{
    const body=Object.fromEntries(new FormData(applicationForm));body.course_id=Number(body.course_id);
    const phone=String(body.phone).trim(),digits=phone.replace(/\D/g,'');
    if(!/^\+?[0-9 ()-]+$/.test(phone)||!(digits.length===10||(digits.length===12&&digits.startsWith('91'))||(phone.startsWith('+')&&digits.length>=8&&digits.length<=15)))throw new Error('Enter a valid 10-digit mobile number or an international number with country code.');
    const payload=JSON.stringify(body);
    if(payload!==lastPayload){submissionKey=globalThis.crypto?.randomUUID?.()||Date.now()+'-'+Math.random().toString(36).slice(2);lastPayload=payload;}
    applicationMessage.className='';applicationMessage.textContent='Submitting your application…';
    const response=await fetch('/api/admissions',{method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':submissionKey},body:payload});
    const data=await response.json();
    if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'Please check the application fields.');
    applicationMessage.className='form-message success';
    applicationMessage.textContent=`Application received. Your reference is ${data.reference}. Keep it for your records; the admissions team will review your application and email you the decision.`;
    applicationForm.reset();submissionKey='';lastPayload='';
  }catch(error){applicationMessage.className='form-message error';applicationMessage.textContent=error.message;}
  finally{button.disabled=false;}
});
