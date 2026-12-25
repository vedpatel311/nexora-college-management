const form = document.querySelector('#login-form');
form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const message = document.querySelector('#login-message');
  const button = form.querySelector('button');
  message.className = '';
  message.textContent = '';
  button.disabled = true;
  try {
    const data = Object.fromEntries(new FormData(form));
    const selectedRole = data.role;
    const response = await fetch('/api/auth/login', {method:'POST', headers:{'Content-Type':'application/json'}, credentials:'same-origin', body:JSON.stringify(data)});
    const payload = await response.json();
    if (!response.ok) throw new Error(typeof payload.detail === 'string' ? payload.detail : 'Sign-in failed');
    if (selectedRole && payload.role !== selectedRole) {
      await fetch('/api/auth/logout', {method:'POST', credentials:'same-origin', headers:{'X-CSRF-Token':payload.csrf_token}});
      throw new Error('This account belongs to a different role. Select the correct role and retry.');
    }
    location.assign(`/portal/${payload.role}`);
  } catch (error) { message.className = 'form-message error'; message.textContent = error.message; }
  finally { button.disabled = false; }
});
