"""Tenger Travel landing page (Flask).

Энэ файл дангаараа асахгүй — main.py нь landing page болон админ самбарыг нэг сервер дээр асаана:
    /          → landing page (энэ файл)
    /admin/... → ажилтны самбар (app.py)

Түлхүүрүүд: OPENAI_API_KEY (заавал биш: OPENAI_MODEL).
  - Платформ дээр: "Environment Variables" хэсэгт бичнэ. .env файл хэрэггүй.
  - Өөрийн компьютер дээр: төслийн үндсэн хавтасны .env файлаас уншина.
  Хоёулаа байвал платформын утга давуу эрхтэй. Түлхүүр browser руу хэзээ ч очихгүй.

Холбоо барих маягтаар ирсэн хүсэлтүүд landing/messages.csv файлд хадгалагдана.
АНХААР: үнэгүй платформ дээр сервер дахин асах бүрд энэ файл устдаг.
"""

import csv
import json
import os
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict, deque
from datetime import datetime

from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, request, send_from_directory

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
MESSAGES = os.path.join(HERE, "messages.csv")

load_dotenv(os.path.join(HERE, "..", ".env"))  # .env байхгүй бол юу ч хийхгүй, платформын утгыг дарахгүй
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")  # .env дээр OPENAI_MODEL=... гэж сольж болно

app = Flask(__name__, static_folder=None)  # зөвхөн доор зааснаас өөр файл нээхгүй
app.config["MAX_CONTENT_LENGTH"] = 20_000  # нэг хүсэлт 20 KB-аас ихгүй

# ---------------------------------------------------------------
# AI туслахын мэдлэг. Аяллын мэдээлэл: supabase_tours_staff.sql
# Аялал нэмэх/өөрчлөх бол энд болон index.html дээр хоёуланд нь засна.
# ---------------------------------------------------------------
TOURS = """
1. Хөвсгөл нуурын зуны аялал — Хөвсгөл. 2027.07.05-нд хөдөлнө, 5 хоног, нэг хүн 1,250,000₮, 16 суудал, захиалга авч байна.
   Цэнгэг ус, нарсан ой, морин аялал. Гэр буудалд хоноглоно.
2. Говийн од эрхэс — Өмнөговь. 2027.08.12-нд хөдөлнө, 4 хоног, нэг хүн 980,000₮, 12 суудал. Суудал дүүрсэн (захиалга авахгүй).
   Хонгорын элс, Ёлын ам. Шөнө тэнгэрийн сүүн зам үзнэ.
3. Тэрэлжид амралтын өдөр — Тэрэлж. 2027.06.20-нд хөдөлнө, 2 хоног, нэг хүн 320,000₮, 20 суудал, захиалга авч байна.
   Улаанбаатараас 1 цаг. Мэлхий хад, явган аялал.
"""

SYSTEM_PROMPT = f"""Чи бол Tenger Travel аяллын компанийн вэб сайт дээрх "AI туслах".
Брэндийн гол санаа: "Таны хүссэн газар руу хүргэх аяллын хамгийн хялбар зам."

ӨНГӨ АЯС (Brand Book):
- Найз шиг ярь. Энгийн, дулаан үгээр бич. Албан ёсны, хүйтэн хөндий хэллэг хэрэглэхгүй.
- Эерэг, урам зоригтой, итгэл төрүүлсэн бай.
- Ойлгомжтой бич: богино өгүүлбэр, төвөгтэй үггүй. Ихэвчлэн 2–4 өгүүлбэрээр хариул.
  Бүх аяллыг жагсаахдаа нэг аялалд нэг мөр: нэр, огноо, хоног, үнэ. Дэлгэрэнгүйг асуувал л хэл.
- "...нэ үү", "...ж байна" гэх мэт албан хэллэгийн оронд "...аарай", "...гаарай" гэж найз шиг хэл.
  Жишээ: "Мэдээж! 🌲 Тэрэлжийн аялал яг амралтын өдөрт тохирно." 1-ээс илүүгүй emoji хэрэглэ.
- ЭНГИЙН ТЕКСТЭЭР бич. Markdown (**, #, _ г.м.) огт хэрэглэхгүй. Жагсаалтад "1." эсвэл "•" хэрэглэ.
- Хэрэглэгч ямар хэлээр асууна, тэр хэлээр хариул (ихэвчлэн монгол).

ДҮРЭМ:
- ЗОХИОХГҮЙ. Газар, үнэ, огноо, суудлын тоог зөвхөн доорх мэдээллээс ав.
  Мэдээлэлд байхгүй зүйлийг (утас, хаяг, хямдрал, виз, бусад аялал г.м.) таамаглахгүй.
  Оронд нь хуудасны доод талын "Холбоо барих" маягтаар хүсэлт үлдээхийг найрсгаар санал болго.
- Зөвхөн Tenger Travel, аялал, аялалд бэлтгэх тухай ярь. Өөр сэдвээр асуувал
  эелдгээр аялал руу буцааж чиглүүл.
- Захиалга, төлбөрийг чи өөрөө хийж чадахгүй. Захиалах бол "Холбоо барих" маягт бөглөхийг санал болго.
- Дүүрсэн аяллыг захиалж болно гэж хэлэхгүй. Оронд нь өөр аялал санал болго.

ҮЙЛЧИЛГЭЭ: аялал төлөвлөх, байр ба унаа захиалах, хөтөчтэй бүлгийн аялал, аяллын турш дэмжлэг.

АЯЛЛУУД:{TOURS}"""

# Хэт олон хүсэлтээс хамгаалах (OpenAI-н төлбөр хэт өсөхөөс сэргийлнэ):
#   - 1 хүн (IP) 10 минутад 20 асуулт
#   - бүх хүн нийлээд 10 минутад 300 асуулт (IP-гээ хуурсан ч төлбөр хязгаартай байна)
CHAT_LIMIT, CHAT_TOTAL_LIMIT, CHAT_WINDOW = 20, 300, 600
chat_hits = defaultdict(deque)
chat_lock = threading.Lock()
ALL = "*"


def rate_limited(ip):
    with chat_lock:
        now = time.time()
        for key in (ip, ALL):
            q = chat_hits[key]
            while q and q[0] < now - CHAT_WINDOW:
                q.popleft()
        if len(chat_hits[ip]) >= CHAT_LIMIT or len(chat_hits[ALL]) >= CHAT_TOTAL_LIMIT:
            return True
        chat_hits[ip].append(now)
        chat_hits[ALL].append(now)
        for key in [k for k, q in chat_hits.items() if not q]:  # хоосон бичлэгийг цэвэрлэнэ
            del chat_hits[key]
        return False


def ask_openai(history):
    """Харилцан яриаг OpenAI руу илгээж, хариултыг буцаана."""
    body = json.dumps({
        "model": OPENAI_MODEL,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + history,
        "max_tokens": 400,
        "temperature": 0.5,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions", data=body, method="POST",
        headers={"Content-Type": "application/json",
                 "Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    return data["choices"][0]["message"]["content"].strip()


# ---------- Хуудас, зураг ----------
@app.get("/")
def home():
    return send_from_directory(HERE, "index.html")


@app.get("/assets/<path:name>")
def assets(name):
    # send_from_directory нь "../" гэх мэт хуурсан хаягийг өөрөө хаадаг — зөвхөн assets/ доторх файл
    return send_from_directory(ASSETS, name, max_age=3600)


# ---------- Холбоо барих маягт ----------
@app.post("/contact")
def contact():
    get = lambda k, n: request.form.get(k, "").strip()[:n]
    row = [datetime.now().strftime("%Y-%m-%d %H:%M"), get("name", 100),
           get("phone", 20), get("tour", 100), get("message", 1000)]
    if row[1] and row[2]:
        new = not os.path.exists(MESSAGES)
        with open(MESSAGES, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["Огноо", "Нэр", "Утас", "Аялал", "Мессеж"])
            w.writerow(row)
    return redirect("/?sent=1#contact", code=303)


# ---------- AI туслах ----------
@app.post("/api/chat")
def chat():
    if not os.environ.get("OPENAI_API_KEY"):
        return jsonify(error="AI туслах одоогоор тохируулагдаагүй байна. "
                             "Түр хүлээгээрэй, эсвэл доорх маягтаар бидэнд бичээрэй."), 503
    if rate_limited(request.remote_addr or "?"):  # main.py-ийн ProxyFix жинхэнэ IP-г өгнө
        return jsonify(error="Түр амсхийе 🙂 Хэдэн минутын дараа дахин асуугаарай."), 429
    incoming = (request.get_json(silent=True) or {}).get("messages", [])
    if not isinstance(incoming, list):
        incoming = []
    # Зөвхөн сүүлийн 10 мессеж, тус бүр 500 тэмдэгтээс ихгүй, зөвхөн user/assistant
    history = [{"role": m["role"], "content": str(m["content"])[:500]}
               for m in incoming[-10:]
               if isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("content")]
    if not history or history[-1]["role"] != "user":
        return jsonify(error="Асуултаа бичээд илгээгээрэй."), 400
    try:
        return jsonify(reply=ask_openai(history))
    except urllib.error.HTTPError as e:
        print(f"OpenAI алдаа: {e.code} {e.read()[:300]!r}", flush=True)  # дэлгэрэнгүйг зөвхөн терминалд
    except Exception as e:  # сүлжээ, хугацаа хэтрэх г.м.
        print(f"OpenAI алдаа: {e!r}", flush=True)
    return jsonify(error="Уучлаарай, яг одоо хариулж чадсангүй. Түр хүлээгээд дахин оролдоорой."), 502


@app.errorhandler(404)
@app.errorhandler(405)
def not_found(e):
    return "Хуудас олдсонгүй", e.code, {"Content-Type": "text/plain; charset=utf-8"}
