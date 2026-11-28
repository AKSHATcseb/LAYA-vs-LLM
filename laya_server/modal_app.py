"""
Serverless container deployment for `laya-serve` on Modal.com (4 GB RAM, auto-scales to zero).
Deploy:
    pip install modal
    modal setup
    modal deploy laya_server/modal_app.py
Then copy the printed `.modal.run` URL into Settings -> Remote LAYA Endpoint (or LAYA_BASE_URL on Vercel).
"""

import modal

image = (
    modal.Image.debian_slim(python_version="3.11")
    .pip_install("laya[serve]>=0.4.15")
    .env({
        "LAYA_MODELS": "english",
        "LAYA_DEFAULT_MODEL": "english",
        "LAYA_PRELOAD": "1",
        "LAYA_THREADS": "2",
    })
)

app = modal.App("sqam-laya-server")


@app.function(
    image=image,
    memory=4096,
    cpu=2.0,
    timeout=120,
)
@modal.asgi_app()
def web():
    from laya.serve import create_app

    return create_app()
