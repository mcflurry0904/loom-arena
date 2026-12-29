import {landscape} from "./shared.js";
document.querySelector("#cover").innerHTML=landscape(0);
const form=document.querySelector("form"), query=new URLSearchParams(location.search);
for (const key of ["account_id","slot_id","role","run_id"]) {
  if (query.get(key)) form.elements[key].value=query.get(key);
}
if(!query.has("role")&&query.get("session_type")) form.elements.role.value=query.get("session_type");
const help=document.querySelector("#join-help");
const local=["127.0.0.1","localhost","[::1]"].includes(location.hostname);
function checkId(){
  const empty=!form.elements.run_id.value.trim();
  help.hidden=!empty;
  form.elements.run_id.required=!local;
  if(!local)help.textContent="请在电脑上新建真人标准卷，然后扫码或输入实验编号。";
}
checkId();
form.elements.role.onchange=()=>{form.elements.run_id.value="";checkId()};
form.elements.run_id.oninput=checkId;
form.onsubmit=e=>{
  e.preventDefault();
  for(const [k,v] of new FormData(form)) query.set(k,v.trim());
  location.href="/cloth/"+e.submitter.value+"?"+query;
};
