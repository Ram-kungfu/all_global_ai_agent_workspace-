# 🚀 Deployment Guide

## Option A — Docker (recommended)

### Prerequisites
- Docker + docker compose installed
- Domain (optional, for HTTPS)
- `.env` file filled (copy from `.env.production.example`)

### Steps
```bash
git clone <your-repo> agent_workspace
cd agent_workspace
cp .env.production.example .env
nano .env                        # fill all keys
bash deploy.sh
