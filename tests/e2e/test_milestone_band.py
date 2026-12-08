"""マイルストーン帯（#26）：ラベルはヘッダの専用帯に描き、ガント行には点線のみ（WBS行に重ならない）。
   展開/折りたたみ（localStorage 記憶）・幅の実測・左右ヘッダ高さの一致（時間/進捗/構造）を検証。"""
from playwright.sync_api import sync_playwright
from common import VIEWER, check, finish, new_page, load_test_json, leaf

MANY = load_test_json("正常_マイルストーン多数.json")
NO_MS = {"projects": [{"name": "P", "milestones": [], "tasks": [leaf("1", "作業", "佐藤", "2026-06-01", "2026-06-10")]}]}
ASCII = {"projects": [{"name": "P", "milestones": [{"date": "2026-06-20", "label": "Release v1.0 (API freeze)", "color": "#0072b2"}],
                       "tasks": [leaf("1", "作業", "佐藤", "2026-06-01", "2026-07-10")]}]}

GEOM = """()=>{const r=e=>e?e.getBoundingClientRect():null;
  const lh=r(document.getElementById('leftHead')), rh=r(document.getElementById('rightHead'));
  const l0=r(document.querySelector('#leftRows .lrow')), g0=r(document.querySelector('#grows .grow,#strows .grow,#progbody .prw'));
  return {lh:lh.height, rh:rh.height, ltop:l0&&l0.top, gtop:g0&&g0.top};}"""
BAND = """()=>{const b=document.getElementById('msband');
  if(!b)return null;
  const g=[...b.querySelectorAll('g')].map(x=>{const rc=x.querySelector('rect'),tx=x.querySelector('text');
    return {x:+rc.getAttribute('x'),y:+rc.getAttribute('y'),w:+rc.getAttribute('width'),
            text:tx?tx.textContent:'',title:x.querySelector('title').textContent};});
  return {h:b.getBoundingClientRect().height, g, lines:b.querySelectorAll('line').length};}"""


def aligned(pg, tag):
    g = pg.evaluate(GEOM)
    check(abs(g["lh"] - g["rh"]) < 0.5, f"{tag}: 左右ヘッダ高さが一致 左={g['lh']} 右={g['rh']}")
    check(g["ltop"] is not None and abs(g["ltop"] - g["gtop"]) < 0.5, f"{tag}: 左表とガントの先頭行の位置が一致 左={g['ltop']} 右={g['gtop']}")
    return g


errors = []
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = new_page(b, viewport={"width": 1600, "height": 700})
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(VIEWER)
    pg.evaluate("()=>{try{localStorage.removeItem('wbsMsFold')}catch(e){}}")
    pg.evaluate("d => window.renderData(d)", MANY)

    # --- 展開（既定）：ラベルは帯のみ・オーバーレイには点線だけ ---
    band = pg.evaluate(BAND)
    check(band is not None, "MS帯が時間ビューのヘッダに出る")
    check(pg.eval_on_selector_all("#overlay text", "e=>e.length") == 0, "ガント行のオーバーレイにMSラベル(text)が無い＝WBS行に重ならない")
    check(pg.eval_on_selector_all("#overlay rect:not(.we)", "e=>e.length") == 0, "ガント行のオーバーレイにMSラベル背景(rect)が無い")
    check(pg.eval_on_selector_all("#overlay line", "e=>e.length") == len(MANY["projects"][0]["milestones"]), "ガント行には全MSの点線が残る")
    check(len(band["g"]) == 8 and all(g["text"] == g["title"].split(" ", 1)[1] for g in band["g"]), "展開時は全ラベルが全文表示")
    lanes = {g["y"] for g in band["g"]}
    check(len(lanes) >= 2, f"展開時は近接ラベルが複数レーンに分かれる レーン数={len(lanes)}")
    for y in lanes:                                                         # 同じレーン内でラベルが重ならない
        xs = sorted((g["x"], g["x"] + g["w"]) for g in band["g"] if g["y"] == y)
        check(all(a[1] <= b2[0] for a, b2 in zip(xs, xs[1:])), f"展開: レーン y={y} 内でラベルが重ならない")
    check("(8)" in pg.inner_text("#msHead"), "帯見出しにMS件数 (8)")
    g_open = aligned(pg, "展開")

    # --- 折りたたみ：1段・省略・全文はtitle・localStorage記憶 ---
    pg.click("#msHead"); pg.wait_for_timeout(100)
    band2 = pg.evaluate(BAND)
    check(len({g["y"] for g in band2["g"]}) == 1, "折りたたみ時は1段")
    check(band2["h"] < band["h"], f"折りたたみで帯が低くなる {band['h']}→{band2['h']}")
    xs = sorted((g["x"], g["x"] + g["w"]) for g in band2["g"])
    check(all(a[1] <= b2[0] for a, b2 in zip(xs, xs[1:])), "折りたたみ: ラベル同士が重ならない")
    check(any(g["text"].endswith("…") for g in band2["g"]), "折りたたみ: 収まらないラベルは「…」で省略")
    check(all(g["title"] for g in band2["g"]), "折りたたみ: 全文は title（ツールチップ）に残る")
    check(pg.evaluate("localStorage.getItem('wbsMsFold')") == "1", "折りたたみ状態を localStorage に記憶")
    g_fold = aligned(pg, "折りたたみ")
    check(g_fold["ltop"] < g_open["ltop"], "折りたたみで行が上に詰まる")
    pg.reload(); pg.evaluate("d => window.renderData(d)", MANY)
    check(len({g["y"] for g in pg.evaluate(BAND)["g"]}) == 1, "リロード後も折りたたみ状態が保持される")
    pg.click("#msHead"); pg.wait_for_timeout(100)
    check(pg.evaluate("localStorage.getItem('wbsMsFold')") == "0" and "▼" in pg.inner_text("#msHead"), "再クリックで展開に戻る")

    # --- 進捗/構造ビュー：帯なし・従来の高さで左右一致 ---
    for v in ("progress", "structure"):
        pg.click(f".rtab[data-view={v}]"); pg.wait_for_timeout(100)
        check(pg.query_selector("#msband") is None and pg.query_selector("#msHead") is None, f"{v}: MS帯を出さない")
        g = aligned(pg, v)
        check(abs(g["rh"] - 48) < 0.5, f"{v}: ヘッダ高さは従来どおり 48px 実={g['rh']}")
    pg.click(".rtab[data-view=time]"); pg.wait_for_timeout(100)

    # --- MSなし：帯を出さず従来の高さ ---
    pg.evaluate("d => window.renderData(d)", NO_MS)
    check(pg.query_selector("#msband") is None and pg.query_selector("#msHead") is None, "MSなし: 帯を出さない")
    check(abs(aligned(pg, "MSなし")["rh"] - 48) < 0.5, "MSなし: ヘッダ高さは従来どおり 48px")

    # --- 幅の実測：半角ラベルで箱が文字数×11pxより十分小さい（旧見積りの過大を解消） ---
    pg.evaluate("d => window.renderData(d)", ASCII)
    lbl = ASCII["projects"][0]["milestones"][0]["label"]
    w = pg.evaluate(BAND)["g"][0]["w"]
    tw = pg.evaluate("()=>document.querySelector('#msband text').getComputedTextLength()")
    check(w < len(lbl) * 11 * 0.8, f"半角ラベルの箱幅が実測ベース w={w} 旧見積り={len(lbl) * 11}")
    check(tw <= w, f"実測した箱に文字が収まる 文字幅={tw:.1f} 箱={w}")
    b.close()

finish(errors)
