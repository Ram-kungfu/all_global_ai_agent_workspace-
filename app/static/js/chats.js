async function loadAgentFilter() {
  try {
    const agents = await API.get('/agents');
    const sel = document.getElementById('agent-filter');
    agents.forEach(a => {
      const opt = document.createElement('option');
      opt.value = a.id;
      opt.textContent = a.name;
      sel.appendChild(opt);
    });
  } catch {}
}

async function loadChats() {
  const el = document.getElementById('chats-list');
  const agentId = document.getElementById('agent-filter').value;
  const qs = agentId ? `?agent_id=${encodeURIComponent(agentId)}` : '';
  try {
    const sessions = await API.get('/chat/sessions' + qs);
    if (!sessions.length) {
      el.innerHTML = '<div class="empty">No chats yet.</div>';
      return;
    }
    el.innerHTML = `
      <table>
        <thead><tr><th>Session ID</th><th>Agent</th><th>Started</th><th></th></tr></thead>
        <tbody>
          ${sessions.map(s => `
            <tr>
              <td class="mono">${escapeHtml(s.id)}</td>
              <td><a href="/dashboard/agents/${escapeHtml(s.agent_id)}">${escapeHtml(s.agent_id)}</a></td>
              <td class="muted">${fmtDate(s.created_at)}</td>
              <td style="text-align:right"><a class="btn small" href="/dashboard/chats/${escapeHtml(s.id)}">Open</a></td>
            </tr>`).join('')}
        </tbody>
      </table>`;
  } catch (err) {
    el.innerHTML = `<div class="empty">Error: ${escapeHtml(err.message)}</div>`;
  }
}

document.addEventListener('DOMContentLoaded', async () => {
  await loadAgentFilter();
  loadChats();
});
