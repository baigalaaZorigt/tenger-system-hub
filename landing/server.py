"""Tenger Travel landing page-ийн сервер.

Өөрийн компьютер дээр:  python3 landing/server.py  →  http://localhost:3000
Интернэтэд (Render г.м.): платформ өгсөн PORT дээр, бүх хаягаас (0.0.0.0) хүсэлт хүлээж авна.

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
import posixpath
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict, deque
from datetime import datetime
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote

HERE = os.path.dirname(os.path.abspath(__file__))
PUBLIC = {"/", "/index.html"}  # зөвхөн нүүр хуудас болон assets/ хавтсыг нээнэ
MESSAGES = os.path.join(HERE, "messages.csv")
PORT = int(os.environ.get("PORT", 3000))         # платформ PORT өгвөл түүнийг, үгүй бол 3000
HOST = "0.0.0.0" if "PORT" in os.environ else "127.0.0.1"  # платформ дээр бүх хаягаас, компьютер дээр зөвхөн өөрөөсөө


def load_env(path):
    """.env файлыг уншина (нэмэлт сан шаардахгүй). Аль хэдийн тохируулсан утгыг дарахгүй."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env(os.path.join(HERE, "..", ".env"))
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")  # .env дээр OPENAI_MODEL=... гэж сольж болно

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


class Handler(SimpleHTTPRequestHandler):
    def do_GET(self):
        # "/assets/../server.py", "%2e%2e" гэх мэт хуурсан хаягийг эхлээд жинхэнэ хэлбэрт нь оруулна
        path = posixpath.normpath(unquote(self.path.split("?", 1)[0].split("#", 1)[0]))
        is_asset = path.startswith("/assets/") and os.path.isfile(os.path.join(HERE, path.lstrip("/")))
        if path in PUBLIC or is_asset:  # зөвхөн нүүр хуудас ба assets/ доторх ФАЙЛ (хавтасны жагсаалт биш)
            return super().do_GET()
        self.send_error(404, "Not found")

    def do_HEAD(self):
        self.do_GET()

    def do_POST(self):
        if self.path == "/api/chat":
            return self.chat()
        if self.path != "/contact":
            return self.send_error(404)
        length = min(int(self.headers.get("Content-Length") or 0), 10_000)
        form = parse_qs(self.rfile.read(length).decode("utf-8", "replace"))
        get = lambda k, n: (form.get(k, [""])[0]).strip()[:n]
        row = [datetime.now().strftime("%Y-%m-%d %H:%M"), get("name", 100),
               get("phone", 20), get("tour", 100), get("message", 1000)]
        if row[1] and row[2]:
            new = not os.path.exists(MESSAGES)
            with open(MESSAGES, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["Огноо", "Нэр", "Утас", "Аялал", "Мессеж"])
                w.writerow(row)
        self.send_response(303)
        self.send_header("Location", "/?sent=1#contact")
        self.end_headers()

    # ---------- AI туслах ----------
    def visitor_ip(self):
        """Платформ дээр хүсэлт дамжуулагчаар (proxy) дамжиж ирдэг тул жинхэнэ IP X-Forwarded-For-д байна."""
        forwarded = self.headers.get("X-Forwarded-For", "")
        if HOST == "0.0.0.0" and forwarded:
            return forwarded.split(",")[0].strip()[:64]
        return self.client_address[0]

    def send_json(self, status, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def chat(self):
        if not os.environ.get("OPENAI_API_KEY"):
            return self.send_json(503, {"error": "AI туслах одоогоор тохируулагдаагүй байна. "
                                                 "Түр хүлээгээрэй, эсвэл доорх маягтаар бидэнд бичээрэй."})
        if rate_limited(self.visitor_ip()):
            return self.send_json(429, {"error": "Түр амсхийе 🙂 Хэдэн минутын дараа дахин асуугаарай."})
        try:
            length = min(int(self.headers.get("Content-Length") or 0), 20_000)
            incoming = json.loads(self.rfile.read(length) or b"{}").get("messages", [])
            # Зөвхөн сүүлийн 10 мессеж, тус бүр 500 тэмдэгтээс ихгүй, зөвхөн user/assistant
            history = [{"role": m["role"], "content": str(m["content"])[:500]}
                       for m in incoming[-10:]
                       if isinstance(m, dict) and m.get("role") in ("user", "assistant") and m.get("content")]
        except (ValueError, TypeError, KeyError):
            history = []
        if not history or history[-1]["role"] != "user":
            return self.send_json(400, {"error": "Асуултаа бичээд илгээгээрэй."})
        try:
            return self.send_json(200, {"reply": ask_openai(history)})
        except urllib.error.HTTPError as e:
            print(f"OpenAI алдаа: {e.code} {e.read()[:300]!r}")  # дэлгэрэнгүйг зөвхөн терминалд
        except Exception as e:  # сүлжээ, хугацаа хэтрэх г.м.
            print(f"OpenAI алдаа: {e!r}")
        self.send_json(502, {"error": "Уучлаарай, яг одоо хариулж чадсангүй. Түр хүлээгээд дахин оролдоорой."})


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), partial(Handler, directory=HERE))
    print(f"Tenger Travel landing page: {HOST}:{PORT}  (компьютер дээр: http://localhost:{PORT}, зогсоох: Ctrl+C)", flush=True)
    print("AI туслах:", "бэлэн" if os.environ.get("OPENAI_API_KEY")
          else "OPENAI_API_KEY алга (.env эсвэл платформын Environment Variables) — чат анхааруулга харуулна",
          flush=True)
    server.serve_forever()
