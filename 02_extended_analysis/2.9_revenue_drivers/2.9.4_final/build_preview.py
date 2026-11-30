"""Build preview.html: the Streamlit page of 2.9.4 as one HTML file, styled like Streamlit (python build_preview.py).

Same functions and texts as app_streamlit.py; step 4 shows the two fixed example apps instead of the sidebar inputs.
Spanish and English are both rendered; the buttons switch between them. Needs internet for plotly.js (CDN).
"""
import html
import json
import re

import functions_final as ff

HERE = ff.HERE


def md(s):
    """The little markdown the texts use: **bold** and *italics*."""
    s = html.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    return re.sub(r"\*(.+?)\*", r"<i>\1</i>", s)


def page(d, lang, figs):
    t, R, fdb = ff.T[lang], ff.headline_numbers(d), ff.fdb

    def fig(f):
        figs.append(json.loads(f.to_json()))
        return f'<div class="plot" data-fig="{len(figs) - 1}"></div>'

    def metrics(items):
        return '<div class="metrics">' + "".join(
            f'<div class="metric"><div class="m-lab">{md(a)}</div><div class="m-val">{md(b)}</div>'
            f'<div class="m-sub">{md(c)}</div></div>' for a, b, c in items) + "</div>"

    rows = "".join(f"<tr><td>{md(t['groups'][g][0])}</td><td>{md(t['groups'][g][1])}</td>"
                   f"<td class='num'>{fdb.fmt(R['groups'][g]['apps'], lang)}</td></tr>" for g in ff.GROUPS)
    m2 = metrics([(t["metric"].format(g=t["groups"][g][0]),
                   t["metric_val"].format(p=round(100 * R["groups"][g]["median_like_earners"])),
                   t["metric_sub"].format(r=fdb.fmt(R["groups"][g]["median_us_ratings"], lang))) for g in ff.GROUPS])
    m3 = metrics([(t[lab], t["auc_val"].format(n=round(10 * R["auc"][key])), t["auc_sub"])
                  for key, lab in [("with_charging", "auc_money"), ("page_only", "auc_page"),
                                   ("genre_only", "auc_genre")]])
    ex = ff.examples(d, lang)
    ex_html = ""
    for key, lab in [("dev", "dev_ex"), ("inv", "inv_ex")]:
        b = ex[key]
        ex_html += (f'<h3>{md(t[lab])}</h3><p><b>{md(b["headline"])}</b></p><ul>'
                    + "".join(f"<li>{md(x)}</li>" for x in b["details"]) + "</ul>" + fig(b["fig"]))
    genre_label = "Género" if lang == "es" else "Genre"
    all_label = "Todos" if lang == "es" else "All"
    return f"""
<h1>{md(t['title'])}</h1><p class="caption">{md(t['subtitle'])}</p>
<h2>{md(t['s1'])}</h2><p>{md(t['s1_text'])}</p>
<table><thead><tr>{''.join(f'<th>{md(c)}</th>' for c in t['groups_cols'])}</tr></thead><tbody>{rows}</tbody></table>
<h2>{md(t['s2'])}</h2><p><b>{md(t['s2_head'])}</b></p>{m2}
<label class="select">{genre_label}<select disabled><option>{all_label}</option></select></label>
{fig(ff.fig_main(d, lang))}
<div class="info">{md(t['s2_read'])}</div>
<h2>{md(t['s3'])}</h2><p><b>{md(t['s3_head'])}</b></p>{m3}
{fig(ff.fig_pushes(d, lang))}
<div class="info">{md(t['s3_read'])}</div>
<h2>{md(t['s4'])}</h2><p>{md(t['s4_text'])} <span class="caption">{md(t['s4_input'])}</span></p>
{ex_html}
<h2>{md(t['concl'])}</h2>
<div class="success"><ul>{''.join(f'<li>{md(x)}</li>' for x in t['concl_items'])}</ul></div>
<div class="warning"><b>{md(t['limits'])}.</b> {md(' '.join(t['limits_items']))}</div>
"""


SIDEBAR = {
    "es": """<h3>Tu app</h3><p class="caption">En Streamlit, el paso 4 sale de estos datos. Aquí, el ejemplo
             "antes de lanzar".</p>
             <div class="field"><span>¿Qué app?</span><div class="radio"><b>● Antes de lanzar</b> ○ Para comprar</div></div>
             <div class="field"><span>Género de la app</span><select disabled><option>Finance</option></select></div>
             <div class="field">☑ Compras dentro de la app</div>
             <div class="field"><span>Compra más barata y más cara (USD)</span><b>4,99 – 59,99</b></div>
             <div class="field">☐ Anuncios</div>
             <div class="field"><span>Caracteres del título</span><b>28</b></div>
             <div class="field"><span>Caracteres de la descripción</span><b>2.800</b></div>
             <div class="field"><span>Capturas de iPhone</span><b>8</b></div>
             <div class="field"><span>Idiomas</span><b>12</b></div>
             <div class="field"><span>Tamaño (MB)</span><b>150</b></div>""",
    "en": """<h3>Your app</h3><p class="caption">In Streamlit, step 4 comes from these inputs. Here, the
             "before launch" example.</p>
             <div class="field"><span>Which app?</span><div class="radio"><b>● Before launch</b> ○ To buy</div></div>
             <div class="field"><span>App genre</span><select disabled><option>Finance</option></select></div>
             <div class="field">☑ In-app purchases</div>
             <div class="field"><span>Cheapest and most expensive purchase (USD)</span><b>4.99 – 59.99</b></div>
             <div class="field">☐ Ads</div>
             <div class="field"><span>Title characters</span><b>28</b></div>
             <div class="field"><span>Description characters</span><b>2,800</b></div>
             <div class="field"><span>iPhone screenshots</span><b>8</b></div>
             <div class="field"><span>Languages</span><b>12</b></div>
             <div class="field"><span>Size (MB)</span><b>150</b></div>""",
}

TEMPLATE = """<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>2.9.4 · What makes an app earn money</title>
<script src="https://cdn.jsdelivr.net/npm/plotly.js-dist-min@2.35.2/plotly.min.js"></script>
<style>
:root { --bg:#fff; --side:#f0f2f6; --fg:#31333f; --muted:#808495; --line:#e6e9ef; --red:#ff4b4b;
  --info-bg:#e8f0fe; --info-fg:#1c3d8c; --ok-bg:#e6f4ea; --ok-fg:#1e6b35; --warn-bg:#fff8e1; --warn-fg:#7a5a00 }
* { box-sizing:border-box }
body { margin:0; background:var(--bg); color:var(--fg); font:16px/1.6 "Source Sans Pro","Source Sans 3",system-ui,sans-serif }
.app { display:grid; grid-template-columns:300px 1fr; min-height:100vh }
aside { background:var(--side); padding:28px 20px; position:sticky; top:0; height:100vh; overflow:auto }
main { padding:40px 6vw 80px; max-width:1100px; width:100%; min-width:0 }
h1 { font-size:2.3rem; line-height:1.2; margin:0 0 4px } h2 { font-size:1.6rem; margin:44px 0 10px; padding-top:8px }
h3 { font-size:1.1rem; margin:26px 0 6px } p { margin:8px 0 }
.caption { color:var(--muted); font-size:.88rem }
.langs { display:flex; gap:6px; margin-bottom:22px } .langs span { width:100%; font-size:.85rem; color:var(--muted) }
.langs button { font:inherit; font-size:.9rem; border:1px solid var(--line); background:#fff; border-radius:8px; padding:4px 12px; cursor:pointer }
.langs button[aria-pressed=true] { border-color:var(--red); color:var(--red) }
.field { margin:14px 0; font-size:.92rem } .field span { display:block; color:var(--fg); font-size:.85rem; margin-bottom:4px }
.field b { font-weight:600 } .radio { font-size:.9rem }
select { font:inherit; padding:6px 10px; border:1px solid var(--line); border-radius:8px; background:#fff; width:100% }
label.select { display:block; max-width:300px; font-size:.85rem; margin:14px 0 } label.select select { margin-top:4px }
table { border-collapse:collapse; width:100%; font-size:.92rem; border:1px solid var(--line) }
th, td { padding:8px 12px; border-bottom:1px solid var(--line); text-align:left } th { color:var(--muted); font-weight:600; background:#fafbfc }
td.num { text-align:right; font-variant-numeric:tabular-nums }
.metrics { display:grid; grid-template-columns:repeat(3, 1fr); gap:16px; margin:16px 0 }
.m-lab { font-size:.88rem } .m-val { font-size:1.6rem; line-height:1.25; font-weight:600 } .m-sub { color:var(--muted); font-size:.88rem }
.info, .success, .warning { border-radius:8px; padding:14px 18px; margin:12px 0; font-size:.95rem }
.info { background:var(--info-bg); color:var(--info-fg) } .success { background:var(--ok-bg); color:var(--ok-fg) }
.warning { background:var(--warn-bg); color:var(--warn-fg) } .success ul { margin:0; padding-left:20px }
.plot { width:100%; min-height:380px; margin:8px 0 }
.hide { display:none }
@media (max-width:860px) { .app { grid-template-columns:1fr } aside { position:static; height:auto }
  main { padding:24px 16px 60px } .metrics { grid-template-columns:1fr } }
</style></head><body>
<div class="app">
<aside>
  <div class="langs"><span>Language / Idioma</span><button data-lang="es" aria-pressed="true">Español</button>
    <button data-lang="en" aria-pressed="false">English</button></div>
  <div data-l="es">/*SIDE_ES*/</div><div data-l="en" class="hide">/*SIDE_EN*/</div>
</aside>
<main>
  <div data-l="es">/*PAGE_ES*/</div><div data-l="en" class="hide">/*PAGE_EN*/</div>
</main>
</div>
<script>
const FIGS = /*FIGS*/[];
const drawn = new Set();
function drawVisible() {
  document.querySelectorAll("[data-l]:not(.hide) .plot").forEach(el => {
    const i = +el.dataset.fig;
    if (drawn.has(i)) { Plotly.Plots.resize(el); return; }
    const f = FIGS[i];
    const layout = Object.assign({}, f.layout, {paper_bgcolor:"#fff", plot_bgcolor:"#fff", font:{family:"Source Sans Pro, system-ui, sans-serif", color:"#31333f"}});
    Plotly.newPlot(el, f.data, layout, {responsive:true, displaylogo:false}); drawn.add(i);
  });
}
document.querySelectorAll("[data-lang]").forEach(b => b.onclick = () => {
  const l = b.dataset.lang; document.documentElement.lang = l;
  document.querySelectorAll("[data-lang]").forEach(x => x.setAttribute("aria-pressed", x.dataset.lang === l));
  document.querySelectorAll("[data-l]").forEach(x => x.classList.toggle("hide", x.dataset.l !== l));
  drawVisible();
});
drawVisible();
</script></body></html>"""


def main():
    d = ff.load()
    figs = []
    pages = {lang: page(d, lang, figs) for lang in ["es", "en"]}
    out = (TEMPLATE.replace("/*PAGE_ES*/", pages["es"]).replace("/*PAGE_EN*/", pages["en"])
           .replace("/*SIDE_ES*/", SIDEBAR["es"]).replace("/*SIDE_EN*/", SIDEBAR["en"])
           .replace("/*FIGS*/[]", json.dumps(figs)))
    (HERE / "preview.html").write_text(out, encoding="utf-8")
    print(f"preview.html written ({len(out) / 1e6:.1f} MB, {len(figs)} charts)")


if __name__ == "__main__":
    main()
