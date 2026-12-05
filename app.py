"""
OliveTech AI Assistant - FIXED VERSION
Fixes:
1. Frontend NEVER talks to Supabase directly (no anon key in browser)
2. Backend ONLY uses SUPABASE_SERVICE_ROLE_KEY (server env var)
3. RLS stays locked down - service_role bypasses RLS safely
4. Chat + History + Leads all go through /api/* endpoints
5. device_id is validated + consistent (8-40 chars)
6. All DB errors are logged + returned as clean JSON, not silent fails

Run:
  pip install flask requests
  export SUPABASE_URL="https://YOUR-PROJECT.supabase.co"
  export SUPABASE_SERVICE_ROLE_KEY="your-service_role-key"
  python app.py
On Render: set those 2 env vars in Dashboard > Environment. Never commit keys.
"""
import os, re, json, uuid
from datetime import datetime, timezone
import requests
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SERVICE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")

# ---------- Helpers ----------
def db_headers():
    return {
        "apikey": SERVICE_KEY,
        "Authorization": f"Bearer {SERVICE_KEY}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }

def clean_device_id(raw):
    """device_id must be 8-40 chars for chat_messages table."""
    if not raw or not isinstance(raw, str):
        return None
    d = re.sub(r"[^A-Za-z0-9_-]", "", raw.strip())[:40]
    if len(d) < 8:
        return None
    return d

def get_device_id():
    # Priority: ?d= in URL > header > body > cookie > generate new
    d = request.args.get("d") or request.headers.get("X-Device-Id")
    if not d and request.is_json:
        d = (request.get_json(silent=True) or {}).get("device_id")
    d = clean_device_id(d)
    if not d:
        d = uuid.uuid4().hex[:16]
    return d

def supabase_insert(table, payload):
    if not SUPABASE_URL or not SERVICE_KEY:
        return None, "Server misconfigured: SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY missing"
    try:
        r = requests.post(f"{SUPABASE_URL}/rest/v1/{table}", headers=db_headers(), json=payload, timeout=10)
        if r.status_code not in (200, 201):
            app.logger.error(f"Supabase insert {table} failed {r.status_code}: {r.text[:500]}")
            return None, f"Database error {r.status_code}"
        return r.json(), None
    except Exception as e:
        app.logger.exception(e)
        return None, str(e)

def supabase_select(table, params):
    if not SUPABASE_URL or not SERVICE_KEY:
        return [], "Server misconfigured"
    try:
        r = requests.get(f"{SUPABASE_URL}/rest/v1/{table}", headers=db_headers(), params=params, timeout=10)
        if r.status_code != 200:
            app.logger.error(f"Supabase select {table} failed {r.status_code}: {r.text[:500]}")
            return [], f"Database error {r.status_code}"
        return r.json(), None
    except Exception as e:
        app.logger.exception(e)
        return [], str(e)

# ---------- Assistant Brain (rule-based, works without OpenAI) ----------
SERVICES = {
    "web": "Web Design & Development",
    "app": "Mobile App Development",
    "graphic": "Graphic Design & Branding",
    "marketing": "Digital Marketing",
    "ecommerce": "E-Commerce Solutions",
    "support": "IT Support & Maintenance",
}

def assistant_reply(text, device_id):
    t = text.lower()
    if any(k in t for k in ["price", "cost", "how much", "quote", "pricing"]):
        return ("Great question! Pricing depends on the scope. A simple business website usually starts lower than a full e-commerce or custom app.\n\n"
                "Tell me: 1) What service do you need? 2) Do you already have a logo / content? 3) When do you need it?\n\n"
                "Or tap 'Request a Service' and I'll save your details for the OliveTech team.")
    if any(k in t for k in ["web", "website", "site"]):
        return ("We build fast, mobile-friendly websites for businesses in PNG and beyond — business sites, portfolios, booking sites and online stores.\n\n"
                "Want me to start a request for Web Design? Just tell me your business name and what you want the site to do.")
    if any(k in t for k in ["app", "mobile", "android", "iphone", "ios"]):
        return ("Yes! We build mobile apps for Android & iOS — from simple booking / ordering apps to full business apps.\n\n"
                "What should your app do? Tell me the main feature and I'll help you outline it.")
    if any(k in t for k in ["logo", "graphic", "brand", "poster", "flyer"]):
        return ("We do logos, branding, posters, flyers, social media designs and full brand kits.\n\n"
                "Do you have colours / a style in mind? Send a short description and we'll design from that.")
    if any(k in t for k in ["market", "advert", "social media", "facebook", "promo"]):
        return ("We help with Facebook / social media marketing, ads setup, and content design to get you more customers.\n\n"
                "What are you promoting, and who is it for?")
    if any(k in t for k in ["contact", "phone", "email", "location", "where"]):
        return ("You can reach OliveTech via this chat — just tap 'Request a Service' and leave your name + phone, and the team will call you back.\n\n"
                "Or tell me what you need and I'll save it as a lead right here.")
    if any(k in t for k in ["hi", "hello", "hey", "good morning", "good afternoon", "yo"]):
        return ("Hello! 👋 Welcome to OliveTech. I can help with websites, apps, graphic design, marketing and more.\n\n"
                "What are you looking to build today? Try tapping a Quick Service below.")
    return ("Thanks for that! I can help with Web Design, App Development, Graphic Design, Marketing, E-Commerce and IT Support.\n\n"
            "Tell me a bit more about what you need — for example: 'I need a website for my shop' — and I'll guide you.\n\n"
            "If you want a callback, tap 'Request a Service'.")

# ---------- API ----------
@app.route("/api/health")
def health():
    return jsonify({"ok": True, "supabase_configured": bool(SUPABASE_URL and SERVICE_KEY), "time": datetime.now(timezone.utc).isoformat()})

@app.route("/api/history")
def history():
    device_id = get_device_id()
    chat_id = request.args.get("chat_id", "default")
    rows, err = supabase_select("chat_messages", {
        "device_id": f"eq.{device_id}",
        "chat_id": f"eq.{chat_id}",
        "order": "created_at.asc",
        "limit": "100",
    })
    if err:
        return jsonify({"ok": False, "error": err, "messages": []}), 500
    messages = [{"role": r["role"], "content": r["content"]} for r in rows]
    return jsonify({"ok": True, "device_id": device_id, "messages": messages})

@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    device_id = get_device_id()
    chat_id = data.get("chat_id") or "default"
    text = (data.get("message") or "").strip()
    if not text:
        return jsonify({"ok": False, "error": "Message is empty"}), 400
    if len(text) > 8000:
        return jsonify({"ok": False, "error": "Message too long"}), 400

    # 1. Save user message
    _, err = supabase_insert("chat_messages", {
        "device_id": device_id, "chat_id": chat_id, "role": "user", "content": text, "kind": "chat"
    })
    if err:
        return jsonify({"ok": False, "error": err}), 500

    # 2. Generate reply
    reply = assistant_reply(text, device_id)

    # 3. Save assistant message (if this fails, still return reply so UI doesn't hang)
    _, err2 = supabase_insert("chat_messages", {
        "device_id": device_id, "chat_id": chat_id, "role": "assistant", "content": reply, "kind": "chat"
    })
    if err2:
        app.logger.error(f"Failed to save assistant msg: {err2}")

    return jsonify({"ok": True, "reply": reply, "device_id": device_id})

@app.route("/api/lead", methods=["POST"])
def lead():
    data = request.get_json(silent=True) or {}
    device_id = get_device_id()
    name = (data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    service = (data.get("service") or "").strip()
    message = (data.get("message") or "").strip()
    if len(name) < 2 or len(name) > 80:
        return jsonify({"ok": False, "error": "Name must be 2-80 characters"}), 400
    if len(phone) < 7 or len(phone) > 20:
        return jsonify({"ok": False, "error": "Phone must be 7-20 characters"}), 400
    if not service:
        return jsonify({"ok": False, "error": "Please choose a service"}), 400
    _, err = supabase_insert("leads", {
        "name": name, "phone": phone, "service": service,
        "message": message[:1000], "device_id": device_id, "notification_status": "pending"
    })
    if err:
        return jsonify({"ok": False, "error": err}), 500
    # Also log it in chat so it shows in history
    supabase_insert("chat_messages", {
        "device_id": device_id, "chat_id": data.get("chat_id") or "default",
        "role": "assistant", "content": f"✅ Request saved! Thanks {name}, OliveTech will contact you on {phone} about {service}.", "kind": "lead"
    })
    return jsonify({"ok": True, "message": "Request saved! OliveTech will contact you soon."})

# ---------- Frontend (same look as your screenshot, but fixed) ----------
HTML = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OliveTech AI Assistant</title>
<style>
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#f1f5f9;color:#0f172a}
header{background:#0f766e;color:#fff;padding:14px 16px;display:flex;align-items:center;gap:12px;position:sticky;top:0}
.logo{width:44px;height:44px;border-radius:50%;background:#f59e0b;display:grid;place-items:center;font-size:22px}
header h1{font-size:18px;margin:0}header p{margin:2px 0 0;opacity:.85;font-size:13px}
.wrap{max-width:760px;margin:0 auto;padding:16px}
.card{background:#fff;border-radius:16px;padding:16px;box-shadow:0 2px 10px rgba(0,0,0,.06);margin-bottom:14px}
.quick{display:flex;gap:8px;flex-wrap:wrap}.quick button{border:1px solid #e2e8f0;background:#f8fafc;padding:8px 12px;border-radius:999px;cursor:pointer}
#chat{height:380px;overflow:auto;display:flex;flex-direction:column;gap:10px}
.msg{max-width:82%;padding:10px 12px;border-radius:14px;line-height:1.45;white-space:pre-wrap}
.user{align-self:flex-end;background:#0f766e;color:#fff}.bot{align-self:flex-start;background:#f1f5f9}
.row{display:flex;gap:8px}input,select,textarea{width:100%;padding:11px;border:1px solid #e2e8f0;border-radius:10px}
button.send{background:#0f766e;color:#fff;border:0;padding:11px 18px;border-radius:10px;cursor:pointer;white-space:nowrap}
.top{display:flex;justify-content:space-between;align-items:center}.top button{background:#fff;border:1px solid #e2e8f0;padding:6px 10px;border-radius:999px;cursor:pointer}
#status{font-size:12px;color:#64748b}
</style></head><body>
<header><div class="logo">🌿</div><div><h1>OliveTech AI Assistant</h1><p>Your AI-powered business assistant</p></div></header>
<div class="wrap">
<div class="card"><div class="top"><b>💬 Chat</b><div><button onclick="loadHistory()">History</button> <button onclick="newChat()">New Chat</button></div></div>
<p id="status">Connecting...</p><div id="chat"></div>
<div class="row" style="margin-top:10px"><input id="msg" placeholder="Type your message..." onkeydown="if(event.key==='Enter')send()"><button class="send" onclick="send()">Send</button></div></div>
<div class="card"><b>⚡ Quick Services</b><div class="quick" style="margin-top:10px">
<button onclick="quick('I need a website')">🌐 Web Design</button><button onclick="quick('I need a mobile app')">📱 App Development</button>
<button onclick="quick('I need a logo / graphic design')">🎨 Graphic Design</button><button onclick="quick('I need marketing help')">📣 Marketing</button>
<button onclick="quick('How much does it cost?')">💰 Pricing</button><button onclick="document.getElementById('lead').scrollIntoView({behavior:'smooth'})">📝 Request a Service</button></div></div>
<div class="card" id="lead"><b>📝 Request a Service</b><p style="color:#64748b;font-size:13px">Fill this and OliveTech will call you back.</p>
<input id="name" placeholder="Your name"><br><br><input id="phone" placeholder="Phone number"><br><br>
<select id="service"><option value="">Choose service...</option><option>Web Design & Development</option><option>Mobile App Development</option><option>Graphic Design & Branding</option><option>Digital Marketing</option><option>E-Commerce Solutions</option><option>IT Support & Maintenance</option></select><br><br>
<textarea id="lmsg" placeholder="Tell us about your project..."></textarea><br><br><button class="send" style="width:100%" onclick="sendLead()">Submit Request</button><p id="leadStatus"></p></div>
</div>
<script>
let deviceId = new URLSearchParams(location.search).get('d') || localStorage.getItem('olive_device') || Math.random().toString(36).slice(2,18);
localStorage.setItem('olive_device', deviceId);
let chatId = localStorage.getItem('olive_chat') || 'default';
function bubble(role, text){const d=document.getElementById('chat');const el=document.createElement('div');el.className='msg '+(role==='user'?'user':'bot');el.textContent=text;d.appendChild(el);d.scrollTop=d.scrollHeight}
async function loadHistory(){
  document.getElementById('chat').innerHTML='';
  try{const r=await fetch(`/api/history?d=${deviceId}&chat_id=${chatId}`);const j=await r.json();
    document.getElementById('status').textContent = j.ok ? 'Connected ✓' : 'History error: '+j.error;
    if(j.messages && j.messages.length){j.messages.forEach(m=>bubble(m.role,m.content))} else {bubble('assistant','Hello! 👋 Welcome to OliveTech. I can help with websites, apps, graphic design, marketing and more.\n\nWhat are you looking to build today?')}
  }catch(e){document.getElementById('status').textContent='Cannot reach server - check Render logs';}
}
async function send(){
  const inp=document.getElementById('msg');const text=inp.value.trim();if(!text)return;inp.value='';bubble('user',text);
  try{const r=await fetch(`/api/chat?d=${deviceId}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:text,device_id:deviceId,chat_id:chatId})});
    const j=await r.json(); if(j.ok) bubble('assistant',j.reply); else bubble('assistant','⚠️ '+j.error);
  }catch(e){bubble('assistant','⚠️ Server not reachable. Please try again.')}
}
function quick(t){document.getElementById('msg').value=t;send()}
function newChat(){chatId='chat_'+Date.now();localStorage.setItem('olive_chat',chatId);document.getElementById('chat').innerHTML='';bubble('assistant','New chat started! What do you need help with?')}
async function sendLead(){
  const body={name:document.getElementById('name').value,phone:document.getElementById('phone').value,service:document.getElementById('service').value,message:document.getElementById('lmsg').value,device_id:deviceId,chat_id:chatId};
  const r=await fetch(`/api/lead?d=${deviceId}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const j=await r.json(); document.getElementById('leadStatus').textContent = j.ok ? j.message : '⚠️ '+j.error;
  if(j.ok) bubble('assistant',`✅ Request saved! Thanks ${body.name}, OliveTech will contact you on ${body.phone} about ${body.service}.`);
}
loadHistory();
</script></body></html>"""

@app.route("/")
def index():
    return render_template_string(HTML)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
