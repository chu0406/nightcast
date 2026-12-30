/* ---------- 簡體介面：畫面一律先產生繁體，顯示時才換，所以存的資料和計算都不受影響 ---------- */
{
const cn=t=>[...ENGINE.words.reduce((s,[a,b])=>s.replaceAll(a,b),t)].map(c=>ENGINE.cn[c]||c).join(""),seen=new WeakMap(),ATTR=["title","placeholder","aria-label"];
let on=WEB.get("cn",/^zh-(cn|sg|hans)/i.test(navigator.language));
/* 記住每一段的繁體原文，切回來時還原；程式改過內容就重新記 */
const put=(node,key,now,write)=>{const m=seen.get(node)||{};seen.set(node,m);if(!m[key]||m[key].out!==now)m[key]={src:now};const o=m[key].out=on?cn(m[key].src):m[key].src;if(o!==now)write(o)};
const walk=n=>{if(n.nodeType===3)return put(n,"text",n.data,x=>{n.data=x});if(n.nodeType!==1||/^(SCRIPT|STYLE)$/.test(n.tagName)||n.id==="lang")return;
  for(const a of ATTR)if(n.hasAttribute(a))put(n,a,n.getAttribute(a),x=>n.setAttribute(a,x));for(const c of n.childNodes)walk(c)};
const paint=()=>{SAY=on?cn:x=>x;document.documentElement.lang=on?"zh-Hans":"zh-Hant";const b=$("#lang");b.textContent=on?"繁":"简";b.title=b.ariaLabel=on?"切換成繁體":"切换成简体";walk(document.body)};
new MutationObserver(l=>{for(const m of l)if(m.type==="childList")m.addedNodes.forEach(walk);else walk(m.target)}).observe(document.body,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:ATTR});
$("#lang").onclick=()=>{on=!on;WEB.put("cn",on);paint()};paint();
}
/* ---------- 切換使用者：資料都在這個瀏覽器，換人就重新載入 ---------- */
const setUser=u=>{WEB.put("user",u);location.reload()};
{
$("#user").onchange=act(async()=>{const u=$("#user").value;if(state.status==="running"&&!await ask("正在找種子，切換使用者會先停下來。之後切回來再按「開始找種子」，會接著找。要切換嗎？"))return $("#user").value=ME;await api("wish/save",{wish:WISH});await saveDraft(true);setUser(u)});
$("#deluser").hidden=ME==="我";$("#deluser").onclick=act(async()=>{if(await ask(`要刪除「${ME}」嗎？\n他的清單、紀錄和進度都會刪掉，不能復原。`)){await api("user/delete");location.reload()}});
}
/* ---------- 網頁版多出來的：貼上文字、範例、運算方式 ---------- */
{
const put=list=>act(async()=>{R.fill(list,5);await saveDraft(true)})();
/* 完整名稱優先；只寫一部分時，剛好符合一條才算數 */
const full=t=>{const L=listOf(kindOf(source())),q=plain(t),plus=/[+＋]\s*\d\s*$/.test(t),a=L.find(n=>plain(n)===q&&/＋[１２３４]$/.test(n)===plus);if(a)return a;const m=L.filter(n=>plain(n).includes(q));return q&&m.length===1?m[0]:null};
$("#pasteopen").onclick=e=>{const o=$("#pastebox").hidden;$("#pastebox").hidden=!o;e.target.setAttribute("aria-expanded",o);if(o)$("#ptext").focus()};
$("#demo").onclick=()=>{drawSrc("小壺普通");put(WEB.demo);$("#pmsg").textContent="範例的答案是 0xC687D78E、位置 4,943"};
$("#pgo").onclick=()=>{const out=[],no=[];
  for(const l of $("#ptext").value.split("\n")){const m=l.normalize("NFKC").match(/^\s*(?:第?\s*\d+\s*[顆颗]?\s*[.、):]\s*)?(紅|红|藍|蓝|黃|黄|綠|绿)\s*色?\s*[|/,、:]\s*(.+)$/);if(!m)continue;
    out.push({color:{红:"紅",蓝:"藍",黄:"黃",绿:"綠"}[m[1]]||m[1],affixes:m[2].split(/\s*[|/]\s*/).filter(Boolean).slice(0,3).map(x=>{const f=full(x);if(!f)no.push(x);return f||""})})}
  if(!out.length)return $("#pmsg").textContent="讀不到遺物，每行要像「綠｜詞條｜詞條」";
  put(out.slice(0,20));$("#pmsg").textContent=`填入 ${out.length} 顆`+(no.length?`，認不出：${no.join("、")}`:"，請核對")};
/* 第一次用照片要先下載辨識檔 */
$("#photorow").append(el("span",{className:"mut small",textContent:"照片只在你的裝置裡辨識，不會上傳。第一次要下載約 16 MB"}));
PHOTO.onload(p=>{for(const s of [$("#pstat"),$(".fix .photo+span")])if(s&&/^(辨|下|识)/.test(s.textContent))s.textContent=p<100?`下載辨識檔 ${p}%，只有第一次需要`:"辨識中…"});
document.querySelector("[data-tab=set]").addEventListener("click",()=>{$("#gpunote").textContent=WEB.gpuNote()});
$("#cpu").checked=WEB.get("cpu",false);$("#cpu").onchange=e=>WEB.put("cpu",e.target.checked);
}
