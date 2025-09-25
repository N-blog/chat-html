import os
import json
import time
import uuid
from flask import Flask, request, jsonify, send_from_directory, make_response
from datetime import datetime

app = Flask(__name__)

# ファイルパス
CHAT_FILE = "chat.json"
ACCOUNT_FILE = "acount.json"
@app.before_request
def block_banned_users():
    ip = request.headers.get("X-Forwarded-For", request.remote_addr)
    account_id = request.cookies.get("Acount_ID")

    if ip in accounts.get("ip_bans", []):
        print("→ IP BAN に該当")
        return jsonify({"error": "403","BAN-TYPE":"IP-BAN IP:"+get_ip(),"support":"chat.nanashinon@momoi.uk"}), 403

    if account_id and account_id in accounts.get("bans", []):
        print("→ Acount_ID BAN に該当")
        return jsonify({"error": "403","BAN-TYPE":"BAN:   Ip-data"+get_ip(),"support":"chat.nanashinon@momoi.uk"}), 403


# データ読み込み・保存
def load_json(path, default):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return default
    return default

def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# 初期化
posts = load_json(CHAT_FILE, [])
accounts = load_json(ACCOUNT_FILE, {
    "kicks": {},        # Acount_ID → kick終了時刻
    "bans": [],         # Acount_IDのBANリスト
    "ip_bans": [],      # IPのBANリスト
    "notifications": [] # 管理通知
})

# 時刻取得
def now():
    return int(time.time())

# 通知追加
def notify(msg):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    accounts["notifications"].insert(0, f"[{ts}] {msg}")
    accounts["notifications"] = accounts["notifications"][:100]
    save_json(ACCOUNT_FILE, accounts)

# Kick判定
def is_kicked(account_id):
    until = accounts["kicks"].get(account_id)
    if until and now() < until:
        return True
    elif until:
        del accounts["kicks"][account_id]
        save_json(ACCOUNT_FILE, accounts)
    return False

# IP取得
def get_ip():
    return request.headers.get("X-Forwarded-For", request.remote_addr)

# HTMLルーティング
@app.route("/mp")
def serve_mainpage():
    return send_from_directory(".", "mainpage.html")

@app.route("/ch")
def serve_chatpage():
    return send_from_directory(".", "chat.html")

@app.route("/dev")
def serve_devpage():
    return send_from_directory(".", "dev.html")

# 初回アクセス時にAcount_ID発行
@app.route("/api/init", methods=["GET"])
def init_account():
    account_id = str(uuid.uuid4())
    resp = jsonify({"ok": True, "account_id": account_id})
    resp.set_cookie("Acount_ID", account_id, max_age=30*24*3600)
    notify(f"新規アクセス: {account_id}")
    return resp

# 入室API（Trip保存用）
@app.route("/api/join", methods=["POST"])
def join():
    data = request.get_json()
    trip = data.get("trip", "").strip()
    account_id = request.cookies.get("Acount_ID") or data.get("account_id", "").strip()
    if not account_id:
        return jsonify({"error": "Acount_IDが見つかりません"}), 400
    resp = jsonify({"ok": True})
    resp.set_cookie("Trip", trip, max_age=7*24*3600)
    notify(f"入室: {account_id} (Trip: {trip})")
    return resp

# 投稿API
@app.route("/api/post", methods=["POST"])
def post_message():
    data = request.get_json()
    account_id = request.cookies.get("Acount_ID") or data.get("account_id", "").strip()
    trip = request.cookies.get("Trip") or data.get("trip", "").strip()
    content = data.get("content", "").strip()
    ip = get_ip()

    if not account_id or account_id == "0":
        return jsonify({"error": "Acount_IDが必要です"}), 400
    if not content:
        notify("[POST ERROR] 内容が空 acount id"+account_id)
        return jsonify({"error": "内容が空です この通知は外部の機能で送信しようとしている可能性があるため管理者に通知されました"}), 400
         
    # Ban判定
    if account_id in accounts["bans"]:
        return jsonify({"error": "<h1>403 error</h1>このAcount_IDはBANされています"}), 403

    # Kick判定
    if is_kicked(account_id):
        return jsonify({"error": "<h1>403 error</h1>一時的に投稿できません"}), 403

    # IP Ban判定
    if ip in accounts["ip_bans"]:
        return jsonify({"error": "<h1>403 error</h1>このIPはBANされています"}), 403

    # 投稿処理
    post = {
        "id": str(uuid.uuid4()),
        "account_id": account_id,
        "trip": trip,
        "content": content,
        "ts": now(),
        "ip": ip
    }
    posts.append(post)
    save_json(CHAT_FILE, posts)
    return jsonify({"ok": True, "id": post["id"]})

# 投稿取得API
@app.route("/api/get", methods=["GET"])
def get_messages():
    return jsonify({"ok": True, "posts": posts[-100:]})

# 通知取得
@app.route("/api/Dev-NF", methods=["GET"])
def get_notifications():
    return jsonify({"ok": True, "notifications": accounts["notifications"]})

# Kick
@app.route("/api/kick", methods=["POST"])
def kick():
    data = request.get_json()
    account_id = data.get("account_id", "").strip()
    duration = int(data.get("duration", 60))
    accounts["kicks"][account_id] = now() + duration
    save_json(ACCOUNT_FILE, accounts)
    notify(f"KICK: {account_id} を {duration}秒間キック")
    return jsonify({"ok": True})

# Unkick
@app.route("/api/unkick", methods=["POST"])
def unkick():
    data = request.get_json()
    account_id = data.get("account_id", "").strip()
    accounts["kicks"].pop(account_id, None)
    save_json(ACCOUNT_FILE, accounts)
    notify(f"UN-KICK: {account_id} のキック解除")
    return jsonify({"ok": True})

# Ban
@app.route("/api/ban", methods=["POST"])
def ban():
    data = request.get_json()
    account_id = data.get("account_id", "").strip()
    if account_id not in accounts["bans"]:
        accounts["bans"].append(account_id)
        save_json(ACCOUNT_FILE, accounts)
        notify(f"BAN: {account_id} をBAN")
    return jsonify({"ok": True})

# Unban
@app.route("/api/unban", methods=["POST"])
def unban():
    data = request.get_json()
    account_id = data.get("account_id", "").strip()
    if account_id in accounts["bans"]:
        accounts["bans"].remove(account_id)
        save_json(ACCOUNT_FILE, accounts)
        notify(f"UN-BAN: {account_id} のBAN解除")
    return jsonify({"ok": True})

# IP Ban
@app.route("/api/ipban", methods=["POST"])
def ipban():
    data = request.get_json()
    ip = data.get("ip", "").strip()
    if ip not in accounts["ip_bans"]:
        accounts["ip_bans"].append(ip)
        save_json(ACCOUNT_FILE, accounts)
        notify(f"IP BAN: {ip}")
    return jsonify({"ok": True})

# IP Unban
@app.route("/api/unipban", methods=["POST"])
def unipban():
    data = request.get_json()
    ip = data.get("ip", "").strip()
    if ip in accounts["ip_bans"]:
        accounts["ip_bans"].remove(ip)
        save_json(ACCOUNT_FILE, accounts)
        notify(f"IP UNBAN: {ip}")
    return jsonify({"ok": True})

# 投稿削除
@app.route("/api/delete_post", methods=["POST"])
def delete_post():
    data = request.get_json()
    pid = data.get("id")
    global posts
    posts = [p for p in posts if p["id"] != pid]
    save_json(CHAT_FILE, posts)
    notify(f"削除: 投稿ID {pid}")
    return jsonify({"ok": True})

# トップページ
@app.route("/")
def index():
    return "<h1>チャットへようこそ</h1><a href='/mp'>入室ページへ</a>"

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
