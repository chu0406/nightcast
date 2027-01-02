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
/* ---------- 複製給 AI 找種子：AI 只找種子，使用者把種子和位置填回網頁，再選遺物、排路線 ---------- */
{
const ZIP="https://github.com/chu0406/nightcast/archive/refs/heads/main.zip",POOL={小壺普通:"小壺",小壺深夜:"小壺深夜",收藏家新:"新",收藏家舊:"舊",收藏家深夜:"收藏家深夜",小壺普通舊:"小壺舊",小壺深夜舊:"小壺深夜舊",收藏家深夜舊:"收藏家深夜舊"};
const stop=()=>source().startsWith("小壺")?"停在小壺商品列表":"停在收藏家看板";      // 和上方欄位的選項同一個寫法
/* 指令直接寫在提示詞裡，AI 不用讀 AGENTS.md，比較省額度。改了 cli.py scan 的參數，這裡也要跟著改 */
function prompt(relics){const demo=WEB.isDemo(source(),relics),stock=demo?0:Math.round(+$("#stock").value),odd=!demo&&$("#odd").checked,name=SRC.find(x=>x[0]===source())[1].replace("（至 1.02）","");
  const cmd=["python3 cli.py",...(demo||D.flip===141&&D.jar===69?[]:[`--flip ${D.flip} --jar ${D.jar}`]),"scan work/遺物.txt --minutes 0.8",...(odd?["--window 0 9000"]:[]),...(stock>0?[`--stock ${stock}`]:[])].join(" ");
  return SAY(["請解壓縮我上傳的 ZIP，在雲端環境實際執行裡面的 cli.py，幫我找《黑夜君臨》的種子。不用讀 AGENTS.md 和原始碼，照下面做就好。不能執行就直接說，不要自己推算。","",
    `1. 在 cli.py 所在的資料夾建立 work 資料夾，把下面內容存成 work/遺物.txt。這是我照順序買到的 ${relics.length} 顆「${name}」（${isOld(source())?"有":"沒有"}「至 1.02」小字）：`,"```",`池: ${POOL[source()]}`,
    ...relics.map(r=>[r.color,...r.affixes.filter(Boolean).map(short)].join(" | ")),"```","",
    "2. 執行：","```",cmd,"```","結束代碼是 3，代表時間到還沒找完：再執行同一行，會接著算，一直重複到印出種子，或說沒有找到。其他錯誤就把訊息告訴我。","",
    "3. 找到後只要照這個格式回答，不用找目標遺物，也不用排路線：","種子：0x________","位置：____（用印出的「關掉抽獎結果後的位置」，不是第一顆的位置）",stop(),"",
    "如果候選超過一個，或是沒有找到，請直接告訴我。"].join("\n"))+(SAY("體")==="体"?"用简体中文回答。":"")}
/* 有些內建瀏覽器不給用剪貼簿，改用舊方法；再不行就讓使用者自己選取 */
async function copy(text){try{await navigator.clipboard.writeText(text);return true}catch{}
  const t=el("textarea",{value:text,readOnly:true,style:"position:fixed;top:0;opacity:0"});document.body.append(t);t.select();t.setSelectionRange(0,text.length);let ok=false;try{ok=document.execCommand("copy")}catch{}t.remove();return ok}
$("#aicopy").onclick=act(async()=>{const {relics,doubts}=R.check();if(relics.length<NEED())throw new Error(`先在上面填好遺物，至少要 ${NEED()} 顆，而且要一次買完`);
  WEB.relicText(source(),relics);      // 和「開始找種子」同一套檢查：詞條、條數要和選的原石對得上
  if(doubts&&!await ask(`還有 ${doubts} 個黃框沒改過，都核對過了嗎？`))return;
  const text=prompt(relics),ok=await copy(text),d=el("dialog",{id:"aibox"}),t=el("textarea",{value:text,readOnly:true,ariaLabel:"提示詞"});
  d.append(el("h2",{textContent:ok?"已複製，還差 ZIP 要給 AI":"請自己複製下面的文字"}),
    el("ol",{style:"padding-left:22px;margin:0 0 14px"},
      el("li",{},el("a",{href:ZIP,textContent:"下載 Nightcast ZIP"}),"，不用解壓縮。AI 要靠它計算，只貼文字不行。"),
      el("li",{},"用 AI 的網頁版開新對話，上傳 ZIP，貼上文字送出。抽到的遺物都填好了。目前只有",el("a",{href:"https://claude.ai/new",target:"_blank",rel:"noopener",textContent:"免費版 Claude"}),"測試通過。"),
      el("li",{textContent:`AI 找到後，回到這裡按最上面的「${SES.seed?"修改":"我已經知道種子"}」，填入種子和位置，選「${stop()}」，再按「套用」。`}),
      el("li",{textContent:"接著就能在這裡選遺物、排路線。"})),
    el("p",{className:"mut small",style:"margin:0 0 6px",textContent:"AI 要算幾十秒到十幾分鐘，看運氣。電腦或較快的手機，直接按「開始找種子」通常更快。"}),
    el("p",{className:"warn small",style:"margin:0 0 12px",textContent:"填好之前，遊戲停在結果畫面，不要動也不要關。"}),
    el("details",{open:!ok},el("summary",{className:"small",textContent:"看複製的內容"}),t),
    el("div",{className:"row",style:"justify-content:flex-end;margin-top:12px"},el("button",{className:"go",textContent:"知道了",onclick:()=>d.close()})));
  d.onclose=()=>d.remove();document.body.append(d);d.showModal()});
}
/* ---------- 更新日誌：內容在 web/log.txt ---------- */
$("#logopen").onclick=()=>$("#log").showModal();$("#logclose").onclick=()=>$("#log").close();
/* ---------- 作者的話：內容在 web/letter.html，只在台灣時間 2027/1/3～1/9 出現，關掉後同一個瀏覽器不再跳出 ---------- */
{
const d=$("#letter"),now=Date.now();
d.onclose=()=>WEB.put("letter",1);$("#letterclose").onclick=()=>d.close();
if(now>=Date.parse("2027-01-03T00:00+08:00")&&now<Date.parse("2027-01-10T00:00+08:00")&&!WEB.get("letter",0))d.showModal();
}
