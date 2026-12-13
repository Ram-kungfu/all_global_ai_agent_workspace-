# 🛠️ Operations Runbook

## Daily
- Check `curl /health`
- Check dashboard for escalation count
- Review `webhook_logs` for failures

## Weekly
- `bash scripts/backup_db.sh` (or verify cron ran)
- Review analytics — conversion, escalation rate
- Rotate logs: `docker compose logs` capped at 10MB×5

## Monthly
- Review agent performance (per-agent table)
- Update knowledge bases from new FAQs
- Test end-to-end: create chat, verify record
- Test escalation: say "manager" → verify Slack/email/WhatsApp

## Common issues

**Server won't start**
```bash
docker compose logs --tail=100
