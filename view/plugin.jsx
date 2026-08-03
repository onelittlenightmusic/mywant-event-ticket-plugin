// event_ticket card plugin — JIT loaded from
// ~/.mywant/custom-types/mywant-event-ticket-plugin/view/plugin.jsx
//
// Collapsed: which step the sale is at, and how long until it opens.
// Expanded:  the same step bar over the event image, plus venue, date, price,
//   the link that opens the sale, and the one thing only you can answer —
//   whether you got a ticket.
//
// window.React and window.__mywant are provided by the host app. Tailwind
// classes are not available here, so styling is a self-contained <style> block.
const React = window.React;

// The four steps a sale walks through. Cancelled / postponed leave the line
// entirely, so they are drawn as a state of their own rather than a step.
const STEPS = [
  { key: 'announced', label: '発売前' },
  { key: 'presale', label: '先行' },
  { key: 'on_sale', label: '発売中' },
  { key: 'closed', label: '終了' },
];

const OFF_LINE = {
  canceled: { label: '公演中止', color: '#dc2626' },
  postponed: { label: '公演延期', color: '#d97706' },
  rescheduled: { label: '日程変更', color: '#d97706' },
};

const ACCENT = '#7c3aed';
const LIVE = '#16a34a';

function countdown(seconds) {
  if (!seconds || seconds <= 0) return '';
  const m = Math.floor(seconds / 60);
  if (m < 60) return `${m}分`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}時間${m % 60}分`;
  return `${Math.floor(h / 24)}日`;
}

const CSS = `
.et-wrap { display:flex; flex-direction:column; gap:6px; width:100%; padding:0 12px; }
.et-name { font-weight:600; color:#1f2937; overflow:hidden; text-overflow:ellipsis;
           white-space:nowrap; }
.et-steps { display:flex; align-items:center; gap:4px; width:100%; }
.et-step { flex:1; display:flex; flex-direction:column; align-items:center; gap:3px; min-width:0; }
.et-bar { width:100%; height:0.22em; border-radius:999px; background:rgba(0,0,0,0.12); }
.et-label { font-size:0.72em; color:#9ca3af; overflow:hidden; text-overflow:ellipsis;
            white-space:nowrap; max-width:100%; }
.et-label-on { color:#4c1d95; font-weight:600; }
.et-line { display:flex; align-items:baseline; gap:8px; flex-wrap:wrap; font-size:0.8em;
           color:#6b7280; }
.et-count { font-weight:700; color:#4c1d95; font-variant-numeric:tabular-nums; }
.et-off { font-weight:700; }
.et-stack { height:100%; overflow-y:auto; display:flex; flex-direction:column; gap:10px;
            padding:10px 12px; }
.et-hero { position:relative; border-radius:10px; overflow:hidden; min-height:5em;
           display:flex; align-items:flex-end; background:#1f2937; }
.et-hero img { position:absolute; inset:0; width:100%; height:100%; object-fit:cover;
               opacity:0.55; }
.et-hero-text { position:relative; padding:8px 10px; color:#fff;
                text-shadow:0 1px 4px rgba(0,0,0,0.6); }
.et-facts { display:grid; grid-template-columns:auto 1fr; gap:4px 10px; font-size:0.8em; }
.et-key { color:#9ca3af; }
.et-val { color:#374151; }
.et-actions { display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
.et-open { display:inline-flex; align-items:center; gap:5px; padding:5px 12px; border-radius:999px;
           background:${ACCENT}; color:#fff; font-size:0.8em; font-weight:600;
           text-decoration:none; }
.et-open-live { background:${LIVE}; }
.et-got { padding:5px 12px; border-radius:999px; border:1px solid ${ACCENT}; background:transparent;
          color:${ACCENT}; font-size:0.8em; font-weight:600; cursor:pointer; }
.et-got-on { background:${LIVE}; border-color:${LIVE}; color:#fff; }
.et-note { font-size:0.72em; color:#9ca3af; }

.dark .et-name { color:#f3f4f6; }
.dark .et-bar { background:rgba(255,255,255,0.16); }
.dark .et-label { color:#6b7280; }
.dark .et-label-on { color:#ddd6fe; }
.dark .et-count { color:#ddd6fe; }
.dark .et-val { color:#e5e7eb; }
.dark .et-note { color:#6b7280; }
`;

/** Steps light up to and including the current one; the current one is accented. */
function StepBar({ saleState }) {
  const index = STEPS.findIndex(s => s.key === saleState);
  return (
    <div className="et-steps">
      {STEPS.map((step, i) => {
        const done = index >= 0 && i <= index;
        const now = i === index;
        return (
          <div className="et-step" key={step.key}>
            <span
              className="et-bar"
              style={{
                background: now ? (step.key === 'on_sale' ? LIVE : ACCENT)
                  : done ? 'rgba(124,58,237,0.35)' : undefined,
                height: now ? '0.3em' : undefined,
              }}
            />
            <span className={`et-label${now ? ' et-label-on' : ''}`}>{step.label}</span>
          </div>
        );
      })}
    </div>
  );
}

async function setSecured(wantId, value) {
  await fetch(`/api/v1/states/${wantId}/secured`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(value),
  }).catch(() => {});
}

function EventTicketContentSection({ want, isExpanded }) {
  const id = want.metadata?.id;
  const cur = want.state?.current ?? {};

  const saleState = cur.sale_state || 'unknown';
  const off = OFF_LINE[saleState];
  const name = cur.event_name || want.spec?.params?.event || '';
  const secured = cur.secured === true;

  // The countdown ticks locally between polls — the want only refreshes as
  // often as poll_seconds, and a frozen number reads as a broken watch.
  const [left, setLeft] = React.useState(Number(cur.seconds_to_open) || 0);
  React.useEffect(() => { setLeft(Number(cur.seconds_to_open) || 0); }, [cur.seconds_to_open]);
  React.useEffect(() => {
    if (left <= 0) return undefined;
    const t = setInterval(() => setLeft(v => (v > 0 ? v - 1 : 0)), 1000);
    return () => clearInterval(t);
  }, [left > 0]);

  const style = <style key="css">{CSS}</style>;
  const live = saleState === 'on_sale' || saleState === 'presale';

  const when = [cur.local_date, (cur.local_time || '').slice(0, 5)].filter(Boolean).join(' ');
  const price = cur.price_min > 0
    ? `${cur.currency || ''}${Number(cur.price_min).toLocaleString()}`
      + (cur.price_max > cur.price_min ? `〜${Number(cur.price_max).toLocaleString()}` : '')
    : '';

  if (!isExpanded) {
    return window.__mywant.createCardLayout({
      centerContent: true,
      content: (
        <div className="et-wrap">
          {style}
          {name && <span className="et-name">{name}</span>}
          {off
            ? <span className="et-off" style={{ color: off.color }}>{off.label}</span>
            : <StepBar saleState={saleState} />}
          <div className="et-line">
            {secured && <span style={{ color: LIVE, fontWeight: 700 }}>確保済</span>}
            {!secured && live && <span className="et-count" style={{ color: LIVE }}>受付中</span>}
            {!secured && !live && left > 0 && (
              <span className="et-count">あと{countdown(left)}</span>
            )}
            {when && <span>{when}</span>}
            {cur.venue && <span>{cur.venue}</span>}
          </div>
        </div>
      ),
    });
  }

  return window.__mywant.createCardLayout({
    content: (
      <div className="et-stack">
        {style}
        <div className="et-hero">
          {cur.image_url && <img src={cur.image_url} alt="" />}
          <div className="et-hero-text">
            <div style={{ fontWeight: 700 }}>{name || '(未取得)'}</div>
            {when && <div style={{ fontSize: '0.8em', opacity: 0.9 }}>{when}</div>}
          </div>
        </div>

        {off
          ? <span className="et-off" style={{ color: off.color }}>{off.label}</span>
          : <StepBar saleState={saleState} />}

        <div className="et-facts">
          {cur.venue && <><span className="et-key">会場</span><span className="et-val">{cur.venue}{cur.city ? `（${cur.city}）` : ''}</span></>}
          {price && <><span className="et-key">価格</span><span className="et-val">{price}</span></>}
          {!live && left > 0 && (
            <><span className="et-key">発売まで</span><span className="et-val">{countdown(left)}</span></>
          )}
          {cur.opens_at && <><span className="et-key">発売開始</span><span className="et-val">{String(cur.opens_at).replace('T', ' ').slice(0, 16)}</span></>}
        </div>

        <div className="et-actions">
          {cur.ticket_url && (
            <a
              className={`et-open${live ? ' et-open-live' : ''}`}
              href={cur.ticket_url}
              target="_blank"
              rel="noreferrer"
              onClick={(e) => e.stopPropagation()}
            >
              {live ? '受付ページを開く' : '催しのページ'}
            </a>
          )}
          {id && (
            <button
              className={`et-got${secured ? ' et-got-on' : ''}`}
              onClick={(e) => { e.stopPropagation(); setSecured(id, !secured); }}
            >
              {secured ? '確保済' : '押さえた'}
            </button>
          )}
        </div>
        <span className="et-note">
          購入はしません。ログインと決済は自分の手で — 「押さえた」を押すとこの want が極まります。
        </span>
      </div>
    ),
  });
}

window.__mywant.registerPlugin({
  types: ['event_ticket'],
  ContentSection: EventTicketContentSection,
  hideFinalResult: true,
});
