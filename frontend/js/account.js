(()=>{
  const form=document.querySelector('#account-form'),message=document.querySelector('#account-message');
  const reset=location.pathname==='/forgot-password',purpose=location.pathname==='/activate'?'activate':'reset-password';
  const token=new URLSearchParams(location.hash.slice(1)).get('token')||'';
  if(location.hash)history.replaceState(null,'',location.pathname);
  const button=form.querySelector('button');
  document.querySelector('#account-title').textContent=reset?'Forgot Password':purpose==='activate'?'Activate Your Account':'Reset Your Password';
  document.querySelector('#account-subtitle').textContent=reset?'Enter your registered email to request a secure password reset link.':'Choose your own password to access the Student Portal.';
  document.querySelector('#reset-email-label').hidden=!reset;document.querySelector('#password-fields').hidden=reset;
  form.elements.email.required=reset;form.elements.password.required=form.elements.confirm_password.required=!reset;
  button.textContent=reset?'Request Reset Link':'Set Password';
  if(!reset&&!token){message.className='form-message error';message.textContent='This link is invalid or incomplete. Request a new link.';button.disabled=true;}
  form.addEventListener('submit',async event=>{
    event.preventDefault();button.disabled=true;message.className='';message.textContent='Processing…';
    try{
      const body=reset?{email:form.elements.email.value.trim()}:{token,password:form.elements.password.value,confirm_password:form.elements.confirm_password.value};
      if(!reset&&(!/[A-Za-z]/.test(body.password)||!/[0-9]/.test(body.password)||body.password!==body.confirm_password))throw new Error('Use matching passwords with at least 12 characters, including letters and numbers.');
      const response=await fetch('/api/auth/'+(reset?'forgot-password':purpose),{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
      const data=await response.json();
      if(!response.ok)throw new Error(typeof data.detail==='string'?data.detail:'Please check your entries and retry.');
      message.className='form-message success';
      message.textContent=reset?data.message:'Password saved. You can now sign in.';
      form.reset();
      if(!reset){button.hidden=true;setTimeout(()=>location.replace('/login'),1200);}
    }catch(error){message.className='form-message error';message.textContent=error.message;}
    finally{button.disabled=false;}
  });
})();
