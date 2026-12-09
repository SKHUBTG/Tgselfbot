const tg=window.Telegram?.WebApp;if(tg){tg.ready();tg.expand()}const init=tg?.initData||"";const $=id=>document.getElementById(id);let me;
function toast(t){$("toast").textContent=t;$("toast").classList.add("show");setTimeout(()=>$("toast").classList.remove("show"),2200)}
async function api(url,opts={}){const r=await fetch(url,{...opts,headers:{"Content-Type":"application/json","Authorization":init?"tma "+init:"",...(opts.headers||{})}});const d=await r.json().catch(()=>({detail:"Server error"}));if(!r.ok)throw Error(d.detail||"Request failed");return d}
function msg(t,kind){const e=document.createElement("div");e.className="msg "+kind;e.textContent=t;$("chat").appendChild(e);$("chat").scrollTop=$("chat").scrollHeight;return e}
async function load(){if(!init){$("name").textContent="гость";msg("Открой Mini App через Telegram-бота, чтобы войти.","bot");return}try{me=await api("/api/me");$("name").textContent=me.name||"пользователь";$("avatar").textContent=(me.name||"U")[0].toUpperCase();$("refs").textContent=$("refs2").textContent=me.referrals;$("users").textContent=me.users;$("uid").textContent=me.id;$("username").textContent=me.username?"@"+me.username:"не указан";$("link").textContent=me.ref_link||"Ссылка появится после настройки бота";$("consent").checked=me.consent;$("admin").classList.toggle("hide",!me.admin);if(me.admin)loadStats()}catch(e){msg(e.message,"bot")}}
async function loadStats(){try{const s=await api("/api/admin/stats");$("admin-stats").innerHTML=[["Пользователи",s.users],["Согласие",s.subscribers],["Рефералы",s.referrals],["Сообщения",s.messages]].map(x=>"<span>"+x[0]+"<b>"+x[1]+"</b></span>").join("")}catch(e){toast(e.message)}}
document.querySelectorAll(".tab").forEach(b=>b.onclick=()=>{document.querySelectorAll(".tab").forEach(x=>x.classList.toggle("active",x===b));document.querySelectorAll(".panel").forEach(x=>x.classList.toggle("active",x.id==="p-"+b.dataset.tab))});
$("chat-form").onsubmit=async e=>{e.preventDefault();const p=$("prompt"),q=p.value.trim();if(!q)return;p.value="";msg(q,"me");const wait=msg("Генерирую ответ…","bot");try{wait.textContent=(await api("/api/chat",{method:"POST",body:JSON.stringify({message:q})})).reply}catch(err){wait.textContent=err.message}};
$("copy").onclick=async()=>{if(!me?.ref_link)return toast("Ссылка пока недоступна");try{await navigator.clipboard.writeText(me.ref_link);toast("Ссылка скопирована")}catch{toast("Не удалось скопировать")}};
$("consent").onchange=async e=>{try{await api("/api/consent",{method:"POST",body:JSON.stringify({enabled:e.target.checked})});toast("Настройка сохранена")}catch(err){e.target.checked=!e.target.checked;toast(err.message)}};
$("send").onclick=async()=>{const text=$("broadcast").value.trim();if(!text)return toast("Введите текст");if(!confirm("Отправить подписчикам, давшим согласие?"))return;try{const r=await api("/api/admin/broadcast",{method:"POST",body:JSON.stringify({text})});$("result").textContent="Отправлено: "+r.sent+"; ошибок: "+r.failed;toast("Рассылка завершена")}catch(e){toast(e.message)}};
async function loadPlugins(){
  const target=$("plugin-list");
  if(!target)return;
  try{
    const data=await api("/api/plugins");
    target.replaceChildren();
    for(const item of data.plugins||[]){
      const card=document.createElement("article");card.className="plugin-card";
      const head=document.createElement("div");head.className="plugin-title";
      const name=document.createElement("b");name.textContent=item.name;
      const status=document.createElement("span");status.className="plugin-status "+(item.enabled?"on":"off");status.textContent=item.status;
      head.append(name,status);
      const desc=document.createElement("p");desc.textContent=item.description;
      card.append(head,desc);target.append(card);
    }
  }catch(error){target.textContent=error.message}
}

loadPlugins();
load();