/* ---------- 網頁版多出來的：貼上文字、範例、運算方式 ---------- */
{
const fold=t=>[...plain(t).toUpperCase().replace(/专注值|專注值/g,"FP")].map(c=>ENGINE.fold[c]||c).join(""),put=list=>act(async()=>{R.fill(list,5);await saveDraft(true)})();
/* 完整名稱優先；只寫一部分時，剛好符合一條才算數 */
const full=t=>{const L=listOf(kindOf(source())),q=fold(t),plus=/[+＋]\s*\d\s*$/.test(t),a=L.find(n=>fold(n)===q&&/＋[１２３４]$/.test(n)===plus);if(a)return a;const m=L.filter(n=>fold(n).includes(q));return q&&m.length===1?m[0]:null};
$("#pasteopen").onclick=e=>{const o=$("#pastebox").hidden;$("#pastebox").hidden=!o;e.target.setAttribute("aria-expanded",o);if(o)$("#ptext").focus()};
$("#demo").onclick=()=>{drawSrc("小壺普通");put(WEB.demo);$("#pmsg").textContent="範例的答案是 0xC687D78E、位置 4,943"};
$("#pgo").onclick=()=>{const out=[],no=[];
  for(const l of $("#ptext").value.split("\n")){const m=l.normalize("NFKC").match(/^\s*(?:第?\s*\d+\s*[顆颗]?\s*[.、):]\s*)?(紅|红|藍|蓝|黃|黄|綠|绿)\s*色?\s*[|/,、:]\s*(.+)$/);if(!m)continue;
    out.push({color:{红:"紅",蓝:"藍",黄:"黃",绿:"綠"}[m[1]]||m[1],affixes:m[2].split(/\s*[|/]\s*/).filter(Boolean).slice(0,3).map(x=>{const f=full(x);if(!f)no.push(x);return f||""})})}
  if(!out.length)return $("#pmsg").textContent="讀不到遺物，每行要像「綠｜詞條｜詞條」";
  put(out.slice(0,20));$("#pmsg").textContent=`填入 ${out.length} 顆`+(no.length?`，認不出：${no.join("、")}`:"，請核對")};
document.querySelector("[data-tab=set]").addEventListener("click",()=>{$("#gpunote").textContent=WEB.gpuNote()});
$("#cpu").checked=WEB.get("cpu",false);$("#cpu").onchange=e=>WEB.put("cpu",e.target.checked);
}
