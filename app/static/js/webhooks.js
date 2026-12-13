async function loadStatus() {
  try {
    const s = await API.get('/webhooks/status');
    setChannel('ch-slack', s.slack_ready);
    setChannel('ch-email', s.email_ready);
    setChannel('ch-whatsapp', s.whatsapp_ready);
  } catch (err) {
    toast('Status error: ' + err.message, 'error');
  }
}

function setChannel(id, ready) {
  const el = document.getElementById(id);
  el.textContent = ready ? '✅ Ready' : '— Off';
  el.className = 'stat-value ' + (ready ? 'green' : 'muted');
  el.style.fontSize = '16px';
}

async function sendTest() {
  const msg = document.getElementById('test-msg').value || 'Test';
  try {
    const res = await API.post('/webhooks/test', { message: msg });
    const parts = [];
    if (res.sent?.length) parts.push('Sent: ' + res.sent.join(', '));
    if (res.failed?.length) parts.push('Failed: ' + res.failed.join(', '));
    if (res.skipped?.length) parts.push('Skipped: ' + res.skipped.join(', '));
    toast(parts.join(' | ') || 'Done', res.failed?.length ? 'error' : 'success');
    setTimeout(loadLogs, 800);
  } catch (err) {
    toast('Test failed: ' + err.message, 'error');
  }
}

async function loadLogs() {
  const el = document.getElementById('logs-list');
  try {
    const logs = await API.get('/webhooks/logs?limit=50');
    if (!logs.length) {
      el.innerHTML = '<div class="empty">No webhook deliveries yet.</div>';
      return;
    }
    el.innerHTML = `
      <table>
        <thead><tr><th>#</th><th>Channel</th><th>Status</th><th>Agent</th><th>Session</th><th>Error</th><th>Time</th></tr></thead>
        <tbody>
          ${logs.map(l => `
            <tr>
              <td class="mono">${l.id}</td>
              <td><b>${escapeHtml(l.channel)}</b></td>
              <td>${l.status === 'ok'
                ? '<span class="badge green">OK</span>'
                : '<span class="badge red">Error</span>'}</td>
              <td>${escapeHtml(l.agent_id || '—')}</td>
              <td class="mono">${escapeHtml(truncate(l.session_id, 20) || '—')}</td>
              <td class="muted">${escapeHtml(truncate(l.error, 60) || '—')}</td>
              <td class="muted">${fmtDate(l.created_at)}</td>
            </tr>`).join('')}
        </tbody>
      </table>`;
  } catch (err) {
    el.innerHTML = `<div class="empty">Error: ${escapeHtml(err.message)}</div>`;
  }
}

document.addEventListener('DOMContentLoaded', () => {
  loadStatus();
  loadLogs();
});
