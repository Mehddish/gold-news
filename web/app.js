/* Gold & Silver News Desk - single page, no build step */

const $ = (s, r = document) => r.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fa = (v) => {
  const d = "۰۱۲۳۴۵۶۷۸۹";
  return String(v ?? "").replace(/[0-9]/g, (x) => d[Number(x)]);
};
const sign = (v) => (v > 0 ? "pos" : v < 0 ? "neg" : "mid");
const move = (v) => v == null ? "—" : (v < 0 ? "کاهش " : v > 0 ? "رشد " : "" ) + fa(Math.abs(v).toFixed(2)) + "٪";

let toastTimer = null;
function toast(msg, err = false) {
  const el = $("#toast");
  el.textContent = msg;
  el.classList.toggle("err", err);
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 3200);
}

function relTime(iso) {
  const t = new Date(iso).getTime();
  if (!t) return "";
  const m = Math.round((Date.now() - t) / 60000);
  if (m < 60) return fa(Math.max(1, m)) + " دقیقه پیش";
  const h = Math.round(m / 60);
  if (h < 24) return fa(h) + " ساعت پیش";
  return fa(Math.round(h / 24)) + " روز پیش";
}

function gauge(v) {
  const w = Math.min(50, Math.abs(v) / 2);
  if (v >= 0) return `<div class="gauge" dir="ltr"><i class="fill pos-b" style="left:50%;width:${w}%"></i></div>`;
  return `<div class="gauge" dir="ltr"><i class="fill neg-b" style="right:50%;width:${w}%"></i></div>`;
}

/* ------------------------------------------------------------------ tiles */
function renderTiles(d) {
  const p = d.brief.pressure;
  const ev = d.event;
  $("#tiles").innerHTML = `
    <div class="tile gold">
      <div class="label">فشار خالص روی طلا</div>
      <div class="value ${sign(p.gold)}"><span class="ltr">${fa(Math.abs(p.gold))}</span></div>
      <div class="foot">${esc(p.gold_label)} · از ۱۰۰</div>
      ${gauge(p.gold)}
    </div>
    <div class="tile silver">
      <div class="label">فشار خالص روی نقره</div>
      <div class="value ${sign(p.silver)}"><span class="ltr">${fa(Math.abs(p.silver))}</span></div>
      <div class="foot">${esc(p.silver_label)} · از ۱۰۰</div>
      ${gauge(p.silver)}
    </div>
    <div class="tile">
      <div class="label">خبر امروز</div>
      <div class="value">${fa(d.counts.total)}</div>
      <div class="foot">${fa(d.counts.important)} خبر با اثر بالا · ${fa(d.counts.silver_related)} مرتبط با نقره</div>
    </div>
    <div class="tile">
      <div class="label">رویداد مهم بعدی</div>
      <div class="value" style="font-size:15px;line-height:1.5">${ev ? esc(ev.title) : "ثبت نشده"}</div>
      <div class="foot">${ev ? esc(ev.when_fa) + (ev.source ? " · " + esc(ev.source) : "") : "رویدادی در تقویم نیست"}</div>
    </div>`;
}

/* ----------------------------------------------------------------- events */
function eventCard(c, i) {
  const dirCls = c.direction > 0.15 ? "g" : c.direction < -0.15 ? "r" : "w";
  return `<div class="event ${c.impact >= 65 ? "hot" : ""}">
    <div class="ev-top">
      <div>
        <div class="ev-title">${esc(c.title)}</div>
        <div class="ev-meta">
          <span class="tag gold">${esc(c.topic_label)}</span>
          <span class="tag ${dirCls}">${esc(c.direction_label)} برای طلا</span>
          <span>${fa(c.sources)} منبع</span>
          <span>${fa(c.count)} تیتر</span>
          <span>طلا: ${esc(c.effect_gold)} · نقره: ${esc(c.effect_silver)}</span>
        </div>
      </div>
      <div class="score ltr">${fa(c.impact)}<small>اثر</small></div>
    </div>
    <div class="ev-why">${esc(c.why)}</div>
    <details>
      <summary>دیدن تیترها و منبع‌ها</summary>
      ${c.items.map((it) => `<div class="headline">
        <a href="${esc(it.url)}" target="_blank" rel="noopener">${esc(it.title)}</a>
        <span class="src">${esc(it.source)} · ${relTime(it.published)}</span>
      </div>`).join("")}
    </details>
  </div>`;
}

function renderEvents(d) {
  const el = document.createElement("section");
  el.className = "card";
  el.innerHTML = `
    <div class="card-head">
      <div class="card-title">رویدادهای امروز</div>
      <span class="card-sub">تیترهای هم‌موضوع در یک کارت جمع شده‌اند</span>
    </div>
    ${d.clusters.map(eventCard).join("") || `<div class="dim">رویدادی پیدا نشد.</div>`}`;
  $("#main").appendChild(el);
}

/* ------------------------------------------------------------------ table */
function renderTable(d) {
  const el = document.createElement("section");
  el.className = "card";
  const rows = d.items.slice(0, 40).map((it) => {
    const cls = it.direction > 0.15 ? "g" : it.direction < -0.15 ? "r" : "w";
    return `<tr>
      <td class="num" style="min-width:74px">${fa(it.impact)}
        <div class="bar"><i style="width:${it.impact}%"></i></div></td>
      <td class="title"><a href="${esc(it.url)}" target="_blank" rel="noopener">${esc(it.title)}</a>
        <div class="why">${esc(it.why)}</div></td>
      <td><span class="tag">${esc(it.topic_label)}</span></td>
      <td><span class="tag ${cls}">${esc(it.direction_label)}</span></td>
      <td style="white-space:nowrap">${esc(it.source)}<div class="why">${relTime(it.published)}</div></td>
    </tr>`;
  }).join("");
  el.innerHTML = `
    <div class="card-head">
      <div class="card-title">همه خبرها با نمره اثر</div>
      <span class="card-sub">مرتب‌شده از بیشترین اثر</span>
    </div>
    <div style="overflow:auto">
      <table>
        <thead><tr><th>اثر</th><th>خبر</th><th>موضوع</th><th>جهت</th><th>منبع</th></tr></thead>
        <tbody>${rows || `<tr><td colspan="5" class="dim">خبری نیست.</td></tr>`}</tbody>
      </table>
    </div>`;
  $("#main").appendChild(el);
}

/* ------------------------------------------------------------------- side */
function renderSide(d) {
  const m = d.market;
  const vol = d.volume || {};
  $("#side").innerHTML = `
    <section class="card side-card">
      <h4>تقویم رویداد</h4>
      ${d.event ? `<div class="cal-row"><span>${esc(d.event.title)}${d.event.importance ? ` <span class="tag w">${esc(d.event.importance)}</span>` : ""}</span>
        <span class="d">${esc(d.event.when_fa)}</span></div>` : `<div class="dim">رویدادی ثبت نشده.</div>`}
      <div class="note">تاریخ‌ها از تقویم رسمی فدرال‌رزرو و اداره آمار کار آمریکا (BLS) است. ساعت‌ها به وقت تهران است.</div>
    </section>

    <section class="card side-card">
      <h4>بازار (فقط زمینه)</h4>
      ${m && m.gold ? `<div class="market-row"><span>انس طلا</span>
          <b><span class="ltr">${fa(m.gold.price)}</span> دلار <span class="${sign(m.gold.change)}">${move(m.gold.change)}</span></b></div>` : ""}
      ${m && m.silver ? `<div class="market-row"><span>انس نقره</span>
          <b><span class="ltr">${fa(m.silver.price)}</span> دلار <span class="${sign(m.silver.change)}">${move(m.silver.change)}</span></b></div>` : ""}
      ${m && m.ratio ? `<div class="market-row"><span>نسبت طلا به نقره</span><b class="ltr">${fa(m.ratio)}</b></div>` : ""}
      ${!m ? `<div class="dim">قیمت در دسترس نیست. کار اصلی این صفحه خبر است.</div>` : ""}
    </section>

    <section class="card side-card">
      <h4>حجم خبر</h4>
      <div class="kv"><span>امروز</span><span>${fa(vol.today ?? 0)} خبر</span></div>
      <div class="kv"><span>میانگین روزهای قبل</span><span>${fa(vol.avg ?? 0)}</span></div>
      <div class="kv"><span>خبر تازه در این بارگذاری</span><span>${fa(d.new_count ?? 0)}</span></div>
    </section>

    ${trackCard(d.track)}

    <section class="card side-card">
      <h4>روش نمره اثر</h4>
      <div class="kv"><span>اعتبار منبع</span><span>۳۰٪</span></div>
      <div class="kv"><span>وزن موضوع</span><span>۳۵٪</span></div>
      <div class="kv"><span>تازگی خبر</span><span>۲۰٪</span></div>
      <div class="kv"><span>داشتن عدد و جزئیات</span><span>۱۵٪</span></div>
      <div class="note">${esc(d.source_note)}</div>
      <div class="note">${esc(d.brief.disclaimer)}</div>
    </section>`;
}

/* ------------------------------------------------------------------ track */
function trackCard(t) {
  t = t || {};
  const pct = (v) => (v == null ? "—" : fa(v) + "٪");
  const g = t.gold || {}, s = t.silver || {}, p = t.pressure || {};
  if (!t.ready) {
    return `<section class="card side-card">
      <h4>سنجش دقت</h4>
      <div class="kv"><span>روز ثبت‌شده</span><span>${fa(t.days ?? 0)} از ۳</span></div>
      <div class="kv"><span>خبر ثبت‌شده</span><span>${fa(t.signals ?? 0)}</span></div>
      <div class="dim" style="font-size:11.5px;line-height:1.8">${fa(t.note || "در حال جمع‌آوری نمره‌ها.")}</div>
    </section>`;
  }
  return `<section class="card side-card">
    <h4>سنجش دقت</h4>
    <div class="kv"><span>روز سنجیده‌شده</span><span>${fa(t.settled)}</span></div>
    <div class="kv"><span>جهت درست طلا</span><span>${pct(g.rate)} از ${fa(g.judged ?? 0)}</span></div>
    <div class="kv"><span>جهت درست نقره</span><span>${pct(s.rate)} از ${fa(s.judged ?? 0)}</span></div>
    <div class="kv"><span>فشار روزانه</span><span>${pct(p.rate)} از ${fa(p.judged ?? 0)} روز</span></div>
    <div class="kv"><span>همبستگی فشار و حرکت</span><span class="ltr">${p.corr_gold == null ? "—" : fa(p.corr_gold)}</span></div>
    <div class="note">${fa(t.note || "")}</div>
    <a class="note" href="/api/track" target="_blank" rel="noopener">داده خام سنجش</a>
  </section>`;
}

/* ------------------------------------------------------------------- load */
async function load(force = false) {
  const btn = $("#refresh");
  btn.disabled = true;
  try {
    const res = await fetch(`/api/dashboard${force ? "?refresh=1" : ""}`);
    if (!res.ok) throw new Error(res.status + " " + res.statusText);
    const d = await res.json();
    $("#main").innerHTML = "";
    renderTiles(d);
    renderBrief(d);
    renderTelegram(d);
    renderEvents(d);
    renderTable(d);
    renderSide(d);
    $("#status-pill").textContent = d.online ? "منابع خبری متصل" : "داده نمونه";
    $("#status-pill").className = "pill " + (d.online ? "live" : "sample");
    $("#banner").hidden = d.online;
    $("#banner").textContent = d.online ? "" : d.source_note + " برای نمایش به شرکت مناسب است، ولی خبر واقعی نیست.";
    $("#stamp").textContent = " · ساخته‌شده " + new Date(d.generated_at).toLocaleTimeString("fa-IR");
  } catch (e) {
    toast("خطا در بارگذاری: " + e.message, true);
    $("#status-pill").textContent = "قطع";
  } finally {
    btn.disabled = false;
  }
}

async function renderTelegram(d) {
  const el = document.createElement("section");
  el.className = "card";
  el.innerHTML = `
    <div class="card-head">
      <div class="card-title">خلاصه صبحگاهی برای تلگرام</div>
      <span class="card-sub">متن آماده برای کانال شرکت</span>
    </div>
    <textarea class="tg-text" id="tg-text" readonly>در حال ساخت متن…</textarea>
    <div class="tg-actions">
      <button class="btn gold" id="tg-copy" disabled>کپی متن</button>
      <button class="btn" id="tg-send" disabled>ارسال به تلگرام</button>
      <span class="dim" style="font-size:11.5px" id="tg-hint"></span>
    </div>`;
  $("#main").appendChild(el);

  let data = null;
  try {
    data = await (await fetch("/api/telegram")).json();
  } catch (e) {
    data = null;
  }
  const text = data ? data.text : "متن ساخته نشد. سرور را بررسی کنید.";
  $("#tg-text").value = text;
  $("#tg-copy").disabled = !data;
  $("#tg-send").disabled = !(data && data.configured);
  $("#tg-hint").textContent = data && data.configured
    ? "ربات وصل است"
    : "برای ارسال، توکن ربات و شناسه کانال را تنظیم کنید";

  $("#tg-copy").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(text);
      toast("متن کپی شد.");
    } catch (e) {
      const box = $("#tg-text");
      box.select();
      document.execCommand("copy");
      toast("متن کپی شد.");
    }
  });

  $("#tg-send").addEventListener("click", async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    try {
      const res = await fetch("/api/telegram/send", { method: "POST" });
      const out = await res.json();
      toast(out.note, !out.ok);
    } catch (err) {
      toast("ارسال نشد: " + err.message, true);
    } finally {
      btn.disabled = !(data && data.configured);
    }
  });
}

function renderBrief(d) {
  const b = d.brief;
  const el = document.createElement("section");
  el.className = "card";
  el.innerHTML = `
    <div class="card-head">
      <div class="card-title">خلاصه امروز</div>
      <span class="card-sub">${fa(d.counts.total)} خبر تحلیل شد</span>
    </div>
    <p class="brief-line">${esc(b.headline)}</p>
    ${b.lines.map((l) => `<p class="brief-line">${esc(l)}</p>`).join("")}
    <div class="note">${esc(b.disclaimer)}</div>`;
  $("#main").appendChild(el);
}

$("#today").textContent = new Intl.DateTimeFormat("fa-IR", { dateStyle: "full" }).format(new Date());
$("#refresh").addEventListener("click", async () => {
  toast("در حال گرفتن خبر تازه…");
  await load(true);
  toast("به‌روز شد.");
});
load();

/* keep the desk fresh while the tab is open; the server caches for 5 minutes */
setInterval(() => {
  if (!document.hidden) load(true);
}, 5 * 60 * 1000);

document.addEventListener("visibilitychange", () => {
  if (!document.hidden) load();
});
