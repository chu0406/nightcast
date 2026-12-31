/* ---------- 用手機拍：手機拍一張，這裡馬上跳出來並辨識。在手機上直接用「拍照／選照片」就好，所以不顯示 ---------- */
{
const btn=el("button",{id:"cam",textContent:"用手機拍"}),shot=el("img",{id:"shot",alt:"手機傳來的照片",hidden:true,style:"display:block;max-width:330px;width:100%;border-radius:8px;margin-bottom:12px"});
btn.hidden=matchMedia("(hover:none) and (pointer:coarse)").matches&&Math.min(screen.width,screen.height)<600;$("#photorow .photo").after(btn);$("#photorow").after(shot);
const KEY={get:()=>{try{return sessionStorage.cam}catch{}},put:v=>{try{v?sessionStorage.cam=v:delete sessionStorage.cam}catch{}}};
let key=null,link=null,trouble="",box=null,line=Promise.resolve();const phones=new Set(),seen=new Map();
const load=src=>new Promise((ok,no)=>document.head.append(el("script",{src,onload:ok,onerror:()=>no(new Error("載入失敗，請檢查網路"))})));
const status=()=>phones.size?"手機已連線":trouble||(seen.size?"手機斷線了，手機打開拍照那一頁就會接回來":"等手機連線…");
function paint(){btn.textContent=phones.size?"● 手機已連線":link?"○ 等手機連線":"用手機拍";const s=box?.querySelector("#camstat");if(s)s.textContent=status()}
async function join(k){const P=await import("./p2p/link.js?v="+P2P_VER);if(link)return;key=P.goodKey(k)?k:P.newKey();KEY.put(key);trouble="";const l=link=P.open(key);
  l.room.onPeerJoin(({peerId})=>{if(l!==link)return;phones.add(peerId);trouble="";l.hi.send(1,{target:peerId}).catch(()=>{});PHOTO.warm();paint();if(box){box.close();say("手機已連線，在手機上按「拍照」就會傳過來",true)}});
  l.room.onPeerLeave(({peerId})=>{phones.delete(peerId);paint()});
  l.room.onError(e=>{if(l!==link)return;trouble={"relay-failed":"連不到配對服務，請檢查網路，或改用「拍照／選照片」","peer-connect-failed":"找到手機了，但連不起來。請確認兩台在同一個 Wi-Fi，並關掉 VPN"}[e.code]||trouble;paint()});
  l.pic.onMessage((data,{metadata})=>{const id=String(metadata?.id||"");if(!id)return;const tell=m=>{const n={id,...m,text:SAY(m.text)};seen.set(id,n);link?.note.send(n).catch(()=>{})};
    if(seen.has(id))return tell(seen.get(id));tell({text:"電腦收到了，辨識中…"});line=line.then(()=>take(data,tell)).catch(e=>tell({text:e.message,bad:true,done:true}))});
  paint()}
/* 路線頁正在「輸入實際抽到的」就放那裡，其他時候放到找種子 */
async function take(data,tell){const fix=!$("#run").hidden&&$("#run .fix input[type=file]"),blob=new Blob([data],{type:"image/jpeg"}),url=URL.createObjectURL(blob);
  if(!fix&&$("#seed").hidden)show("seed");shot.src=url;shot.hidden=false;(fix?fix.closest(".row"):$("#photorow")).after(shot);shot.scrollIntoView({block:"nearest"});
  try{await (fix||$("#photos")).onchange({target:{files:[new File([blob],"phone.jpg",{type:"image/jpeg"})],value:""}})}finally{shot.hidden=true;$("#photorow").after(shot);URL.revokeObjectURL(url)}
  const msg=$("#msg");if(!msg.hidden&&!msg.className)return tell({text:msg.textContent,bad:true,done:true});
  const all=[...(fix?fix.closest(".fix"):$("#relics")).querySelectorAll(".relic")],i=all.findLastIndex(d=>d.thumb),d=all[i];if(!d)return tell({text:"電腦沒有收到遺物，請重拍",bad:true,done:true});
  const err=d.querySelector(".err")?.textContent,n=d.querySelectorAll(".doubt").length;d.scrollIntoView({block:"nearest"});
  tell({text:err?`第 ${i+1} 顆：${err}`:[`第 ${i+1} 顆　${d.color.get()||"顏色沒認出"}`,...d.aff.map(f=>f.get()&&"・"+short(f.get())).filter(Boolean),n?`${n} 個沒把握，請在電腦上核對`:""].filter(Boolean).join("\n"),bad:!!err||n>0,done:true})}
async function leave(){const l=link;link=null;key=null;KEY.put();phones.clear();seen.clear();trouble="";paint();try{await l?.room.leave()}catch{}}
btn.onclick=act(async()=>{if(!window.qrcode)await load("qrcode.js");await join(KEY.get());
  const url=new URL(SAY("體")==="体"?"cam-cn.html":"cam.html",location.href);url.search="";url.hash=key;const qr=qrcode(0,"M");qr.addData(url.href);qr.make();
  const q=el("div",{id:"qr",style:"text-align:center"}),d=box=el("dialog",{id:"cambox"});q.innerHTML=qr.createSvgTag({scalable:true});
  d.append(el("h2",{textContent:"用手機拍照"}),q,el("p",{id:"camstat",role:"status",style:"text-align:center;font-weight:600;margin:10px 0"}),
    el("p",{className:"mut small",style:"margin:0 0 12px",textContent:"用手機相機掃 QR code，兩台連同一個 Wi-Fi。照片加密後直接傳到這台電腦，配對服務看不到。QR code 等於鑰匙，不要給別人。"}),
    el("div",{className:"row",style:"justify-content:flex-end"},el("button",{textContent:"中斷連線",onclick:()=>{leave();d.close()}}),el("button",{className:"go",textContent:"關閉",onclick:()=>d.close()})));
  d.onclose=()=>{d.remove();if(box===d)box=null};document.body.append(d);d.showModal();paint()});
if(KEY.get())join(KEY.get()).catch(()=>{});      // 重新整理後接回同一支手機
}
