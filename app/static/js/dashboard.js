console.log("Dashboard JS loaded successfully!");

async function loadAll() {
  try {
    const results = await Promise.allSettled([
      API.get('/agents'),
      API.get('/records'),
      API.get('/chat/sessions'),
      API.get('/webhooks/status'),
      API.get('/whatsapp/status'),
    ]);

    const agents = (results[0].status === 'fulfilled' && results[0].value) ? results[0].value : [];
    const records = (results[1].status === 'fulfilled' && results[1].value) ? results[1].value : [];
    const sessions = (results[2].status === 'fulfilled' && results[2].value) ? results[2].value : [];
    const webhookStatus = (results[3].status === 'fulfilled' && results[3].value) ? results[3].value : {};
    const waStatus = (results[4].status === 'fulfilled' && results[4].value) ? results[4].value : {};

    document.getElementById('stat-agents').textContent = agents.length;
    document.getElementById('stat-records').textContent = records.length;
    document.getElementById('stat-chats').textContent = sessions.length;

    const escalations = records.filter(r => r.needs_human).length;
    document.getElementById('stat-escalations').textContent = escalations;

    const waEl = document.getElementById('stat-whatsapp');
    if (waStatus.configured) {
      waEl.textContent = 'Ready';
      waEl.className = 'stat-value green';
      waEl.style.fontSize = '18px';
    } else {
      waEl.textContent = 'Off';
      waEl.className = 'stat-value muted';
      waEl.style.fontSize = '22px';
    }

    const channels = [
      webhookStatus.slack_ready ? 'Slack' : null,
      webhookStatus.email_ready ? 'Email' : null,
      webhookStatus.whatsapp_ready ? 'WhatsApp' : null,
    ].filter(Boolean);
    const whEl = document.getElementById('stat-webhooks');
    whEl.textContent = channels.length ? channels.join(' + ') : 'None';
    whEl.style.fontSize = channels.length ? '14px' : '22px';

    renderRecords(records.slice(0, 5));
    renderChats(sessions.slice(0, 5));
  } catch (err) {
    toast('Load error: ' + err.message, 'error');
  }
}

function renderRecords(records) {
  const el = document.getElementById('recent-records');
  if (!records.length) {
    el.innerHTML = '<div class="empty">No records yet.</div>';
    return;
  }
  el.innerHTML = `
    <table>
      <thead><tr><th>Name</th><th>Phone</th><th>Agent</th><th>Source</th><th>Status</th><th>Time</th></tr></thead>
      <tbody>
        ${records.map(r => `
          <tr>
            <td>${escapeHtml(r.caller_name || '—')}</td>
            <td>${escapeHtml(r.phone || '—')}</td>
            <td><a href="/dashboard/agents/${escapeHtml(r.agent_id)}">${escapeHtml(r.agent_id)}</a></td>
            <td><span class="badge ${r.source === 'whatsapp' ? 'green' : 'blue'}">${escapeHtml(r.source || 'chat')}</span></td>
            <td>${r.needs_human
              ? '<span class="badge red">Escalated</span>'
              : '<span class="badge green">Auto</span>'}</td>
            <td class="muted">${fmtDate(r.created_at)}</td>
          </tr>`).join('')}
      </tbody>
    </table>`;
}

function renderChats(sessions) {
  const el = document.getElementById('recent-chats');
  if (!sessions.length) {
    el.innerHTML = '<div class="empty">No chats yet.</div>';
    return;
  }
  el.innerHTML = `
    <table>
      <thead><tr><th>Session</th><th>Agent</th><th>Channel</th><th>Started</th><th></th></tr></thead>
      <tbody>
        ${sessions.map(s => `
          <tr>
            <td class="mono">${escapeHtml(s.id)}</td>
            <td>${escapeHtml(s.agent_id)}</td>
            <td><span class="badge ${s.channel === 'whatsapp' ? 'green' : 'blue'}">${escapeHtml(s.channel || 'chat')}</span></td>
            <td class="muted">${fmtDate(s.created_at)}</td>
            <td><a href="/dashboard/chats/${escapeHtml(s.id)}" class="btn small">View</a></td>
          </tr>`).join('')}
      </tbody>
    </table>`;
}

document.addEventListener('DOMContentLoaded', loadAll);
