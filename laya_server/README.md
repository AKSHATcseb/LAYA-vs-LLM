---
title: SQAM LAYA Server
emoji: ⚖️
colorFrom: teal
colorTo: indigo
sdk: docker
app_port: 7860
suggested_hardware: cpu-basic
pinned: false
---

# SQAM LAYA Inference Server (`laya-serve`)

Standalone HTTP inference server exposing the **LAYA System-1** verifier (`convaiinnovations/laya`) over `/v1/systemone` and `/health` so **SQAM Quality Lab** on Vercel can run Hybrid LAYA verification without exceeding Vercel's 250 MB serverless bundle limit.

## 1. Hosting Options (Minimum 2–4 GB RAM Required)

> **Note:** Hugging Face currently requires a **PRO** subscription to host Docker/Gradio Spaces (`HTTP 402`), and Render's 512 MB free tier is too small for the ~842 MB `model.safetensors` weights + PyTorch.

### Option A: Modal.com (Free $30/month credits, Auto-scales to Zero)
```powershell
pip install modal
modal setup
modal deploy laya_server/modal_app.py
```
Modal prints a permanent `https://<workspace>--sqam-laya-server-web.modal.run` URL.

### Option B: Hugging Face Spaces (Requires HF PRO)
1. Create a **Docker** Space at [huggingface.co/new-space](https://huggingface.co/new-space).
2. Upload `Dockerfile` and `README.md` from `laya_server/`.
3. *(Optional)* Add `LAYA_API_KEY` in Space Settings → Variables and secrets.
4. Wait for `/health` to return `{"status": "ok", "loaded": ["english"]}` and copy `https://<user>-<space>.hf.space`.

### Option C: Local Machine + Cloudflare Quick Tunnel (100% Free, Zero Sign-up)
```powershell
# Terminal 1: start laya-serve using cached weights
$env:LAYA_MODELS="english"; $env:LAYA_PORT="7860"; C:\Python314\python.exe -m laya.serve

# Terminal 2: expose via HTTPS tunnel
cloudflared tunnel --url http://localhost:7860
```

## 2. Connect to SQAM Quality Lab on Vercel
Either:
- **Permanent (all users):** Set `LAYA_BASE_URL` (and optional `LAYA_API_KEY`) in **Vercel Dashboard → `sqam-quality-lab` → Settings → Environment Variables**, then run `vercel --prod`.
- **Per-Browser (instant, no redeploy):** Open **Settings → Verification Method** in the SQAM Quality Lab UI, paste your Space URL into **Remote LAYA Server URL**, click **Test Connection**, and click **Save**.
