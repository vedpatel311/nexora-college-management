(async()=>{
  try{
    const response=await fetch('/api/auth/me',{credentials:'same-origin'});
    if(response.status===401){location.replace('/login');return;}
    if(!response.ok)throw new Error('Unable to open your workspace. Please retry.');
    const user=await response.json();
    if(!['student','faculty','admin'].includes(user.role))throw new Error('Your account has no supported portal role.');
    location.replace('/portal/'+user.role);
  }catch(error){document.querySelector('#portal-status').textContent=error.message;}
})();
