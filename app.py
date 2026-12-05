"""
OliveTech AI Assistant - v2 POLISHED + BILINGUAL (English / Tok Pisin)
- Language toggle on dashboard: EN | Tok Pisin
- Assistant replies in the selected language
- Chat + History + Leads via backend only (service_role key, never in browser)
- RLS stays locked, frontend never talks to Supabase directly
Env on Render:
  SUPABASE_URL
  SUPABASE_SERVICE_ROLE_KEY  (Secret key from Supabase)
"""
import os, re, uuid
from datetime import datetime, timezone
import requests
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SERVICE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")

def db_headers():
    return {"apikey": SERVICE_KEY, "Authorization": f"Bearer {SERVICE_KEY}",
            "Content-Type": "application/json", "Prefer": "return=representation"}
def clean_device_id(raw):
    if not raw or not isinstance(raw, str): return None
    d = re.sub(r"[^A-Za-z0-9_-]", "", raw.strip())[:40]
    return d if len(d) >= 8 else None
def get_device_id():
    d = request.args.get("d") or request.headers.get("X-Device-Id")
    if not d and request.is_json:
        d = (request.get_json(silent=True) or {}).get("device_id")
    d = clean_device_id(d)
    return d or uuid.uuid4().hex[:16]
def get_lang():
    lang = (request.args.get("lang") or "").lower()
    if lang not in ("en", "tpi"): 
        if request.is_json:
            lang = (request.get_json(silent=True) or {}).get("language", "")
    return "tpi" if str(lang).lower().startswith("tpi") or str(lang).lower() in ("tok pisin","tokpisin") else "en"

def supabase_insert(table, payload):
    if not SUPABASE_URL or not SERVICE_KEY:
        return None, "Server misconfigured: SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY missing"
    try:
        r = requests.post(f"{SUPABASE_URL}/rest/v1/{table}", headers=db_headers(), json=payload, timeout=10)
        if r.status_code not in (200, 201):
            app.logger.error(f"Insert {table} {r.status_code}: {r.text[:500]}")
            return None, f"Database error {r.status_code}"
        return r.json(), None
    except Exception as e:
        app.logger.exception(e); return None, str(e)
def supabase_select(table, params):
    if not SUPABASE_URL or not SERVICE_KEY: return [], "Server misconfigured"
    try:
        r = requests.get(f"{SUPABASE_URL}/rest/v1/{table}", headers=db_headers(), params=params, timeout=10)
        if r.status_code != 200:
            app.logger.error(f"Select {table} {r.status_code}: {r.text[:500]}")
            return [], f"Database error {r.status_code}"
        return r.json(), None
    except Exception as e:
        app.logger.exception(e); return [], str(e)

# ---------- Bilingual Assistant ----------
def assistant_reply(text, lang):
    t = text.lower()
    if lang == "tpi":
        if any(k in t for k in ["price","cost","how much","quote","pricing","praes","pe"]):
            return ("Gutpela askim! Prais i depend long wok yu laikim. Simpel website i cheap moa, na bikpela online shop o app i moa.\n\nTokim mi: 1) Wanem service yu laikim? 2) Yu gat logo / samting pinis? 3) Yu laikim wanem taim?\n\nO presim 'Askim Service' na mipela bai kisim nem na namba bilong yu.")
        if any(k in t for k in ["web","website","site","websait"]):
            return ("Yes! Mipela mekim gutpela websait we i wok gut long fon — bisnis websait, portfolio, buking websait na online shop.\n\nYu laik mipela statim Web Design? Tokim mi nem bilong bisnis bilong yu na websait i mas mekim wanem.")
        if any(k in t for k in ["app","mobile","android","iphone","ios","ap"]):
            return ("Yes! Mipela mekim app long Android na iPhone — from simpel buking / oda app i go long bikpela bisnis app.\n\nApp bilong yu i mas mekim wanem? Tokim mi nambawan samting na mipela bai helpim yu.")
        if any(k in t for k in ["logo","graphic","brand","poster","flyer","dizain"]):
            return ("Mipela mekim logo, branding, poster, flyer, na dizain bilong social media.\n\nYu gat kala / style yu laikim? Tokim mi liklik stori na mipela bai dizainim long en.")
        if any(k in t for k in ["market","advert","social media","facebook","promo","maket"]):
            return ("Mipela helpim long Facebook / social media maketing, ads, na content dizain bilong kisim moa kastoma.\n\nYu laik salim wanem, na husat i mas lukim?")
        if any(k in t for k in ["contact","phone","email","location","where","namba","we"]):
            return ("Yu ken toktok long OliveTech long dispela chat — presim 'Askim Service' na lusim nem na fon namba, na tim bai kolim yu bek.\n\nO tokim mi wanem yu nidim na mipela bai sev im hia.")
        if any(k in t for k in ["hi","hello","hey","good morning","good afternoon","yo","halo","gude","moning","apinun"]):
            return ("Halo! 👋 Welkam long OliveTech. Mi ken helpim yu long websait, app, graphic dizain, maketing na moa.\n\nYu laik wokim wanem tude? Presim wanpela Quick Service long daunbilo.")
        return ("Tenkyu! Mi ken helpim yu long Web Design, App Development, Graphic Design, Marketing, E-Commerce na IT Support.\n\nTokim mi moa long wanem yu nidim — olsem: 'Mi nidim websait bilong shop bilong mi' — na mi bai gidim yu.\n\nSapos yu laik mipela kolim yu bek, presim 'Askim Service'.")
    # English (default)
    if any(k in t for k in ["price","cost","how much","quote","pricing"]):
        return ("Great question! Pricing depends on the scope. A simple business website usually starts lower than a full e-commerce or custom app.\n\nTell me: 1) What service do you need? 2) Do you already have a logo / content? 3) When do you need it?\n\nOr tap 'Request a Service' and I'll save your details for the OliveTech team.")
    if any(k in t for k in ["web","website","site"]):
        return ("We build fast, mobile-friendly websites for businesses in PNG and beyond — business sites, portfolios, booking sites and online stores.\n\nWant me to start a request for Web Design? Just tell me your business name and what you want the site to do.")
    if any(k in t for k in ["app","mobile","android","iphone","ios"]):
        return ("Yes! We build mobile apps for Android & iOS — from simple booking / ordering apps to full business apps.\n\nWhat should your app do? Tell me the main feature and I'll help you outline it.")
    if any(k in t for k in ["logo","graphic","brand","poster","flyer"]):
        return ("We do logos, branding, posters, flyers, social media designs and full brand kits.\n\nDo you have colours / a style in mind? Send a short description and we'll design from that.")
    if any(k in t for k in ["market","advert","social media","facebook","promo"]):
        return ("We help with Facebook / social media marketing, ads setup, and content design to get you more customers.\n\nWhat are you promoting, and who is it for?")
    if any(k in t for k in ["contact","phone","email","location","where"]):
        return ("You can reach OliveTech via this chat — just tap 'Request a Service' and leave your name + phone, and the team will call you back.\n\nOr tell me what you need and I'll save it as a lead right here.")
    if any(k in t for k in ["hi","hello","hey","good morning","good afternoon","yo"]):
        return ("Hello! 👋 Welcome to OliveTech. I can help with websites, apps, graphic design, marketing and more.\n\nWhat are you looking to build today? Try tapping a Quick Service below.")
    return ("Thanks for that! I can help with Web Design, App Development, Graphic Design, Marketing, E-Commerce and IT Support.\n\nTell me a bit more about what you need — for example: 'I need a website for my shop' — and I'll guide you.\n\nIf you want a callback, tap 'Request a Service'.")

# ---------- API ----------
@app.route("/api/health")
def health():
    return jsonify({"ok": True, "supabase_configured": bool(SUPABASE_URL and SERVICE_KEY), "time": datetime.now(timezone.utc).isoformat()})
@app.route("/api/history")
def history():
    device_id = get_device_id(); chat_id = request.args.get("chat_id", "default")
    rows, err = supabase_select("chat_messages", {"device_id": f"eq.{device_id}", "chat_id": f"eq.{chat_id}", "order": "created_at.asc", "limit": "100"})
    if err: return jsonify({"ok": False, "error": err, "messages": []}), 500
    return jsonify({"ok": True, "device_id": device_id, "messages": [{"role": r["role"], "content": r["content"]} for r in rows]})
@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    device_id = get_device_id(); chat_id = data.get("chat_id") or "default"
    lang = "tpi" if str(data.get("language","")).lower().startswith("tpi") else "en"
    text = (data.get("message") or "").strip()
    if not text: return jsonify({"ok": False, "error": "Message is empty"}), 400
    if len(text) > 8000: return jsonify({"ok": False, "error": "Message too long"}), 400
    _, err = supabase_insert("chat_messages", {"device_id": device_id, "chat_id": chat_id, "role": "user", "content": text, "kind": "chat"})
    if err: return jsonify({"ok": False, "error": err}), 500
    reply = assistant_reply(text, lang)
    _, err2 = supabase_insert("chat_messages", {"device_id": device_id, "chat_id": chat_id, "role": "assistant", "content": reply, "kind": "chat"})
    if err2: app.logger.error(f"Failed to save assistant msg: {err2}")
    return jsonify({"ok": True, "reply": reply, "device_id": device_id})
@app.route("/api/lead", methods=["POST"])
def lead():
    data = request.get_json(silent=True) or {}
    device_id = get_device_id(); lang = "tpi" if str(data.get("language","")).lower().startswith("tpi") else "en"
    name = (data.get("name") or "").strip(); phone = (data.get("phone") or "").strip()
    service = (data.get("service") or "").strip(); message = (data.get("message") or "").strip()
    if len(name) < 2 or len(name) > 80: return jsonify({"ok": False, "error": "Name must be 2-80 characters"}), 400
    if len(phone) < 7 or len(phone) > 20: return jsonify({"ok": False, "error": "Phone must be 7-20 characters"}), 400
    if not service: return jsonify({"ok": False, "error": "Please choose a service"}), 400
    _, err = supabase_insert("leads", {"name": name, "phone": phone, "service": service, "message": message[:1000], "device_id": device_id, "notification_status": "pending"})
    if err: return jsonify({"ok": False, "error": err}), 500
    confirm = (f"✅ Tenkyu {name}! OliveTech bai kolim yu long {phone} long {service}." if lang=="tpi" else f"✅ Request saved! Thanks {name}, OliveTech will contact you on {phone} about {service}.")
    supabase_insert("chat_messages", {"device_id": device_id, "chat_id": data.get("chat_id") or "default", "role": "assistant", "content": confirm, "kind": "lead"})
    return jsonify({"ok": True, "message": confirm})

# ---------- Frontend ----------
HTML = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OliveTech AI Assistant</title>
<style>
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#eef2f7;color:#0f172a}
header{background:linear-gradient(135deg,#0f766e,#0d9488);color:#fff;padding:14px 16px;position:sticky;top:0;z-index:10}
.head{max-width:780px;margin:0 auto;display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.logo{width:46px;height:46px;border-radius:50%;background:#f59e0b;display:grid;place-items:center;font-size:22px;flex-shrink:0}
.head h1{font-size:19px;margin:0}.head p{margin:2px 0 0;opacity:.88;font-size:13px}
.lang{margin-left:auto;display:flex;background:rgba(255,255,255,.18);border-radius:999px;padding:3px;gap:3px}
.lang button{border:0;background:transparent;color:#fff;padding:7px 13px;border-radius:999px;cursor:pointer;font-weight:600;font-size:13px}
.lang button.active{background:#fff;color:#0f766e}
.wrap{max-width:780px;margin:0 auto;padding:14px}
.card{background:#fff;border-radius:18px;padding:16px;box-shadow:0 2px 14px rgba(0,0,0,.06);margin-bottom:14px}
.quick{display:flex;gap:8px;flex-wrap:wrap}.quick button{border:1px solid #e2e8f0;background:#f8fafc;padding:9px 13px;border-radius:999px;cursor:pointer;font-size:14px}
#chat{height:360px;overflow:auto;display:flex;flex-direction:column;gap:10px;padding:4px}
.msg{max-width:84%;padding:11px 13px;border-radius:16px;line-height:1.5;white-space:pre-wrap;font-size:15px}
.user{align-self:flex-end;background:#0f766e;color:#fff;border-bottom-right-radius:6px}
.bot{align-self:flex-start;background:#f1f5f9;border-bottom-left-radius:6px}
.row{display:flex;gap:8px}input,select,textarea{width:100%;padding:12px;border:1px solid #e2e8f0;border-radius:12px;font-size:15px}
button.send{background:#0f766e;color:#fff;border:0;padding:12px 18px;border-radius:12px;cursor:pointer;white-space:nowrap;font-weight:600}
.top{display:flex;justify-content:space-between;align-items:center;gap:8px}.top button{background:#fff;border:1px solid #e2e8f0;padding:7px 12px;border-radius:999px;cursor:pointer}
#status{font-size:12px;color:#64748b}
.hint{font-size:13px;color:#64748b}
@media(max-width:560px){.head h1{font-size:17px}.lang{margin-left:0}}
</style></head><body>
<header><div class="head"><div class="logo">🌿</div><div><h1 id="t-title">OliveTech AI Assistant</h1><p id="t-subtitle">Your AI-powered business assistant</p></div>
<div class="lang"><button id="btn-en" class="active" onclick="setLang('en')">🇬🇧 English</button><button id="btn-tpi" onclick="setLang('tpi')">🇵🇬 Tok Pisin</button></div></div></header>
<div class="wrap">
<div class="card"><div class="top"><b id="t-chat">💬 Chat</b><div><button onclick="loadHistory()" id="t-history">History</button> <button onclick="newChat()" id="t-new">New Chat</button></div></div>
<p id="status">Connecting...</p><div id="chat"></div>
<div class="row" style="margin-top:10px"><input id="msg" placeholder="Type your message..." onkeydown="if(event.key==='Enter')send()"><button class="send" onclick="send()" id="t-send">Send</button></div></div>
<div class="card"><b id="t-quick">⚡ Quick Services</b><div class="quick" style="margin-top:10px" id="quickBtns"></div></div>
<div class="card" id="lead"><b id="t-lead">📝 Request a Service</b><p class="hint" id="t-leadHint">Fill this and OliveTech will call you back.</p>
<input id="name" placeholder="Your name"><br><br><input id="phone" placeholder="Phone number"><br><br>
<select id="service"></select><br><br>
<textarea id="lmsg" placeholder="Tell us about your project..."></textarea><br><br><button class="send" style="width:100%" onclick="sendLead()" id="t-submit">Submit Request</button><p id="leadStatus"></p></div>
</div>
<script>
const T = {
 en: {title:"OliveTech AI Assistant", sub:"Your AI-powered business assistant", chat:"💬 Chat", history:"History", new:"New Chat", send:"Send",
  quick:"⚡ Quick Services", lead:"📝 Request a Service", leadHint:"Fill this and OliveTech will call you back.", submit:"Submit Request",
  name:"Your name", phone:"Phone number", msg:"Tell us about your project...", type:"Type your message...",
  welcome:"Hello! 👋 Welcome to OliveTech. I can help with websites, apps, graphic design, marketing and more.\n\nWhat are you looking to build today?",
  newchat:"New chat started! What do you need help with?",
  services:["Choose service...","Web Design & Development","Mobile App Development","Graphic Design & Branding","Digital Marketing","E-Commerce Solutions","IT Support & Maintenance"],
  quicks:[["🌐 Web Design","I need a website"],["📱 App Development","I need a mobile app"],["🎨 Graphic Design","I need a logo / graphic design"],["📣 Marketing","I need marketing help"],["💰 Pricing","How much does it cost?"]]},
 tpi:{title:"OliveTech AI Assistant", sub:"AI helpa bilong bisnis bilong yu", chat:"💬 Toktok", history:"Histori", new:"Nupela Toktok", send:"Salim",
  quick:"⚡ Wok Mipela Mekim", lead:"📝 Askim Service", leadHint:"Philim dispela na OliveTech bai kolim yu bek.", submit:"Salim Askim",
  name:"Nem bilong yu", phone:"Fon namba", msg:"Tokim mipela long wok bilong yu...", type:"Raitim tok bilong yu...",
  welcome:"Halo! 👋 Welkam long OliveTech. Mi ken helpim yu long websait, app, graphic dizain, maketing na moa.\n\nYu laik wokim wanem tude?",
  newchat:"Nupela toktok i stat! Yu nidim helpim long wanem?",
  services:["Makim service...","Web Design & Development","Mobile App Development","Graphic Design & Branding","Digital Marketing","E-Commerce Solutions","IT Support & Maintenance"],
  quicks:[["🌐 Web Design","Mi nidim websait"],["📱 App","Mi nidim mobile app"],["🎨 Graphic Design","Mi nidim logo / graphic dizain"],["📣 Marketing","Mi nidim helpim long maketing"],["💰 Prais","Hamas prais?"]]}
};
let lang = localStorage.getItem('olive_lang') || 'en';
let deviceId = new URLSearchParams(location.search).get('d') || localStorage.getItem('olive_device') || Math.random().toString(36).slice(2,18);
localStorage.setItem('olive_device', deviceId);
let chatId = localStorage.getItem('olive_chat') || 'default';
function applyLang(){
  const t = T[lang];
  document.getElementById('t-title').textContent=t.title; document.getElementById('t-subtitle').textContent=t.sub;
  document.getElementById('t-chat').textContent=t.chat; document.getElementById('t-history').textContent=t.history;
  document.getElementById('t-new').textContent=t.new; document.getElementById('t-send').textContent=t.send;
  document.getElementById('t-quick').textContent=t.quick; document.getElementById('t-lead').textContent=t.lead;
  document.getElementById('t-leadHint').textContent=t.leadHint; document.getElementById('t-submit').textContent=t.submit;
  document.getElementById('name').placeholder=t.name; document.getElementById('phone').placeholder=t.phone;
  document.getElementById('lmsg').placeholder=t.msg; document.getElementById('msg').placeholder=t.type;
  document.getElementById('btn-en').classList.toggle('active', lang==='en');
  document.getElementById('btn-tpi').classList.toggle('active', lang==='tpi');
  const sel=document.getElementById('service'); sel.innerHTML=''; t.services.forEach((s,i)=>{const o=document.createElement('option'); o.value=i===0?'':s; o.textContent=s; sel.appendChild(o);});
  const qb=document.getElementById('quickBtns'); qb.innerHTML='';
  t.quicks.forEach(q=>{const b=document.createElement('button'); b.textContent=q[0]; b.onclick=()=>quick(q[1]); qb.appendChild(b);});
  const rb=document.createElement('button'); rb.textContent = lang==='tpi' ? '📝 Askim Service' : '📝 Request a Service';
  rb.onclick=()=>document.getElementById('lead').scrollIntoView({behavior:'smooth'}); qb.appendChild(rb);
}
function setLang(l){ lang=l; localStorage.setItem('olive_lang', l); applyLang(); loadHistory(); }
function bubble(role, text){const d=document.getElementById('chat');const el=document.createElement('div');el.className='msg '+(role==='user'?'user':'bot');el.textContent=text;d.appendChild(el);d.scrollTop=d.scrollHeight}
async function loadHistory(){
  document.getElementById('chat').innerHTML='';
  try{const r=await fetch(`/api/history?d=${deviceId}&chat_id=${chatId}&lang=${lang}`);const j=await r.json();
    document.getElementById('status').textContent = j.ok ? (lang==='tpi' ? 'Konekted ✓' : 'Connected ✓') : 'History error: '+j.error;
    if(j.messages && j.messages.length){j.messages.forEach(m=>bubble(m.role,m.content))} else {bubble('assistant', T[lang].welcome)}
  }catch(e){document.getElementById('status').textContent = lang==='tpi' ? 'No ken konek long server' : 'Cannot reach server - check Render logs';}
}
async function send(){
  const inp=document.getElementById('msg');const text=inp.value.trim();if(!text)return;inp.value='';bubble('user',text);
  try{const r=await fetch(`/api/chat?d=${deviceId}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:text,device_id:deviceId,chat_id:chatId,language:lang})});
    const j=await r.json(); if(j.ok) bubble('assistant',j.reply); else bubble('assistant','⚠️ '+j.error);
  }catch(e){bubble('assistant','⚠️ '+(lang==='tpi'?'Server i no wok. Traim gen.':'Server not reachable. Please try again.'))}
}
function quick(t){document.getElementById('msg').value=t;send()}
function newChat(){chatId='chat_'+Date.now();localStorage.setItem('olive_chat',chatId);document.getElementById('chat').innerHTML='';bubble('assistant',T[lang].newchat)}
async function sendLead(){
  const body={name:document.getElementById('name').value,phone:document.getElementById('phone').value,service:document.getElementById('service').value,message:document.getElementById('lmsg').value,device_id:deviceId,chat_id:chatId,language:lang};
  const r=await fetch(`/api/lead?d=${deviceId}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const j=await r.json(); document.getElementById('leadStatus').textContent = j.ok ? j.message : '⚠️ '+j.error;
  if(j.ok) bubble('assistant', j.message);
}
applyLang(); loadHistory();
</script></body></html>"""

@app.route("/")
def index(): return render_template_string(HTML)
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
