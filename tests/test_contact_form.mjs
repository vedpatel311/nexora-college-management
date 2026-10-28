// Verify the contact UI's payload, success, server error and network-error behavior.
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
const source=readFileSync('frontend/js/public.js','utf8');
for(const outcome of ['success','server-error','network-error']){
  let submit,payload,reset=false;
  const button={disabled:false},status={textContent:''};
  const form={querySelector(){return button;},addEventListener(event,callback){if(event==='submit')submit=callback;},reset(){reset=true;}};
  const menu={addEventListener(){},querySelectorAll(){return[];}},nav={dataset:{}},toggle={addEventListener(){}};
  const selectors={'.site-nav':nav,'.menu-toggle':toggle,'#public-menu':menu,'#contact-form':form,'#contact-status':status};
  const context={document:{querySelector:s=>selectors[s],querySelectorAll:()=>[]},location:{pathname:'/contact',hash:''},
    FormData:class{*[Symbol.iterator](){yield['name','Synthetic inquiry'];yield['email','test@example.com'];yield['phone',''];yield['subject','Course question'];yield['message','Please explain how to apply.'];}},
    fetch:async(url,options)=>{
      assert.equal(url,'/api/enquiries');assert.equal(options.method,'POST');
      assert.equal(button.disabled,true);assert.match(status.textContent,/Submitting/);
      payload=JSON.parse(options.body);
      if(outcome==='network-error')throw new Error('Network unavailable');
      return{ok:outcome==='success',json:async()=>outcome==='success'?{reference:'TEST-REF'}:{detail:'Please correct your email'}};
    }};
  vm.runInNewContext(source,context);
  await submit({preventDefault(){}});
  assert.deepEqual(Object.keys(payload).sort(),['email','message','name','phone','subject']);
  assert.equal(payload.subject,'Course question');assert.equal(payload.phone,'');
  assert.equal(button.disabled,false);
  if(outcome==='success'){assert.match(status.textContent,/TEST-REF/);assert.equal(reset,true);}
  if(outcome==='server-error'){assert.match(status.textContent,/correct your email/);assert.equal(reset,false);}
  if(outcome==='network-error'){assert.match(status.textContent,/Network unavailable/);assert.equal(reset,false);}
}
console.log('PASS: contact payload, loading state, success/reference, server errors and network errors.');
