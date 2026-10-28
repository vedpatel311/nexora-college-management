// Dependency-free behavior test of course auto-selection and the submitted payload.
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';
const code=readFileSync('frontend/js/admissions.js','utf8');
const courses=['bca','mca','bsc-it','msc-it'].map((slug,index)=>({id:index+1,slug,code:slug,name:slug+' degree',programme_id:slug==='mca'?99:null}));
for(const course of courses){
  const listeners={},options=[],button={disabled:true},message={textContent:''};
  const select={value:'',add(option){options.push(option);}};
  const form={elements:{course_id:select},querySelector(){return button;},addEventListener(name,handler){listeners[name]=handler;},reset(){}};
  let submitted;
  const context={document:{querySelector(selector){return selector==='#application-form'?form:message;}},location:{search:'?course='+course.slug},URLSearchParams,
    Option:class {constructor(text,value){this.text=text;this.value=String(value);}},
    FormData:class { *[Symbol.iterator](){yield ['name','Synthetic applicant'];yield ['email','synthetic@example.com'];yield ['phone','9999999999'];yield ['course_id',String(select.value)];}},
    fetch:async(url,options)=>{if(url==='/api/admissions/options')return{ok:true,json:async()=>({open:true,programmes:courses})};submitted=JSON.parse(options.body);return{ok:true,json:async()=>({reference:'TEST'})};}};
  vm.runInNewContext(code,context);
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(Number(select.value),course.id);
  assert.equal(options.length,4);
  assert.equal(button.disabled,false);
  await listeners.submit({preventDefault(){}});
  assert.equal(submitted.course_id,course.id);
  assert.equal(typeof submitted.course_id,'number');
  assert.equal(submitted.programme_id,undefined);
  assert.match(message.textContent,/Application received/);
}
console.log('PASS: Apply Now auto-selects and submits each of the four correct course IDs, including unlinked courses.');
