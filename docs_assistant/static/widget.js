/* docs-assistant widget — подключение: <script src="https://ВАШ_СЕРВЕР/static/widget.js" defer></script>
   Необязательно: data-api="https://ВАШ_СЕРВЕР" data-title="Консультант" data-accent="#111" data-open="true" */
(() => {
  const script = document.currentScript;
  const api = (script?.dataset.api || new URL(script?.src || location.href).origin).replace(/\/$/, '');
  const title = script?.dataset.title || 'Консультант';
  const accent = script?.dataset.accent || '#111111';
  const history = [];

  const host = document.createElement('div');
  host.style.cssText = 'position:fixed;right:20px;bottom:20px;z-index:2147483000';
  const root = host.attachShadow({ mode: 'open' });
  root.innerHTML = `
  <style>
    :host { all: initial; }
    * { box-sizing: border-box; font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
    .fab { width: 56px; height: 56px; border-radius: 50%; border: 0; background: ${accent}; color: #fff; cursor: pointer;
      box-shadow: 0 0 0 1px rgba(255,255,255,.18), 0 10px 30px -10px rgba(0,0,0,.45); display: grid; place-items: center; transition: transform .2s; }
    .fab:hover { transform: translateY(-2px); } .fab:active { transform: scale(.96); }
    .panel { position: absolute; right: 0; bottom: 72px; width: min(380px, calc(100vw - 40px)); height: min(560px, calc(100vh - 120px));
      background: #fff; color: #111; border: 1px solid #e6e6e6; border-radius: 16px; display: none; flex-direction: column;
      overflow: hidden; box-shadow: 0 24px 60px -20px rgba(0,0,0,.35); }
    .panel.open { display: flex; animation: in .22s cubic-bezier(.2,.8,.2,1); }
    @keyframes in { from { opacity: 0; transform: translateY(8px); } }
    header { padding: 14px 16px; border-bottom: 1px solid #eee; display: flex; justify-content: space-between; align-items: center; }
    header b { font-size: 15px; } header small { display: block; color: #777; font-size: 12px; margin-top: 2px; }
    .close { background: none; border: 0; font-size: 22px; line-height: 1; cursor: pointer; color: #777; }
    .log { flex: 1; overflow-y: auto; padding: 16px; display: flex; flex-direction: column; gap: 10px; font-size: 14px; line-height: 1.45; }
    .msg { max-width: 88%; padding: 10px 12px; border-radius: 12px; white-space: pre-wrap; word-wrap: break-word; }
    .me { align-self: flex-end; background: ${accent}; color: #fff; border-bottom-right-radius: 4px; }
    .bot { align-self: flex-start; background: #f4f4f4; border-bottom-left-radius: 4px; }
    .src { margin-top: 8px; padding-top: 8px; border-top: 1px solid #e3e3e3; font-size: 12px; color: #666; }
    .src summary { cursor: pointer; } .src p { margin: 6px 0 0; }
    .typing { color: #888; font-size: 13px; }
    .chips[hidden] { display: none; }
    .chips { display: flex; flex-wrap: wrap; gap: 6px; padding: 0 16px 10px; }
    .chip { border: 1px solid #ddd; background: #fff; border-radius: 999px; padding: 6px 10px; font-size: 12px; cursor: pointer; color: #333; }
    .chip:hover { border-color: #999; }
    form.ask { display: flex; gap: 8px; padding: 12px; border-top: 1px solid #eee; }
    input, textarea { flex: 1; border: 1px solid #ddd; border-radius: 10px; padding: 10px 12px; font-size: 14px; outline: none; color: #111; background: #fff; }
    input:focus { border-color: #888; }
    .send { border: 0; border-radius: 10px; background: ${accent}; color: #fff; padding: 0 14px; cursor: pointer; font-size: 14px; }
    .send:disabled { opacity: .5; cursor: default; }
    .lead { display: grid; gap: 6px; margin-top: 8px; } .lead .send { padding: 9px; }
    .foot { text-align: center; font-size: 11px; color: #aaa; padding: 0 0 8px; }
  </style>
  <section class="panel" role="dialog" aria-label="${title}">
    <header><div><b>${title}</b><small>Отвечаю по документам компании</small></div>
      <button class="close" aria-label="Закрыть">×</button></header>
    <div class="log" aria-live="polite"></div>
    <div class="chips"></div>
    <form class="ask"><input name="q" placeholder="Ваш вопрос…" autocomplete="off" maxlength="500" aria-label="Ваш вопрос" />
      <button class="send" type="submit">→</button></form>
    <div class="foot">ИИ может ошибаться — уточняйте важное у администратора</div>
  </section>
  <button class="fab" aria-label="Открыть чат">
    <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/></svg>
  </button>`;

  const $ = (s) => root.querySelector(s);
  const panel = $('.panel'), log = $('.log'), form = $('form.ask'), input = form.q, chips = $('.chips');
  const toggle = (open) => { panel.classList.toggle('open', open); if (open) input.focus(); };
  $('.fab').onclick = () => toggle(!panel.classList.contains('open'));
  $('.close').onclick = () => toggle(false);

  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text) n.textContent = text; return n; };
  const add = (cls, text) => { const n = el('div', `msg ${cls}`, text); log.append(n); log.scrollTop = log.scrollHeight; return n; };

  function leadForm(question, box) {
    const f = el('form', 'lead');
    f.innerHTML = '<input name="name" placeholder="Как к вам обращаться" required maxlength="100" aria-label="Имя">' +
      '<input name="contact" placeholder="Телефон или Telegram" required maxlength="100" aria-label="Контакт">' +
      '<button class="send" type="submit">Жду ответа</button>';
    f.onsubmit = async (e) => {
      e.preventDefault();
      f.querySelector('button').disabled = true;
      const r = await fetch(`${api}/api/leads`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: f.name.value, contact: f.contact.value, question }) }).catch(() => null);
      f.replaceWith(el('p', '', r?.ok ? 'Спасибо! Администратор скоро свяжется.' : 'Не получилось отправить — позвоните нам.'));
    };
    box.append(f);
  }

  async function ask(question) {
    add('me', question);
    chips.hidden = true;
    const typing = add('bot typing', 'Ищу в документах…');
    form.querySelector('button').disabled = true;
    try {
      const r = await fetch(`${api}/api/ask`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, history: history.slice(-6) }) });
      const data = await r.json();
      typing.remove();
      if (!r.ok) { add('bot', data.detail || 'Ошибка сервиса, попробуйте позже.'); return; }
      const box = add('bot', data.text);
      if (data.sources?.length) {
        const d = el('details', 'src');
        d.append(el('summary', '', `Источники: ${[...new Set(data.sources.map((s) => s.document))].join(', ')}`));
        for (const s of data.sources) d.append(el('p', '', `[${s.n}] ${s.section || s.document}: ${s.snippet}`));
        box.append(d);
      }
      if (!data.found) leadForm(question, box);
      history.push({ role: 'user', content: question }, { role: 'assistant', content: data.text });
    } catch {
      typing.remove();
      add('bot', 'Нет связи с сервером. Проверьте интернет.');
    } finally {
      form.querySelector('button').disabled = false;
    }
  }

  form.onsubmit = (e) => { e.preventDefault(); const q = input.value.trim(); if (q.length > 1) { input.value = ''; ask(q); } };
  for (const q of (script?.dataset.suggest || 'Сколько стоит стрижка?|Как отменить запись?|Где вы находитесь?').split('|')) {
    const c = el('button', 'chip', q); c.type = 'button'; c.onclick = () => ask(q); chips.append(c);
  }

  fetch(`${api}/api/config`).then((r) => r.json()).then((c) => add('bot', `Здравствуйте! Я консультант ${c.company}. Спросите про услуги, цены, запись или адрес.`))
    .catch(() => add('bot', 'Здравствуйте! Задайте вопрос.'));
  document.body.append(host);
  if (script?.dataset.open === 'true') toggle(true);
  // Кнопки «Спросить консультанта» на страницах сайта: DocsAssistant.ask('Сколько стоит стрижка?')
  window.DocsAssistant = { open: () => toggle(true), ask: (q) => { toggle(true); return ask(q); } };
})();
