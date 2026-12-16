const template = String.raw`<!doctype html><html lang="cs"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Videotéka · Nahlášení obsahu</title>
<style>
*{box-sizing:border-box}body{margin:0;color:#faf8ff;background:radial-gradient(ellipse 75% 520px at 66% 0,#352358,transparent),#0e0d16;min-height:100vh;font:500 16px/1.5 system-ui,sans-serif}main{max-width:760px;margin:auto;padding:0 20px 36px}header,.logo,.action,.back{display:flex;align-items:center;gap:8px}header{justify-content:space-between;padding:24px 0 42px}.logo{font-size:21px;letter-spacing:-1px;font-weight:800;color:white;text-decoration:none}.logo img{width:31px}.demo{color:#d3bcff;border:1px solid #d3bcff42;padding:5px 10px;border-radius:20px;font-size:12px}
a{color:#d6beff;text-underline-offset:3px}.back{font-size:14px;text-decoration:none;margin-bottom:16px}h1,h2,p{margin:0}h1{font-size:clamp(32px,6vw,48px);line-height:1.13;letter-spacing:-.05em}h2{font-size:22px;letter-spacing:-.03em}p{color:#ccc5dc;margin-top:12px}section{border:1px solid #ffffff1f;border-radius:24px;background:linear-gradient(145deg,#242036,#191822);padding:26px;margin-top:24px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:15px;margin-top:18px}label{font-size:14px;font-weight:800}.full{grid-column:1/-1}input,select{display:block;color:white;background:#100f1a;border:1px solid #ffffff30;border-radius:11px;width:100%;margin-top:6px;padding:12px;font:500 16px system-ui,sans-serif}:focus-visible{outline:2px solid #c5abff;outline-offset:3px}input::placeholder,select:invalid{color:#9891ac;font-size:14px}small,.check{font-weight:500;color:#cbc4da}.check{display:flex;align-items:flex-start;gap:10px}.check input{width:19px;height:19px;flex-shrink:0;margin:1px 0;accent-color:#c5abff}.action{font:800 16px system-ui,sans-serif;width:100%;border:0;border-radius:13px;padding:15px;background:#c5abff;color:#1b112e;justify-content:center;cursor:pointer}.warning{color:#ffdaaa;background:#ffb9640c;border:1px solid #ffbd6330;padding:13px;border-radius:12px;font-size:14px;margin:0}.foot{font-size:13px;text-align:center}.state{text-align:center;max-width:570px;margin:7vh auto 0}.symbol{display:grid;place-items:center;margin:0 auto 26px;background:#c4aaff15;border:1px solid #c4aaff44;border-radius:50%;width:82px;height:82px;color:#d0baff}.state strong{color:#9df2cf;display:block;margin-bottom:16px}.state section{overflow-wrap:anywhere;display:flex;flex-direction:column;justify-content:space-around;gap:12px;font-size:15px;margin-bottom:24px;padding:19px}.state small{display:block;margin-bottom:4px}em{font-style:normal;color:#c5abff}
@media(max-width:580px){main{padding:0 16px 30px}header{padding:18px 0 28px}.grid{grid-template-columns:1fr}section{padding:18px;border-radius:20px}p{font-size:15px}.state section{flex-direction:column}.state{margin-top:5vh}.logo{font-size:19px}}
</style></head>
<body><main><header><a class="logo" href="https://videoteka-stremio.pages.dev/"><svg aria-hidden="true" width="31" viewBox="0 0 36 36"><path fill="#ba98ff" d="M1 6h10l7 15 7-15h10L22 32h-8Z"/><path fill="#fff" d="M15 2l9 5-9 5z"/></svg>Videotéka</a><span class="demo">Nahlášení obsahu</span></header>
<template id="form">
<a class="back" href="https://videoteka-stremio.pages.dev/">← Zpět na Videotéku</a>
<h1>Nahlášení obsahu</h1>
<p>Videotéka automaticky přebírá odkazy ze služby SKTorrent. Samotná videa neukládáme.</p>
<p>Chcete odstranit zdroj přímo na SKTorrentu? <a href="https://sktorrent.eu/torrent/dmca.html" target="_blank" rel="noopener">Nahlaste ho tam ↗</a></p>
<section><h2>Nahlásit obsah ve Videotéce</h2><p>Hlášení u nás můžete podat samostatně. Nemusíte čekat na odpověď SKTorrentu.</p>
<form class="grid" action="/hlaseni" method="post" autocomplete="off">
<p class="warning full">Po přijetí hlášení automaticky zahájíme pozastavení celé Videotéky až do ručního obnovení. Změna se může projevit se zpožděním.</p>
<label class="full">Odkaz na dílo nebo konkrétní zdroj<input type="url" name="url" placeholder="https://www.csfd.cz/film/…" required maxlength="2048" pattern="https?://.+" /></label>
<small class="full">Vložte odkaz na film, seriál či díl na ČSFD nebo na detail torrentu na SKTorrentu. Podle odkazu poznáme, o který titul jde.</small>
<label class="full">Důvod hlášení<select name="reason" required><option value="">Vyberte důvod</option><option value="copyright">Porušení autorských práv</option><option value="licence">Chybějící oprávnění k šíření</option><option value="incorrect">Nesprávné přiřazení zdroje k dílu</option></select></label>
<label class="full check"><input type="checkbox" name="truth" required>V dobré víře potvrzuji, že uvedené informace jsou přesné a úplné.</label>
<div class="full cf-turnstile" data-size="flexible" data-theme="dark" data-action="report" data-sitekey="{{site}}"></div><script src="https://challenges.cloudflare.com/turnstile/v0/api.js" async defer></script><button class="action full">Odeslat hlášení</button>
<small class="full foot">Na 90 dní uložíme jen identifikátor díla či zdroje, důvod, čas a číslo hlášení. IP adresu do databáze neukládáme. Pro ověření proti spamu zpracovává technické údaje <a href="https://www.cloudflare.com/privacypolicy/">Cloudflare Turnstile</a>.</small></form></section></template>
<template id="thanks"><div class="state"><strong>✓ Hlášení přijato</strong><h1>Děkujeme za <em>oznámení</em></h1><p>Hlášení jsme uložili k posouzení. Pozastavení celé Videotéky může trvat několik minut. Uložte si číslo pro další komunikaci.</p><section><div><small>Číslo hlášení</small>{{ref}}</div></section><a href="/pozastaveno">Stav služby</a></div></template><template id="invalid"><div class="state"><h1>Hlášení se nepodařilo odeslat</h1><p>Zkontrolujte vyplněné údaje i ověření proti spamu. Použijte odkaz na detail díla na ČSFD nebo zdroje na SKTorrentu.</p><a href="/prava">Zpět k formuláři</a></div></template><template id="stop">
<div class="state"><div class="symbol"><svg width="40" height="40" viewBox="0 0 40 40" fill="currentColor"><rect x="9" y="6" width="8" height="28" rx="3"/><rect x="23" y="6" width="8" height="28" rx="3"/></svg></div>
<h1>Videotéka je dočasně<br><em>pozastavena</em></h1>
<p>Po přijetí hlášení o možném porušení autorských práv jsme automaticky pozastavili web i doplněk pro Stremio.</p><p>Hlášení čeká na posouzení. O porušení práv zatím nebylo rozhodnuto.</p>
<section><div><small>Číslo hlášení</small>{{ref}}</div><div><small>Pozastaveno</small>{{date}}</div></section>
<a href="/prava">Podat další hlášení</a></div>
</template></main></body></html>`;
export function page(view, env, record) {
  const values = {
    site: env.SITE_KEY,


    ref: record?.report_id,
    date: record
      ? new Intl.DateTimeFormat('cs-CZ', {
          dateStyle: 'medium',
          timeStyle: 'short',
          timeZone: 'Europe/Prague',
        }).format(new Date(record.since))
      : '',
  };
  return template
    .replace(/<template id="(\w+)">([\s\S]*?)<\/template>/g, (_, key, body) => (key === view ? body : ''))
    .replace(/\{\{(\w+)\}\}/g, (_, name) =>
      String(values[name])
        .replaceAll('&', '&amp;')
        .replaceAll('"', '&quot;')
        .replaceAll('<', '&lt;')
        .replaceAll('>', '&gt;'),
    );
}
