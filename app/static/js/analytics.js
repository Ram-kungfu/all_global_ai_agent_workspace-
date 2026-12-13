// --- SVG chart helpers (no external library) ---

function renderLineChart(container, data, series, opts = {}) {
  // data: [{date, sessions, records, escalations, ...}]
  // series: [{key: 'sessions', color: '#4f46e5', label: 'Sessions'}, ...]
  const W = container.clientWidth || 800;
  const H = opts.height || 260;
  const PAD = { top: 20, right: 20, bottom: 40, left: 50 };
  const innerW = W - PAD.left - PAD.right;
  const innerH = H - PAD.top - PAD.bottom;

  if (!data.length) {
    container.innerHTML = '<div class="empty">No data in this period.</div>';
    return;
  }

  const maxVal = Math.max(1, ...data.flatMap(d => series.map(s => d[s.key] || 0)));
  const xStep = data.length > 1 ? innerW / (data.length - 1) : innerW;

  const x = i => PAD.left + i * xStep;
  const y = v => PAD.top + innerH - (v / maxVal) * innerH;

  let svg = `<svg width="${W}" height="${H}" class="chart-svg">`;

  // grid
  for (let g = 0; g <= 4; g++) {
    const gy = PAD.top + (innerH / 4) * g;
    const val = Math.round(maxVal - (maxVal / 4) * g);
    svg += `<line x1="${PAD.left}" y1="${gy}" x2="${W - PAD.right}" y2="${gy}" stroke="#eef0f6" stroke-width="1"/>`;
    svg += `<text x="${PAD.left - 8}" y="${gy + 4}" text-anchor="end" font-size="10" fill="#6b7183">${val}</text>`;
  }

  // x labels (5 evenly spaced)
  const labelCount = Math.min(5, data.length);
  for (let i = 0; i < labelCount; i++) {
    const idx = Math.floor((data.length - 1) * (i / (labelCount - 1 || 1)));
    const d = data[idx];
    svg += `<text x="${x(idx)}" y="${H - PAD.bottom + 18}" text-anchor="middle" font-size="10" fill="#6b7183">${d.date.slice(5)}</text>`;
  }

  // series paths
  series.forEach(s => {
    const path = data.map((d, i) => `${i === 0 ? 'M' : 'L'} ${x(i)} ${y(d[s.key] || 0)}`).join(' ');
    svg += `<path d="${path}" fill="none" stroke="${s.color}" stroke-width="2" stroke-linejoin="round"/>`;
    // dots
    data.forEach((d, i) => {
      if ((d[s.key] || 0) > 0) {
        svg += `<circle cx="${x(i)}" cy="${y(d[s.key])}" r="3" fill="${s.color}"><title>${d.date}: ${s.label} = ${d[s.key]}</title></circle>`;
      }
    });
  });

  svg += `</svg>`;
  container.innerHTML = svg;
}

function renderBarChart(container, items, opts = {}) {
  // items: [{label, value, color?}]
  const W = container.clientWidth || 800;
  const barH = 28;
  const gap = 10;
  const labelW = 130;
  const H = items.length * (barH + gap) + 20;
  const maxVal = Math.max(1, ...items.map(i => i.value));

  if (!items.length) {
    container.innerHTML = '<div class="empty">No data.</div>';
    return;
  }

  let svg = `<svg width="${W}" height="${H}" class="chart-svg">`;
  items.forEach((it, idx) => {
    const y = 10 + idx * (barH + gap);
    const barW = ((W - labelW - 60) * it.value) / maxVal;
    const color = it.color || '#4f46e5';
    svg += `<text x="0" y="${y + barH/2 + 5}" font-size="12" fill="#1a1d29">${escapeHtml(it.label)}</text>`;
    svg += `<rect x="${labelW}" y="${y}" width="${Math.max(2, barW)}" height="${barH}" rx="4" fill="${color}"><title>${escapeHtml(it.label)}: ${it.value}</title></rect>`;
    svg += `<text x="${labelW + Math.max(2, barW) + 8}" y="${y + barH/2 + 5}" font-size="12" fill="#6b7183">${it.value}</text>`;
  });
  svg += `</svg>`;
  container.innerHTML = svg;
}

// --- Main ---

let _state = { days: 30 };

async function reload() {
  _state.days = parseInt(document.getElementById('period-select').value, 10) || 30;
  const el = (id) => document.getElementById(id);

  try {
    const data = await API.get(`/analytics/all?days=${_state.days}`);
    const ov = data.overview;

    el('kpi-sessions').textContent = ov.sessions;
    el('kpi-messages').textContent = ov.messages;
    el('kpi-records').textContent = ov.records;
    el('kpi-escalations').textContent = ov.escalations;
    el('kpi-rate').textContent = ov.escalation_rate + '%';
    el('kpi-avg').textContent = ov.avg_messages_per_session;

    renderLineChart(el('chart-daily'), data.daily, [
      { key: 'sessions',    color: '#4f46e5', label: 'Sessions' },
      { key: 'records',     color: '#16a34a', label: 'Records' },
      { key: 'escalations', color: '#dc2626', label: 'Escalations' },
    ]);

    // Agent table
    const at = el('agent-table');
    if (!data.agents.length) {
      at.innerHTML = '<div class="empty">No agents yet.</div>';
    } else {
      at.innerHTML = `
        <table>
          <thead><tr>
            <th>Agent</th><th>Status</th><th>Sessions</th><th>Messages</th>
            <th>Records</th><th>Escalations</th><th>Esc %</th><th>Knowledge</th>
          </tr></thead>
          <tbody>
            ${data.agents.map(a => `
              <tr>
                <td><a href="/dashboard/agents/${escapeHtml(a.agent_id)}"><b>${escapeHtml(a.name)}</b></a></td>
                <td>${a.active ? '<span class="badge green">Active</span>' : '<span class="badge gray">Off</span>'}</td>
                <td>${a.sessions}</td>
                <td>${a.messages}</td>
                <td>${a.records}</td>
                <td>${a.escalations}</td>
                <td>${a.escalation_rate > 50
                  ? `<span class="badge red">${a.escalation_rate}%</span>`
                  : a.escalation_rate > 20
                    ? `<span class="badge yellow">${a.escalation_rate}%</span>`
                    : `<span class="badge green">${a.escalation_rate}%</span>`}</td>
                <td>${a.knowledge}</td>
              </tr>`).join('')}
          </tbody>
        </table>`;
    }

    // Escalation reasons bar chart
    const escItems = data.escalations.map(e => ({
      label: e.reason,
      value: e.count,
      color: '#dc2626',
    }));
    renderBarChart(el('chart-escalations'), escItems);

    // Activity feed
    const feed = el('activity-feed');
    if (!data.activity.length) {
      feed.innerHTML = '<div class="empty">No recent activity.</div>';
    } else {
      feed.innerHTML = `
        <table>
          <thead><tr><th>Type</th><th>Agent</th><th>Detail</th><th>Flag</th><th>Time</th></tr></thead>
          <tbody>
            ${data.activity.map(a => `
              <tr>
                <td><span class="badge blue">${escapeHtml(a.type)}</span></td>
                <td>${escapeHtml(a.agent_id)}</td>
                <td><b>${escapeHtml(a.title)}</b>${a.detail ? `<br><span class="muted">${escapeHtml(truncate(a.detail, 80))}</span>` : ''}</td>
                <td>${badgeFor(a.flag)}</td>
                <td class="muted">${fmtDate(a.created_at)}</td>
              </tr>`).join('')}
          </tbody>
        </table>`;
    }
  } catch (err) {
    toast('Analytics error: ' + err.message, 'error');
  }
}

function badgeFor(flag) {
  if (flag === 'escalation') return '<span class="badge red">Escalation</span>';
  if (flag === 'error') return '<span class="badge red">Error</span>';
  if (flag === 'auto') return '<span class="badge green">Auto</span>';
  if (flag === 'ok') return '<span class="badge green">OK</span>';
  return `<span class="badge gray">${escapeHtml(flag)}</span>`;
}

// Re-render charts on resize
let _resizeTimer;
window.addEventListener('resize', () => {
  clearTimeout(_resizeTimer);
  _resizeTimer = setTimeout(reload, 300);
});

document.addEventListener('DOMContentLoaded', reload);
