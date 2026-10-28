(()=>{
'use strict';
const launch=document.createElement('button');launch.className='assistant-launch';launch.setAttribute('aria-label','Open Nexora Assistant');launch.setAttribute('aria-expanded','false');launch.setAttribute('aria-controls','nexora-assistant');launch.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h16v12H9l-5 4Z"/><path d="M8 8h8M8 12h5"/></svg>';
const box=document.createElement('section');box.id='nexora-assistant';box.className='assistant-box';box.setAttribute('aria-label','Nexora Assistant');box.hidden=true;
box.innerHTML='<header><strong>Nexora Assistant</strong><button type="button" aria-label="Close assistant">×</button></header><div class="assistant-messages" role="log" aria-live="polite"><p class="assistant-answer">Hello! I’m Nexora Assistant. How can I help you today?</p></div><div class="assistant-questions"></div><form><label class="assistant-input-label" for="assistant-input">Your question</label><div><input id="assistant-input" name="message" placeholder="Type your message…" maxlength="500" required autocomplete="off"><button type="submit" aria-label="Send question">➤</button></div></form>';
document.body.append(launch,box);
const input=box.querySelector('input'),messages=box.querySelector('.assistant-messages'),form=box.querySelector('form');
function close(){box.hidden=true;launch.setAttribute('aria-expanded','false');launch.focus();}
launch.addEventListener('click',()=>{box.hidden=!box.hidden;launch.setAttribute('aria-expanded',String(!box.hidden));if(!box.hidden)input.focus();});box.querySelector('header button').addEventListener('click',close);box.addEventListener('keydown',e=>{if(e.key==='Escape')close();});
for(const question of ['What courses do you offer?','How to apply for admission?','What is the duration of BCA?','How can I contact the college?','Where is the portal login?']){const button=document.createElement('button');button.type='button';button.textContent=question;button.addEventListener('click',()=>{input.value=question;form.requestSubmit();});box.querySelector('.assistant-questions').append(button);}
function message(text,css){const p=document.createElement('p');p.className=css;p.textContent=text;messages.append(p);messages.scrollTop=messages.scrollHeight;return p;}
form.addEventListener('submit',async event=>{
  event.preventDefault();const text=input.value.trim();if(!text)return;message(text,'assistant-question');input.value='';const button=form.querySelector('button');button.disabled=true;
  try{
    let csrf='';if(location.pathname.startsWith('/portal')){const auth=await fetch('/api/auth/me',{credentials:'same-origin'});if(auth.ok)csrf=(await auth.json()).csrf_token;}
    const response=await fetch('/api/assistant',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json',...(csrf?{'X-CSRF-Token':csrf}:{})},body:JSON.stringify({message:text})});
    const data=await response.json();if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'Unable to answer. Please retry.');const p=message(data.answer,'assistant-answer');if(data.link&&data.link.startsWith('/')){const a=document.createElement('a');a.href=data.link;a.textContent='Open related page';p.append(document.createElement('br'),a);}
  }catch(error){message(error.message,'assistant-answer');}finally{button.disabled=false;}
});
})();
