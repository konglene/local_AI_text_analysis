from flask import Flask, render_template, request, jsonify
import sqlite3
import datetime
from transformers import pipeline
import psutil

app = Flask(__name__)

# ---------- LOAD REAL AI MODEL ----------
# This loads a small BERT model fine-tuned on SST-2 (Stanford Sentiment Treebank).
# It returns labels: POSITIVE or NEGATIVE (no neutral).
sentiment_pipeline = pipeline("sentiment-analysis", model="distilbert-base-uncased-finetuned-sst-2-english")

# ---------- DATABASE SETUP ----------
def init_db():
    conn = sqlite3.connect('sentiment.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS analyses
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_text TEXT,
                  sentiment TEXT,
                  timestamp TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY,
                  username TEXT,
                  role TEXT)''')
    c.execute("INSERT OR IGNORE INTO users (id, username, role) VALUES (1, 'admin', 'read_write')")
    c.execute("INSERT OR IGNORE INTO users (id, username, role) VALUES (2, 'guest', 'read_only')")
    conn.commit()
    conn.close()

init_db()

# ---------- HELPER: GET SENTIMENT USING REAL AI ----------
def get_sentiment(text):
    # The pipeline returns a list of dicts: [{'label': 'POSITIVE', 'score': 0.999}]
    result = sentiment_pipeline(text[:512])  # model has a max length, truncate long texts
    label = result[0]['label']
    # Convert to lower case to match database string
    return label.lower()  # 'positive' or 'negative'


# ---------- ROUTES ----------
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/history')
def history():
    # Get search query from URL (if any)
    search = request.args.get('search', '')
    return render_template('history.html', search=search)

# API endpoint for system stats (called every second from frontpage)
@app.route('/api/stats')
def api_stats():
    cpu = psutil.cpu_percent()
    mem = psutil.virtual_memory().percent
    try:
        conn = sqlite3.connect('sentiment.db')
        conn.execute("SELECT 1")
        db_ok = True
        conn.close()
    except:
        db_ok = False
    return jsonify({"cpu": cpu, "memory": mem, "db_ok": db_ok})

# API endpoint to analyse text and store in DB
@app.route('/api/analyze', methods=['POST'])
def api_analyze():
    data = request.get_json()
    user_text = data.get('text', '').strip()
    if len(user_text) < 3:
        return jsonify({"error": "Text must be at least 3 characters"}), 400
    sentiment = get_sentiment(user_text)
    timestamp = datetime.datetime.now().isoformat()
    conn = sqlite3.connect('sentiment.db')
    c = conn.cursor()
    c.execute("INSERT INTO analyses (user_text, sentiment, timestamp) VALUES (?, ?, ?)",
              (user_text, sentiment, timestamp))
    conn.commit()
    conn.close()
    return jsonify({"text": user_text, "sentiment": sentiment, "timestamp": timestamp})

# API endpoint to get all analyses (with optional search)
@app.route('/api/analyses')
def api_analyses():
    search = request.args.get('search', '')
    conn = sqlite3.connect('sentiment.db')
    c = conn.cursor()
    if search:
        # Search in user_text or sentiment (case‑insensitive)
        c.execute("SELECT user_text, sentiment, timestamp FROM analyses WHERE user_text LIKE ? OR sentiment LIKE ? ORDER BY timestamp DESC",
                  (f'%{search}%', f'%{search}%'))
    else:
        c.execute("SELECT user_text, sentiment, timestamp FROM analyses ORDER BY timestamp DESC")
    rows = c.fetchall()
    conn.close()
    analyses = [{"text": r[0], "sentiment": r[1], "timestamp": r[2]} for r in rows]
    return jsonify(analyses)

# (Optional) Keep old /status and /db_users for exam demonstration, but they are not used in new UI
@app.route('/status')
def status():
    cpu = psutil.cpu_percent()
    mem = psutil.virtual_memory().percent
    try:
        conn = sqlite3.connect('sentiment.db')
        conn.execute("SELECT 1")
        db_ok = True
        conn.close()
    except:
        db_ok = False
    return jsonify({"server_cpu_percent": cpu, "server_memory_percent": mem, "database_connected": db_ok})

@app.route('/db_users')
def db_users():
    conn = sqlite3.connect('sentiment.db')
    c = conn.cursor()
    c.execute("SELECT username, role FROM users")
    users = c.fetchall()
    conn.close()
    return jsonify({"users": [{"username": u[0], "role": u[1]} for u in users]})

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)