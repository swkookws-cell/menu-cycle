#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_hub.py — 단계 요약 카드 보드 + 펼침 상세 모달 허브 생성

- 각 단계(stage_*.html) 조각에서 목적/트리거/핵심액션/완료기준(criteria),
  점검 항목(stage-check), 산출 문서 링크(doc-link)를 파싱한다.
- 페이즈별 칸(컬럼)에 단계 요약 카드를 배치한 보드 + 상단 진행 타임라인을 그린다.
- 카드를 클릭하면 해당 단계가 모달로 펼쳐져 상세(목적·트리거·핵심액션·완료기준
  + 점검 항목 + 원칙 + 관련 문서)가 보인다. 단일 자립 HTML(서버·iframe 불필요).
- 보조로 각 단계의 단독 HTML(단계_{s}_{이름}.html)도 함께 생성한다.

사용법:
  python build_hub.py --frag-dir DIR --shell _shell.html --out 허브.html \
                      --stages 1-1,2-1 --brand 브랜드 --menu 메뉴
"""
import argparse, os, re, json

PHASE_OF={"1-1":1,"2-1":2,"2-2":2,"3-1":3,"3-2":3,"4-1":4,"4-2":4,"5-1":5,"5-2":5,"6-1":6}
ORDER=["1-1","2-1","2-2","3-1","3-2","4-1","4-2","5-1","5-2","6-1"]
NAMES={"1-1":"컨셉기획","2-1":"시제품","2-2":"원가검토","3-1":"경영진시연","3-2":"도입게이트",
       "4-1":"레시피표준화","4-2":"매뉴얼화","5-1":"매장교육","5-2":"메뉴도입","6-1":"출시후점검"}
PHASE_META={  # 페이즈: (제목, 부제, 보드 라벨)
 1:("기획","시장성·컨셉 검토 후 방향 확정","컨셉·시장성 정의"),
 2:("개발","시제품 구현 + 원가·수율 검증","시제품·원가 검증"),
 3:("검증","경영진 시연 후 도입 결정","경영진 시연 → 도입 결정"),
 4:("표준화","레시피 규격화 + 매장 매뉴얼 문서화","레시피·매뉴얼 규격화"),
 5:("도입","매장 교육 후 판매 개시","교육 후 판매 개시"),
 6:("점검","출시 후 실판매 점검·판정","실판매 점검·후속 판정")}
SUBTITLE={
 "1-1":"시장성과 방향성을 검증해 개발 리스크를 줄이는 단계",
 "2-1":"컨셉을 매장 재현 가능한 시제품으로 구현하는 단계",
 "2-2":"수율 반영 원가율이 목표를 충족하는지 검증하는 단계",
 "3-1":"경영진 시연으로 맛·사업성을 판단해 도입 근거를 확보하는 단계",
 "3-2":"도입·보완·폐기를 판정하는 stop 게이트",
 "4-1":"누가 조리해도 동일 품질이 나오도록 규격화하는 단계",
 "4-2":"매장 배포용 교육·점검 기준 문서를 만드는 단계",
 "5-1":"매장 직원이 표준대로 조리하도록 교육·실습하는 단계",
 "5-2":"판매를 개시하고 전 매장에 반영하는 단계",
 "6-1":"도입 후 실판매·품질·반응을 점검해 유지/개선/단종을 판정하는 단계"}
PRINCIPLE={
 "1-1":"기획 단계에서 \"무엇이 잘못될 수 있는가\"라는 리스크 가설을 미리 세워두면 이후 단계의 의사결정이 빨라지고 폐기 비용이 줄어듭니다.",
 "2-1":"손맛·화력에 의존한 레시피는 매장에서 편차가 커집니다. 처음부터 매장 조건(설비·인력·시간)을 전제로 개발하세요.",
 "2-2":"구매 단가만으로 원가율을 잡으면 손질 로스가 빠져 실제 원가가 과소 추정됩니다. 가식부 수율을 반드시 반영하세요.",
 "3-1":"시연은 시제품 개발과 분리된 별도 자리입니다. 자체 시식으로 완성도를 충분히 끌어올린 뒤 경영진 시연에 올리세요.",
 "3-2":"\"일단 내보내고 고치자\"는 매장 혼선·재교육·클레임 비용을 키웁니다. 게이트는 형식이 아니라 실제 stop 권한이어야 합니다.",
 "4-1":"작업 효율과 보관 표준(배치 계량·정리 방식)을 레시피와 함께 규격화하면 매장 운영 부담이 줄어듭니다.",
 "4-2":"글보다 \"보고 따라 하는\" 사진·영상이 매장 재현율을 높입니다.",
 "5-1":"신메뉴 도입은 \"문서 배포 + 현장 교육\"을 한 세트로 처리해야 정착률이 높습니다.",
 "5-2":"도입일·가격·구성은 단일 커뮤니케이션 창구로 일원화해 매장별 혼선을 막습니다.",
 "6-1":"출시는 끝이 아니라 점검의 시작입니다. 실데이터로 판정하고, 잘된 것·아쉬운 것을 다음 개발의 입력값으로 남기세요."}

def read(p):
    with open(p,encoding="utf-8") as f: return f.read()
def stage_filename(s): return f"단계_{s}_{NAMES[s]}.html"
def strip_tags(x):
    x=re.sub(r"<[^>]+>","",x or "")
    x=x.replace("&amp;","&").replace("&lt;","<").replace("&gt;",">").replace("&quot;",'"').replace("&nbsp;"," ")
    return re.sub(r"\s+"," ",x).strip()

def parse_stage(html,s):
    name=re.search(r'class="stage-name">(.*?)</div>',html,re.S)
    crit=[]
    for lab,val in re.findall(r'class="crit-label">(.*?)</div>\s*<div class="crit-val">(.*?)</div>',html,re.S):
        crit.append({"label":strip_tags(lab),"val":strip_tags(val)})
    checks=[]
    for st,lab in re.findall(r'<span class="ck (on|off)"[^>]*>.*?</span>\s*<span class="label">(.*?)</span>',html,re.S):
        checks.append({"t":strip_tags(lab).lstrip("★ ").rstrip(" ★"),"done":st=="on"})
    hrefs=re.findall(r'class="doc-link" href="([^"]+)"',html)
    titles=re.findall(r'class="dl-title">(.*?)</div>',html,re.S)
    docs=[{"href":h,"title":strip_tags(t)} for h,t in zip(hrefs,titles)]
    badge=re.search(r'stage-score-badge[^>]*>(.*?)</span>',html,re.S)
    return {"s":s,"num":s,"name":strip_tags(name.group(1)) if name else NAMES[s],
            "phase":PHASE_OF[s],"subtitle":SUBTITLE.get(s,""),"principle":PRINCIPLE.get(s,""),
            "badge":strip_tags(badge.group(1)) if badge else "",
            "crit":crit,"checks":checks,"docs":docs,"page":stage_filename(s)}

def main():
    here=os.path.dirname(os.path.abspath(__file__))
    ap=argparse.ArgumentParser()
    ap.add_argument("--frag-dir",default=os.path.join(here,"fragments"))
    ap.add_argument("--shell",default=os.path.join(here,"_shell.html"))
    ap.add_argument("--out",default=os.path.join(os.getcwd(),"개발사이클_허브.html"))
    ap.add_argument("--stages",default="")
    ap.add_argument("--brand",default="브랜드"); ap.add_argument("--menu",default="메뉴")
    ap.add_argument("--done",default="")  # 완료 단계(쉼표). 미지정=전부 대기(로드맵)
    args=ap.parse_args()

    stages=[s.strip() for s in args.stages.split(",") if s.strip()] if args.stages.strip() else \
           [s for s in ORDER if os.path.exists(os.path.join(args.frag_dir,f"stage_{s}.html"))]
    stages.sort(key=lambda s:ORDER.index(s) if s in ORDER else 99)

    shell=read(args.shell)
    css=re.search(r"<style>.*?</style>",shell,re.S); css=css.group(0) if css else ""
    toggle=""
    for m in re.finditer(r"<script>(.*?)</script>",shell,re.S):
        if "toggleStage" in m.group(1): toggle="<script>"+m.group(1)+"</script>"; break
    tb_path=os.path.join(here,"doc_toolbar.js")
    toolbar=read(tb_path) if os.path.exists(tb_path) else ""
    out_dir=os.path.dirname(os.path.abspath(args.out)); os.makedirs(out_dir,exist_ok=True)
    hub_name=os.path.basename(args.out)

    data=[]
    for s in stages:
        frag=read(os.path.join(args.frag_dir,f"stage_{s}.html"))
        data.append(parse_stage(frag,s))
        # 단독 단계 HTML
        ph=PHASE_OF.get(s); ph_path=os.path.join(args.frag_dir,f"phase_{ph}.html")
        phase_html=read(ph_path) if os.path.exists(ph_path) else ""
        # 단독 페이지: 펼친 채 고정(접기 제거)
        frag_open=frag.replace('onclick="toggleStage(this)"','')
        open_css=("<style>.stage-body{display:block!important}.stage-card-header{cursor:default!important}"
                  ".chevron{display:none!important}.stage-card-header:hover{background:transparent}"
                  ".cyc-topbar{position:sticky;top:0;z-index:200;display:flex;align-items:center;justify-content:space-between;gap:12px;background:#0a1b2e;padding:8px 18px;}"
                  ".cyc-topbar .cyc-toolbar{position:static!important;background:transparent!important;box-shadow:none!important;padding:0!important;}"
                  ".back-btn{color:#fff;text-decoration:none;font-weight:800;font-size:13px;background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.3);border-radius:8px;padding:7px 14px;white-space:nowrap;}"
                  ".back-btn:hover{background:rgba(255,255,255,.24);}"
                  "@media print{.cyc-topbar{display:none!important;}}</style>")
        doc=("<!DOCTYPE html><html lang=\"ko\"><head><meta charset=\"UTF-8\">"
             "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\">"
             f"<title>{args.brand} · {NAMES[s]} ({s})</title>{css}{open_css}</head>"
             f"<body><div class=\"cyc-topbar\"><a class=\"back-btn\" href=\"{hub_name}\">← 사이클 목록으로 돌아가기</a>"
             "<div class=\"cyc-toolbar\" id=\"docToolbar\"></div></div>"
             f"<div class=\"wrap\" style=\"padding-top:18px\">{phase_html}{frag_open}</div>"
             f"<script>\n{toolbar}\n</script>"
             "</body></html>")
        with open(os.path.join(out_dir,stage_filename(s)),"w",encoding="utf-8") as f: f.write(doc)

    done=set([x.strip() for x in args.done.split(",") if x.strip()])
    present=[d["s"] for d in data]
    active=next((s for s in ORDER if s in present and s not in done), None)
    def status_of(s): return "done" if s in done else ("active" if s==active else "pending")
    for d in data: d["status"]=status_of(d["s"])
    active_phase=PHASE_OF.get(active) if active else None
    phases_present=[]
    for ph in [1,2,3,4,5,6]:
        ps=[d for d in data if d["phase"]==ph]
        if ps: phases_present.append((ph,ps))

    # 상단 타임라인 (페이즈)
    tl=[]
    for idx,(ph,ps) in enumerate(phases_present):
        if idx>0:
            prev_done=all(d["s"] in done for d in phases_present[idx-1][1])
            tl.append(f'<div class="tl-conn{" done" if prev_done else ""}"></div>')
        st="done" if all(d["s"] in done for d in ps) else "pending"
        if ph==active_phase: st="active"
        t,sub,_=PHASE_META[ph]
        tl.append(f'<div class="tl-node {st}"><div class="tl-dot">{ph}</div>'
                  f'<div class="tl-title">{t}</div><div class="tl-sub">{sub}</div></div>')
    timeline="".join(tl)

    # 보드 (페이즈 컬럼 + 단계 카드)
    cols=[]
    for ph,ps in phases_present:
        t,_,lab=PHASE_META[ph]
        active_col=" active" if ph==active_phase else ""
        cards=[]
        for d in ps:
            rows="".join(
                f'<div class="sum-row"><span class="sum-k">{c["label"]}</span>'
                f'<span class="sum-v">{c["val"]}</span></div>' for c in d["crit"])
            st=d["status"]
            blab={"done":"✅ 완료","active":"▶ 진행 중","pending":"⏳ 대기"}[st]
            cards.append(
                f'<div class="scard {st}" onclick="openStage(\'{d["s"]}\')" data-s="{d["s"]}">'
                f'<div class="scard-top"><span class="snum">{d["num"]}</span><span class="sbadge {st}">{blab}</span></div>'
                f'<div class="sname">{d["name"]}</div>{rows}'
                f'<div class="scard-foot">세부 매뉴얼 ›</div></div>')
        cols.append(f'<div class="phase-col{active_col}"><div class="phase-bar">'
                    f'<div class="pb-no">{ph:02d} {t}</div><div class="pb-sub">{lab}</div></div>'
                    f'<div class="cards">{"".join(cards)}</div></div>')
    board="".join(cols)

    STAGES=json.dumps(data,ensure_ascii=False)
    hub=f"""<!DOCTYPE html><html lang="ko"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{args.brand} — {args.menu} 메뉴개발 사이클</title>
<style>
:root{{--ink:#1f2733;--muted:#6b7280;--line:#e5e7eb;--navy:#102a43;--navy2:#1d3a5f;--red:#cf2e2e;--gold:#c8a24a;--bg:#f4f5f7;--soft:#eef2f7;}}
*{{box-sizing:border-box;}}
body{{margin:0;background:var(--bg);color:var(--ink);font-family:"Pretendard","Apple SD Gothic Neo","Malgun Gothic",sans-serif;line-height:1.6;}}
.hd{{background:var(--navy);color:#fff;padding:26px 34px 22px;}}
.hd .ey{{font-size:12px;letter-spacing:.14em;color:var(--gold);font-weight:800;text-transform:uppercase;}}
.hd h1{{margin:6px 0 6px;font-size:26px;font-weight:900;}}
.hd .meta{{font-size:13px;color:#c5d3e2;}}
/* 타임라인 */
.timeline{{display:flex;align-items:flex-start;gap:0;overflow-x:auto;padding:26px 34px 8px;background:#fff;border-bottom:1px solid var(--line);}}
.tl-node{{display:flex;flex-direction:column;align-items:center;text-align:center;min-width:150px;flex:1;}}
.tl-dot{{width:54px;height:54px;border-radius:50%;background:var(--navy);color:#fff;display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:900;}}
.tl-node.pending .tl-dot{{background:#c3ccd6;}}
.tl-node.active .tl-dot{{background:var(--red);box-shadow:0 0 0 6px rgba(207,46,46,.15);}}
.tl-title{{font-size:16px;font-weight:800;margin-top:10px;}}
.tl-sub{{font-size:12px;color:var(--muted);margin-top:3px;max-width:160px;}}
.tl-conn{{height:4px;background:#c3ccd6;flex:1;min-width:30px;margin-top:25px;}}
.tl-conn.done{{background:var(--navy);}}
/* 보드 */
.board{{display:flex;gap:16px;overflow-x:auto;padding:22px 34px 40px;align-items:flex-start;}}
.phase-col{{min-width:300px;max-width:330px;flex:0 0 auto;}}
.phase-bar{{background:var(--navy);color:#fff;border-radius:12px;padding:14px 18px;margin-bottom:14px;}}
.phase-col.active .phase-bar{{background:var(--red);}}
.pb-no{{font-size:17px;font-weight:900;}}
.pb-sub{{font-size:12px;color:#c5d3e2;margin-top:2px;}}
.phase-col.active .pb-sub{{color:#ffd9d9;}}
.cards{{display:flex;flex-direction:column;gap:14px;}}
.scard{{background:#fff;border:1px solid var(--line);border-radius:14px;padding:16px 18px;cursor:pointer;box-shadow:0 1px 4px rgba(0,0,0,.06);transition:.15s;}}
.scard:hover{{border-color:var(--navy2);box-shadow:0 6px 18px rgba(16,42,67,.12);transform:translateY(-2px);}}
.scard.pending{{opacity:.62;}}
.scard.active{{border-color:var(--red);box-shadow:0 0 0 2px rgba(207,46,46,.15);}}
.scard-top{{margin-bottom:8px;display:flex;align-items:center;gap:8px;}}
.snum{{background:var(--red);color:#fff;font-size:12px;font-weight:800;padding:3px 10px;border-radius:6px;letter-spacing:.03em;}}
.sbadge{{margin-left:auto;font-size:10.5px;font-weight:800;padding:2px 9px;border-radius:999px;}}
.sbadge.done{{background:#dcfce7;color:#14532d;}} .sbadge.active{{background:#fee2e2;color:#b91c1c;}} .sbadge.pending{{background:#eef0f3;color:#6b7280;}}
.sname{{font-size:16px;font-weight:900;margin-bottom:10px;}}
.sum-row{{display:flex;gap:9px;padding:5px 0;border-top:1px dashed var(--line);font-size:12.5px;}}
.sum-row:first-of-type{{border-top:none;}}
.sum-k{{flex:none;width:58px;font-weight:800;color:var(--red);position:relative;padding-left:12px;}}
.sum-k::before{{content:"";position:absolute;left:0;top:7px;width:6px;height:6px;border-radius:50%;background:var(--red);}}
.sum-v{{flex:1;color:#374151;}}
.scard-foot{{margin-top:12px;text-align:right;font-size:12.5px;font-weight:700;color:var(--navy2);}}
/* 모달 */
.ov{{position:fixed;inset:0;background:rgba(15,30,50,.55);display:none;align-items:flex-start;justify-content:center;padding:40px 16px;overflow-y:auto;z-index:100;}}
.ov.on{{display:flex;}}
.modal{{background:#fff;border-radius:16px;max-width:920px;width:100%;box-shadow:0 20px 60px rgba(0,0,0,.35);overflow:hidden;}}
.modal-hd{{background:var(--navy);color:#fff;padding:24px 30px;position:relative;}}
.modal-hd .tag{{display:inline-block;background:var(--red);color:#fff;font-size:12px;font-weight:800;padding:3px 11px;border-radius:6px;margin-bottom:10px;}}
.modal-hd h2{{margin:0 0 6px;font-size:24px;font-weight:900;}}
.modal-hd .sub{{font-size:13.5px;color:#c5d3e2;}}
.modal-x{{position:absolute;top:20px;right:22px;width:38px;height:38px;border-radius:50%;border:none;background:rgba(255,255,255,.16);color:#fff;font-size:18px;cursor:pointer;}}
.modal-x:hover{{background:rgba(255,255,255,.3);}}
.modal-bd{{padding:24px 30px 30px;}}
.crit-card{{background:var(--soft);border-radius:12px;padding:18px 20px;display:grid;grid-template-columns:1fr 1fr;gap:16px 26px;margin-bottom:22px;}}
.crit-it .k{{font-size:12.5px;font-weight:800;color:var(--red);position:relative;padding-left:13px;margin-bottom:3px;}}
.crit-it .k::before{{content:"";position:absolute;left:0;top:6px;width:7px;height:7px;border-radius:50%;background:var(--red);}}
.crit-it .v{{font-size:13.5px;color:#374151;}}
.modal-bd h3{{font-size:16px;font-weight:900;margin:6px 0 12px;display:flex;align-items:center;gap:8px;}}
.chk{{list-style:none;margin:0 0 22px;padding:0;}}
.chk li{{display:flex;gap:11px;align-items:flex-start;padding:10px 2px;border-bottom:1px solid var(--line);font-size:14px;}}
.chk li .box{{flex:none;width:18px;height:18px;border:2px solid #c3ccd6;border-radius:5px;margin-top:2px;}}
.chk li .box.on{{background:var(--navy);border-color:var(--navy);color:#fff;display:flex;align-items:center;justify-content:center;font-size:12px;font-weight:900;line-height:1;}}
.chk li .ck-done{{color:#374151;}}
.chk-count{{font-size:12px;font-weight:800;color:#fff;background:var(--navy);border-radius:999px;padding:2px 10px;margin-left:4px;}}
.principle{{background:#fff7ed;border:1px solid #fed7aa;border-left:4px solid var(--gold);border-radius:0 10px 10px 0;padding:14px 16px;font-size:13.5px;margin-bottom:18px;}}
.principle b{{color:#b45309;}}
.docs{{display:flex;flex-wrap:wrap;gap:10px;}}
.docs a{{display:inline-flex;align-items:center;gap:7px;text-decoration:none;background:var(--navy);color:#fff;font-size:13px;font-weight:700;padding:9px 15px;border-radius:9px;}}
.docs a.ghost{{background:#fff;color:var(--navy);border:1.5px solid var(--navy);}}
.docs a:hover{{opacity:.9;}}
@media(max-width:640px){{.crit-card{{grid-template-columns:1fr;}}.tl-sub{{display:none;}}}}
</style></head>
<body>
<header class="hd"><div class="ey">MENU DEVELOPMENT CYCLE · 인생푸드 F&amp;B</div>
<h1>{args.brand} — {args.menu}</h1>
<div class="meta">단계 요약 보드 · 카드를 클릭하면 상세가 펼쳐집니다 · 완료 {', '.join([s for s in ORDER if s in done]) if done else '-'}{(' · 진행 중 '+active) if active else ''}</div></header>
<div class="timeline">{timeline}</div>
<div class="board">{board}</div>

<div class="ov" id="ov" onclick="if(event.target===this)closeStage()">
  <div class="modal" id="modal"></div>
</div>

<script>
var STAGES={STAGES};
var PHNAME={{1:"기획",2:"개발",3:"검증",4:"표준화",5:"도입",6:"점검"}};
function esc(s){{return String(s==null?"":s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");}}
function openStage(sid){{
  var d=STAGES.filter(function(x){{return x.s===sid;}})[0]; if(!d)return;
  var crit=d.crit.map(function(c){{return '<div class="crit-it"><div class="k">'+esc(c.label)+'</div><div class="v">'+esc(c.val)+'</div></div>';}}).join("");
  var done=d.checks.filter(function(c){{return c.done;}}).length;
  var chk=d.checks.map(function(c){{return '<li><span class="box'+(c.done?' on':'')+'">'+(c.done?'✓':'')+'</span><span'+(c.done?' class="ck-done"':'')+'>'+esc(c.t)+'</span></li>';}}).join("");
  var docs=d.docs.map(function(x){{return '<a href="'+x.href+'" target="_blank">📄 '+esc(x.title)+'</a>';}}).join("");
  docs+='<a class="ghost" href="'+d.page+'">🗔 '+esc(d.name)+' 자세히</a>';
  document.getElementById("modal").innerHTML=
    '<div class="modal-hd"><button class="modal-x" onclick="closeStage()">✕</button>'
    +'<span class="tag">'+esc(d.num)+' · '+esc(PHNAME[d.phase])+'</span>'
    +'<h2>'+esc(d.name)+'</h2><div class="sub">'+esc(d.subtitle)+'</div></div>'
    +'<div class="modal-bd"><div class="crit-card">'+crit+'</div>'
    +'<h3>📋 점검 항목 <span class="chk-count">'+done+' / '+d.checks.length+' 완료</span></h3><ul class="chk">'+chk+'</ul>'
    +(d.principle?'<div class="principle">📌 <b>원칙</b> · '+esc(d.principle)+'</div>':'')
    +'<h3>📑 관련 문서</h3><div class="docs">'+docs+'</div></div>';
  document.getElementById("ov").classList.add("on");document.body.style.overflow="hidden";
}}
function closeStage(){{document.getElementById("ov").classList.remove("on");document.body.style.overflow="";}}
document.addEventListener("keydown",function(e){{if(e.key==="Escape")closeStage();}});
</script>
</body></html>"""
    with open(args.out,"w",encoding="utf-8") as f: f.write(hub)
    print(f"hub -> {args.out}")
    print("stages:", ", ".join(stages))

if __name__=="__main__":
    main()
