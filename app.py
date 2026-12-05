"""
OliveTech AI Assistant - v7 PRODUCTION QUALITY
- Real LLM: Groq openai/gpt-oss-120b (primary), openai/gpt-oss-20b (fallback). Dead llama models NOT used.
- Quality: AI must output Markdown tables/headings/bold for invoices, quotes, templates. Frontend RENDERS Markdown (tables, colours) + Copy button. No plain-text wall.
- Bilingual: EN | Tok Pisin toggle, language rule is highest priority.
- Supabase via service_role only. /api/test-groq proves Groq works.
- Fallback if Groq down: short rule-based reply, never blank.
KNOWLEDGE at top is source of truth. If fact not there, AI must NOT invent it.
"""
import os, re, uuid
from datetime import datetime, timezone
import requests
from flask import Flask, request, jsonify, render_template_string
app = Flask(__name__)
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SERVICE_KEY = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
PRIMARY_MODEL = "openai/gpt-oss-120b"
FALLBACK_MODEL = "openai/gpt-oss-20b"
DB_OK = bool(SUPABASE_URL and SERVICE_KEY)
KNOWLEDGE = """
OliveTech - Papua New Guinea digital services business.
Services: Web Design & Development (business websites, portfolios, booking sites, online shops, mobile-friendly), Mobile App Development (Android & iOS - booking, ordering, business apps), Graphic Design & Branding (logos, brand kits, posters, flyers, social media), Digital Marketing (Facebook/social media marketing, ads setup, content), E-Commerce Solutions (online shops), IT Support & Maintenance.
We do NOT do mining. We can build website/app for a mining business to track costs/customers.
Pricing: DO NOT quote a fixed price. Pricing depends on scope. Ask: 1) service 2) logo/content? 3) deadline? Then offer to save lead for callback with real quote.
Leads: If user wants callback/quote/start project, ask name + phone + service, tell them to tap Request a Service / Askim Service. Never ask bank details, passwords, ID numbers.
Contact: Via this chat / Request a Service form. Do NOT invent phone, email, or street address.
Tone: Friendly, clear, simple language as instructed. Short paragraphs, structured.
"""
def build_system_prompt(lang):
    lang_line = "LANGUAGE RULE (highest priority): Reply ONLY in Tok Pisin (simple, natural Tok Pisin as spoken in Port Moresby). Do not use English except business names." if lang=="tpi" else "LANGUAGE RULE (highest priority): Reply ONLY in English (clear, simple English). Do not use Tok Pisin."
    return f"""You are OliveTech AI Assistant for OliveTech in Papua New Guinea.
{lang_line}
Use ONLY business facts below. Do not invent prices, phone numbers, emails, addresses, or dates. If user asks something not in facts, say you don't have that detail and offer to save details for callback.
QUALITY STANDARD (must follow):
- NEVER reply with plain unformatted text for templates, invoices, quotes, pricing, or lists.
- For invoice / quote / template: output a REAL template in Markdown:
  - ## heading with title
  - Markdown TABLE for items: | Item / Description | Qty | Price | Total |
  - Totals: Subtotal, Total
  - Sections: From, Bill To, Date, Invoice No, Payment Details (use [PLACEHOLDER] - do NOT invent real bank details)
  - End with 2-3 short tips
- For comparisons / pricing / plans: use a Markdown TABLE.
- For steps: numbered list with **bold** headings. For all answers: headings, **bold**, bullet lists. No wall of plain text.
- For templates, full detail allowed (up to 600 words).
If user asks harmful/illegal/off-topic, politely decline and redirect to OliveTech services.
BUSINESS FACTS:
{KNOWLEDGE}"""
def db_headers():
    return {"apikey": SERVICE_KEY, "Authorization": f"Bearer {SERVICE_KEY}", "Content-Type": "application/json", "Prefer": "return=representation"}
def clean_device_id(raw):
    if not raw or not isinstance(raw, str): return None
    d = re.sub(r"[^A-Za-z0-9_-]", "", raw.strip())[:40]
    return d if len(d) >= 8 else None
def get_device_id():
    d = request.args.get("d") or request.headers.get("X-Device-Id")
    if not d and request.is_json: d = (request.get_json(silent=True) or {}).get("device_id")
    d = clean_device_id(d)
    return d or uuid.uuid4().hex[:16]
def supabase_insert(table, payload):
    if not DB_OK: return None, "db_offline"
    try:
        r = requests.post(f"{SUPABASE_URL}/rest/v1/{table}", headers=db_headers(), json=payload, timeout=10)
        if r.status_code not in (200,201): return None, f"Database error {r.status_code}"
        return r.json(), None
    except Exception as e: return None, str(e)
def supabase_select(table, params):
    if not DB_OK: return [], "db_offline"
    try:
        r = requests.get(f"{SUPABASE_URL}/rest/v1/{table}", headers=db_headers(), params=params, timeout=10)
        if r.status_code != 200: return [], f"Database error {r.status_code}"
        return r.json(), None
    except Exception as e: return [], str(e)
def groq_reply(user_text, history, lang):
    if not GROQ_API_KEY: return None, None, "no_groq_key"
    messages = [{"role": "system", "content": build_system_prompt(lang)}]
    for h in history[-10:]:
        if h.get("role") in ("user","assistant") and h.get("content"):
            messages.append({"role": h["role"], "content": h["content"][:1500]})
    messages.append({"role": "user", "content": user_text})
    for model in (PRIMARY_MODEL, FALLBACK_MODEL):
        try:
            r = requests.post(GROQ_URL, headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}, json={"model": model, "messages": messages, "temperature": 0.4, "max_tokens": 1200}, timeout=25)
            if r.status_code == 200:
                txt = (r.json().get("choices") or [{}])[0].get("message", {}).get("content", "").strip()
                if txt: return txt, model, None
                return None, model, "empty_reply"
            app.logger.error(f"Groq {model} {r.status_code}: {r.text[:400]}")
            if r.status_code == 401: return None, model, "groq_401_INVALID_KEY: GROQ_API_KEY on Render is wrong/expired. Create new key at console.groq.com > API Keys, paste into Render as GROQ_API_KEY (no spaces/quotes), Save + Redeploy."
            if r.status_code not in (429,500,502,503): return None, model, f"groq_{r.status_code}"
            continue
        except Exception as e:
            app.logger.exception(e); continue
    return None, None, "groq_unreachable"
def fallback_reply(text, lang):
    def has(words): return any(re.search(r"\b"+re.escape(w)+r"\b", text.lower()) for w in words)
    if has(["invoice","invois","receipt","quote","quotation"]):
        if lang=="tpi":
            return "## Invoice Template\n\n| Item | Qty | Price | Total |\n|---|---|---|---|\n| [Service] | 1 | [Price] | [Total] |\n\n**Total: [Total]**\n\nTokim mi nem bilong bisnis bilong yu na mi bai helpim yu filim."
        return "## Invoice Template\n\n| Item | Qty | Price | Total |\n|---|---|---|---|\n| [Service] | 1 | [Price] | [Total] |\n\n**Total: [Total]**\n\nTell me your business name and I will help you fill it in."
    if has(["mining","alluvial","wau","gold"]):
        return "Gutpela! Mining long Wau - OliveTech i no mekim mining, tasol mipela ken mekim app/websait bilong trakim operation cost." if lang=="tpi" else "Got it - mining in Wau. OliveTech doesn't do mining, but we can build a website/app to track operation cost: fuel, labour, hire, gold per day."
    return "Tenkyu! Mi ken helpim yu long Web Design, App, Graphic Design, Marketing, na IT Support. Tokim mi moa." if lang=="tpi" else "Thanks! I can help with Web Design, App Development, Graphic Design, Marketing, E-Commerce and IT Support. Tell me more about what you need."
@app.route("/api/health")
def health():
    return jsonify({"ok": True, "supabase_configured": DB_OK, "has_url": bool(SUPABASE_URL), "has_service_key": bool(SERVICE_KEY), "groq_configured": bool(GROQ_API_KEY), "primary_model": PRIMARY_MODEL, "fallback_model": FALLBACK_MODEL, "time": datetime.now(timezone.utc).isoformat()})
@app.route("/api/test-groq")
def test_groq():
    if not GROQ_API_KEY: return jsonify({"ok": False, "error": "GROQ_API_KEY missing on Render"}), 500
    reply, model, err = groq_reply("Say OK in one word.", [], "en")
    if reply: return jsonify({"ok": True, "groq_works": True, "model_used": model, "reply": reply})
    return jsonify({"ok": False, "groq_works": False, "error": err, "primary_model": PRIMARY_MODEL, "fallback_model": FALLBACK_MODEL}), 502
@app.route("/api/history")
def history():
    device_id = get_device_id(); chat_id = request.args.get("chat_id", "default")
    if not DB_OK: return jsonify({"ok": True, "device_id": device_id, "messages": [], "db_offline": True})
    rows, err = supabase_select("chat_messages", {"device_id": f"eq.{device_id}", "chat_id": f"eq.{chat_id}", "order": "created_at.asc", "limit": "100"})
    if err: return jsonify({"ok": True, "device_id": device_id, "messages": [], "db_offline": True})
    return jsonify({"ok": True, "device_id": device_id, "messages": [{"role": r["role"], "content": r["content"]} for r in rows]})
@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json(silent=True) or {}
    device_id = get_device_id(); chat_id = data.get("chat_id") or "default"
    lang = "tpi" if str(data.get("language","")).lower().startswith("tpi") else "en"
    text = (data.get("message") or "").strip()
    if not text: return jsonify({"ok": False, "error": "Message is empty"}), 400
    if len(text) > 2000: return jsonify({"ok": False, "error": "Message too long - keep under 2000 characters"}), 400
    rows, _ = supabase_select("chat_messages", {"device_id": f"eq.{device_id}", "chat_id": f"eq.{chat_id}", "order": "created_at.desc", "limit": "10"})
    history = list(reversed([{"role": r["role"], "content": r["content"]} for r in rows])) if rows else []
    supabase_insert("chat_messages", {"device_id": device_id, "chat_id": chat_id, "role": "user", "content": text, "kind": "chat"})
    reply, model, err = groq_reply(text, history, lang)
    source = "groq"
    if not reply: reply = fallback_reply(text, lang); source = "fallback"; model = None
    supabase_insert("chat_messages", {"device_id": device_id, "chat_id": chat_id, "role": "assistant", "content": reply, "kind": "chat"})
    return jsonify({"ok": True, "reply": reply, "device_id": device_id, "source": source, "model": model, "db_offline": not DB_OK})
@app.route("/api/lead", methods=["POST"])
def lead():
    data = request.get_json(silent=True) or {}
    device_id = get_device_id(); lang = "tpi" if str(data.get("language","")).lower().startswith("tpi") else "en"
    name = (data.get("name") or "").strip(); phone = (data.get("phone") or "").strip()
    service = (data.get("service") or "").strip(); message = (data.get("message") or "").strip()
    if len(name) < 2 or len(name) > 80: return jsonify({"ok": False, "error": "Name must be 2-80 characters"}), 400
    if len(phone) < 7 or len(phone) > 20: return jsonify({"ok": False, "error": "Phone must be 7-20 characters"}), 400
    if not service: return jsonify({"ok": False, "error": "Please choose a service"}), 400
    if not DB_OK: return jsonify({"ok": False, "error": "Database not connected yet."}), 500
    _, err = supabase_insert("leads", {"name": name, "phone": phone, "service": service, "message": message[:1000], "device_id": device_id, "notification_status": "pending"})
    if err: return jsonify({"ok": False, "error": err}), 500
    confirm = (f"✅ Tenkyu {name}! OliveTech bai kolim yu long {phone} long {service}." if lang=="tpi" else f"✅ Request saved! Thanks {name}, OliveTech will contact you on {phone} about {service}.")
    supabase_insert("chat_messages", {"device_id": device_id, "chat_id": data.get("chat_id") or "default", "role": "assistant", "content": confirm, "kind": "lead"})
    return jsonify({"ok": True, "message": confirm})
HTML = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>OliveTech AI Assistant</title>
<style>*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#eef2f7;color:#0f172a}
header{background:linear-gradient(135deg,#0f766e,#0d9488);color:#fff;padding:14px 16px;position:sticky;top:0;z-index:10}
.head{max-width:820px;margin:0 auto;display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.logo{width:46px;height:46px;border-radius:50%;background:#f59e0b;display:grid;place-items:center;font-size:22px}
.head h1{font-size:19px;margin:0}.head p{margin:2px 0 0;opacity:.88;font-size:13px}
.lang{margin-left:auto;display:flex;background:rgba(255,255,255,.18);border-radius:999px;padding:3px;gap:3px}
.lang button{border:0;background:transparent;color:#fff;padding:7px 13px;border-radius:999px;cursor:pointer;font-weight:600;font-size:13px}
.lang button.active{background:#fff;color:#0f766e}
.wrap{max-width:820px;margin:0 auto;padding:14px}.card{background:#fff;border-radius:18px;padding:16px;box-shadow:0 2px 14px rgba(0,0,0,.06);margin-bottom:14px}
.quick{display:flex;gap:8px;flex-wrap:wrap}.quick button{border:1px solid #e2e8f0;background:#f8fafc;padding:9px 13px;border-radius:999px;cursor:pointer;font-size:14px}
#chat{height:420px;overflow:auto;display:flex;flex-direction:column;gap:10px;padding:4px}
.msg{max-width:92%;padding:12px 14px;border-radius:16px;line-height:1.55;font-size:15px;overflow-x:auto}
.user{align-self:flex-end;background:#0f766e;color:#fff;max-width:84%}.bot{align-self:flex-start;background:#f8fafc;border:1px solid #e2e8f0}
.msg h2,.msg h3{margin:8px 0 6px;color:#0f766e}.msg table{width:100%;border-collapse:collapse;margin:10px 0;font-size:14px;background:#fff}
.msg th{background:#0f766e;color:#fff;padding:8px 10px;text-align:left}.msg td{border:1px solid #e2e8f0;padding:8px 10px}
.msg tr:nth-child(even) td{background:#f8fafc}.msg ul,.msg ol{margin:6px 0;padding-left:20px}.msg li{margin:3px 0}
.msg code{background:#f1f5f9;padding:2px 6px;border-radius:6px;font-size:13px}
.copybtn{margin-top:10px;background:#0f766e;color:#fff;border:0;padding:7px 14px;border-radius:999px;cursor:pointer;font-size:12px;font-weight:600}
.row{display:flex;gap:8px}input,select,textarea{width:100%;padding:12px;border:1px solid #e2e8f0;border-radius:12px;font-size:15px}
button.send{background:#0f766e;color:#fff;border:0;padding:12px 18px;border-radius:12px;cursor:pointer;white-space:nowrap;font-weight:600}
.top{display:flex;justify-content:space-between;align-items:center}.top button{background:#fff;border:1px solid #e2e8f0;padding:7px 12px;border-radius:999px;cursor:pointer}
#status{font-size:12px;color:#64748b}.hint{font-size:13px;color:#64748b}.typing{font-style:italic;color:#64748b;font-size:13px}
</style></head><body>
<header><div class="head"><div class="logo">🌿</div><div><h1 id="t-title">OliveTech AI Assistant</h1><p id="t-subtitle">Your AI-powered business assistant</p></div>
<div class="lang"><button id="btn-en" class="active" onclick="setLang('en')">🇬🇧 English</button><button id="btn-tpi" onclick="setLang('tpi')">🇵🇬 Tok Pisin</button></div></div></header>
<div class="wrap"><div class="card"><div class="top"><b id="t-chat">💬 Chat</b><div><button onclick="loadHistory()" id="t-history">History</button> <button onclick="newChat()" id="t-new">New Chat</button></div></div>
<p id="status">Connecting...</p><div id="chat"></div><p id="typing" class="typing" style="display:none">Assistant is typing...</p>
<div class="row" style="margin-top:10px"><input id="msg" placeholder="Type your message..." onkeydown="if(event.key==='Enter')send()"><button class="send" onclick="send()" id="t-send">Send</button></div></div>
<div class="card"><b id="t-quick">⚡ Quick Services</b><div class="quick" style="margin-top:10px" id="quickBtns"></div></div>
<div class="card" id="lead"><b id="t-lead">📝 Request a Service</b><p class="hint" id="t-leadHint">Fill this and OliveTech will call you back.</p>
<input id="name" placeholder="Your name"><br><br><input id="phone" placeholder="Phone number"><br><br><select id="service"></select><br><br>
<textarea id="lmsg" placeholder="Tell us about your project..."></textarea><br><br><button class="send" style="width:100%" onclick="sendLead()" id="t-submit">Submit Request</button><p id="leadStatus"></p></div></div>
<script>
const T={en:{title:"OliveTech AI Assistant",sub:"Your AI-powered business assistant",chat:"💬 Chat",history:"History",new:"New Chat",send:"Send",quick:"⚡ Quick Services",lead:"📝 Request a Service",leadHint:"Fill this and OliveTech will call you back.",submit:"Submit Request",name:"Your name",phone:"Phone number",msg:"Tell us about your project...",type:"Type your message...",welcome:"Hello! 👋 Welcome to OliveTech. I can help with websites, apps, graphic design, marketing and more.\n\nWhat are you looking to build today?",newchat:"New chat started! What do you need help with?",services:["Choose service...","Web Design & Development","Mobile App Development","Graphic Design & Branding","Digital Marketing","E-Commerce Solutions","IT Support & Maintenance"],quicks:[["🌐 Web Design","I need a website"],["📱 App Development","I need a mobile app"],["🎨 Graphic Design","I need a logo"],["📣 Marketing","I need marketing help"],["💰 Pricing","How much does it cost?"],["🧾 Invoice","Create an invoice template"]],typing:"Assistant is typing...",copy:"📋 Copy",copied:"✅ Copied!"},
tpi:{title:"OliveTech AI Assistant",sub:"AI helpa bilong bisnis bilong yu",chat:"💬 Toktok",history:"Histori",new:"Nupela Toktok",send:"Salim",quick:"⚡ Wok Mipela Mekim",lead:"📝 Askim Service",leadHint:"Philim dispela na OliveTech bai kolim yu bek.",submit:"Salim Askim",name:"Nem bilong yu",phone:"Fon namba",msg:"Tokim mipela long wok bilong yu...",type:"Raitim tok bilong yu...",welcome:"Halo! 👋 Welkam long OliveTech. Mi ken helpim yu long websait, app, graphic dizain, maketing na moa.\n\nYu laik wokim wanem tude?",newchat:"Nupela toktok i stat! Yu nidim helpim long wanem?",services:["Makim service...","Web Design & Development","Mobile App Development","Graphic Design & Branding","Digital Marketing","E-Commerce Solutions","IT Support & Maintenance"],quicks:[["🌐 Web Design","Mi nidim websait"],["📱 App","Mi nidim mobile app"],["🎨 Graphic Design","Mi nidim logo"],["📣 Marketing","Mi nidim helpim long maketing"],["💰 Prais","Hamas prais?"],["🧾 Invoice","Mekim invoice template"]],typing:"Assistant i raitim...",copy:"📋 Kopim",copied:"✅ Kopi pinis!"}};
let lang=localStorage.getItem('olive_lang')||'en';
let deviceId=new URLSearchParams(location.search).get('d')||localStorage.getItem('olive_device')||Math.random().toString(36).slice(2,18);
localStorage.setItem('olive_device',deviceId); let chatId=localStorage.getItem('olive_chat')||'default';
function esc(t){return t.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')}
function inline(t){return t.replace(/\*\*(.+?)\*\*/g,'<strong>$1</strong>').replace(/`(.+?)`/g,'<code>$1</code>')}
function md(t){
  let lines=esc(t).split('\n'); let html=''; let inTable=false; let inList=false;
  function flushList(){ if(inList){html+='</ul>'; inList=false;} }
  function flushTable(){ if(inTable){html+='</tbody></table>'; inTable=false;} }
  for(let i=0;i<lines.length;i++){
    let line=lines[i].trim();
    if(line.startsWith('|') && line.endsWith('|')){
      let cells=line.split('|').filter(c=>c.trim()!=='').map(c=>c.trim());
      if(cells.every(c=>/^[\-:\s]+$/.test(c))){ continue; }
      if(!inTable){ flushList(); html+='<table><thead><tr>'+cells.map(c=>'<th>'+inline(c)+'</th>').join('')+'</tr></thead><tbody>'; inTable=true; }
      else { html+='<tr>'+cells.map(c=>'<td>'+inline(c)+'</td>').join('')+'</tr>'; }
      continue;
    }
    flushTable();
    if(line.startsWith('## ')){ flushList(); html+='<h3>'+inline(line.slice(3))+'</h3>'; continue; }
    if(line.startsWith('# ')){ flushList(); html+='<h2>'+inline(line.slice(2))+'</h2>'; continue; }
    if(/^\d+\.\s/.test(line)){ flushList(); html+='<p>'+inline(line)+'</p>'; continue; }
    if(line.startsWith('- ')||line.startsWith('* ')){ if(!inList){html+='<ul>'; inList=true;} html+='<li>'+inline(line.slice(2))+'</li>'; continue; }
    flushList();
    if(line) html+='<p>'+inline(line)+'</p>';
  }
  flushTable(); flushList(); return html;
}
function applyLang(){const t=T[lang];document.getElementById('t-title').textContent=t.title;document.getElementById('t-subtitle').textContent=t.sub;document.getElementById('t-chat').textContent=t.chat;document.getElementById('t-history').textContent=t.history;document.getElementById('t-new').textContent=t.new;document.getElementById('t-send').textContent=t.send;document.getElementById('t-quick').textContent=t.quick;document.getElementById('t-lead').textContent=t.lead;document.getElementById('t-leadHint').textContent=t.leadHint;document.getElementById('t-submit').textContent=t.submit;document.getElementById('name').placeholder=t.name;document.getElementById('phone').placeholder=t.phone;document.getElementById('lmsg').placeholder=t.msg;document.getElementById('msg').placeholder=t.type;document.getElementById('btn-en').classList.toggle('active',lang==='en');document.getElementById('btn-tpi').classList.toggle('active',lang==='tpi');const sel=document.getElementById('service');sel.innerHTML='';t.services.forEach((s,i)=>{const o=document.createElement('option');o.value=i===0?'':s;o.textContent=s;sel.appendChild(o);});const qb=document.getElementById('quickBtns');qb.innerHTML='';t.quicks.forEach(q=>{const b=document.createElement('button');b.textContent=q[0];b.onclick=()=>quick(q[1]);qb.appendChild(b);});const rb=document.createElement('button');rb.textContent=lang==='tpi'?'📝 Askim Service':'📝 Request a Service';rb.onclick=()=>document.getElementById('lead').scrollIntoView({behavior:'smooth'});qb.appendChild(rb);}
function setLang(l){lang=l;localStorage.setItem('olive_lang',l);applyLang();loadHistory();}
function bubble(role,text){const d=document.getElementById('chat');const el=document.createElement('div');el.className='msg '+(role==='user'?'user':'bot');
  if(role==='assistant'){ el.innerHTML=md(text); const b=document.createElement('button'); b.className='copybtn'; b.textContent=T[lang].copy; b.onclick=()=>{navigator.clipboard.writeText(text); b.textContent=T[lang].copied;}; el.appendChild(b); }
  else { el.textContent=text; }
  d.appendChild(el); d.scrollTop=d.scrollHeight}
async function loadHistory(){document.getElementById('chat').innerHTML='';try{const r=await fetch(`/api/history?d=${deviceId}&chat_id=${chatId}&lang=${lang}`);const j=await r.json();document.getElementById('status').textContent=j.ok?(lang==='tpi'?'Konekted ✓':'Connected ✓'):'History error';if(j.messages&&j.messages.length){j.messages.forEach(m=>bubble(m.role,m.content))}else{bubble('assistant',T[lang].welcome)}}catch(e){document.getElementById('status').textContent='Cannot reach server';bubble('assistant',T[lang].welcome)}}
async function send(){const inp=document.getElementById('msg');const text=inp.value.trim();if(!text)return;inp.value='';bubble('user',text);document.getElementById('typing').style.display='block';document.getElementById('typing').textContent=T[lang].typing;try{const r=await fetch(`/api/chat?d=${deviceId}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({message:text,device_id:deviceId,chat_id:chatId,language:lang})});const j=await r.json();document.getElementById('typing').style.display='none';if(j.ok)bubble('assistant',j.reply);else bubble('assistant','⚠️ '+j.error);}catch(e){document.getElementById('typing').style.display='none';bubble('assistant','⚠️ '+(lang==='tpi'?'Server i no wok. Traim gen.':'Server not reachable.'))}}
function quick(t){document.getElementById('msg').value=t;send()}
function newChat(){chatId='chat_'+Date.now();localStorage.setItem('olive_chat',chatId);document.getElementById('chat').innerHTML='';bubble('assistant',T[lang].newchat)}
async function sendLead(){const body={name:document.getElementById('name').value,phone:document.getElementById('phone').value,service:document.getElementById('service').value,message:document.getElementById('lmsg').value,device_id:deviceId,chat_id:chatId,language:lang};const r=await fetch(`/api/lead?d=${deviceId}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const j=await r.json();document.getElementById('leadStatus').textContent=j.ok?j.message:'⚠️ '+j.error;if(j.ok)bubble('assistant',j.message);}
applyLang();loadHistory();
</script></body></html>"""
@app.route("/")
def index(): return render_template_string(HTML)
if __name__ == "__main__": app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
