"""Tenger Travel: landing page ба ажилтны самбарыг НЭГ сервер дээр асаана.

    /          → landing page   (landing/server.py)
    /admin/... → ажилтны самбар (app.py)

Өөрийн компьютер дээр:   .venv/bin/python main.py   →  http://localhost:3000
Интернэтэд (Render):     gunicorn main:app --workers 1 --threads 8 --bind 0.0.0.0:$PORT
"""

import os

from werkzeug.middleware.dispatcher import DispatcherMiddleware
from werkzeug.middleware.proxy_fix import ProxyFix

from app import app as admin_app
from landing.server import app as landing_app

ON_PLATFORM = "PORT" in os.environ  # Render г.м. платформ PORT өгдөг

app = DispatcherMiddleware(landing_app, {"/admin": admin_app})

if ON_PLATFORM:
    # Платформ дээр хүсэлт дамжуулагчаар (proxy) ирдэг. Жинхэнэ хэрэглэгчийн IP-г
    # X-Forwarded-For-оос авна — эс бөгөөс бүх хүн нэг IP мэт харагдаж,
    # нэг хүний буруу нууц үг бүх хүнийг түгжинэ.
    app = ProxyFix(app, x_for=1, x_proto=1, x_host=1)


if __name__ == "__main__":
    from werkzeug.serving import run_simple

    port = int(os.environ.get("PORT", 3000))
    host = "0.0.0.0" if ON_PLATFORM else "127.0.0.1"  # компьютер дээр зөвхөн өөрөөсөө
    print(f"Landing page:   http://localhost:{port}/")
    print(f"Ажилтны самбар: http://localhost:{port}/admin/")
    print("AI туслах:", "бэлэн" if os.environ.get("OPENAI_API_KEY") else "OPENAI_API_KEY алга", flush=True)
    run_simple(host, port, app, threaded=True)
