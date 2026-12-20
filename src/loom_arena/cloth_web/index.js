import {landscape} from "./shared.js";
document.querySelector("#cover").innerHTML=landscape(0);
const form=document.querySelector("form"), query=new URLSearchParams(location.search);
for (const key of ["account_id","slot_id","role","run_id"]) {
  if (query.get(key)) form.elements[key].value=query.get(key);
}
if(!query.has("role")&&query.get("session_type")) form.elements.role.value=query.get("session_type");
form.elements.role.onchange=()=>{form.elements.run_id.value=""};
form.onsubmit=e=>{
  e.preventDefault();
  for(const [k,v] of new FormData(form)) query.set(k,v.trim());
  location.href="/cloth/"+e.submitter.value+"?"+query;
};
