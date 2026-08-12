from flask import Flask, render_template, request, session, redirect, url_for, flash
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import sqlite3
import os
import secrets

app = Flask(__name__, template_folder="../FRONTEND/templates", static_folder="../FRONTEND/static")
app.secret_key = secrets.token_hex(32)


UPLOAD_FOLDER = "../FRONTEND/uploads"
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif"}
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS

def init_db():
    conn = sqlite3.connect("database.db")
    c = conn.cursor()

    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT UNIQUE,
            email TEXT UNIQUE,
            password TEXT,
            profilbild TEXT DEFAULT 'default.jpg',
            bio TEXT DEFAULT ''
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY,
            user_id INTEGER,
            bild TEXT,
            beschreibung TEXT,
            datum TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS likes (
            id INTEGER PRIMARY KEY,
            user_id INTEGER,
            post_id INTEGER,
            UNIQUE(user_id, post_id)
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS comments (
            id INTEGER PRIMARY KEY,
            user_id INTEGER,
            post_id INTEGER,
            inhalt TEXT,
            datum TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()

init_db()

# ============================================================
# STARTSEITE
# ============================================================
@app.route("/")
def startseite():
    if "user_id" not in session:
        return redirect("/login")
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    posts = c.execute("""
        SELECT posts.id, posts.bild, posts.beschreibung, posts.datum,
               users.username, users.profilbild, users.id
        FROM posts
        JOIN users ON posts.user_id = users.id
        ORDER BY posts.datum DESC
    """).fetchall()
    
    likes = c.execute("SELECT post_id FROM likes WHERE user_id = ?", 
                      (session["user_id"],)).fetchall()
    likes_ids = [l[0] for l in likes]
    conn.close()
    return render_template("index.html", posts=posts, likes_ids=likes_ids)

# ============================================================
# REGISTER
# ============================================================
@app.route("/register", methods=["GET", "POST"])
def registrieren():
    if request.method == "POST":
        username = request.form["username"]
        email = request.form["email"]
        password = request.form["password"]
        
        # Passwort sicher hashen!
        password_hash = generate_password_hash(password)
        
        conn = sqlite3.connect("database.db")
        c = conn.cursor()
        try:
            c.execute("INSERT INTO users (username, email, password) VALUES (?, ?, ?)",
                      (username, email, password_hash))
            conn.commit()
            conn.close()
            return redirect("/login")
        except:
            conn.close()
            return render_template("register.html", error="Username oder Email existiert bereits!")
    return render_template("register.html")

# ============================================================
# LOGIN
# ============================================================
@app.route("/login", methods=["GET", "POST"])
def anmelden():
    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]
        
        conn = sqlite3.connect("database.db")
        c = conn.cursor()
        # Sicher: Prepared Statement!
        user = c.execute("SELECT * FROM users WHERE username = ?", 
                         (username,)).fetchone()
        conn.close()
        
        if user and check_password_hash(user[3], password):
            session["user_id"] = user[0]
            session["username"] = user[1]
            session["profilbild"] = user[4]
            return redirect("/")
        return render_template("login.html", error="Falscher Username oder Passwort!")
    return render_template("login.html")

# ============================================================
# LOGOUT
# ============================================================
@app.route("/logout")
def abmelden():
    session.clear()
    return redirect("/login")

# ============================================================
# POST ERSTELLEN
# ============================================================
@app.route("/post/neu", methods=["GET", "POST"])
def post_erstellen():
    if "user_id" not in session:
        return redirect("/login")
    if request.method == "POST":
        beschreibung = request.form["beschreibung"]
        bild = None
        
        if "bild" in request.files:
            datei = request.files["bild"]
            if datei and allowed_file(datei.filename):
                dateiname = secure_filename(datei.filename)
                datei.save(os.path.join(app.config["UPLOAD_FOLDER"], dateiname))
                bild = dateiname
        
        conn = sqlite3.connect("database.db")
        c = conn.cursor()
        c.execute("INSERT INTO posts (user_id, bild, beschreibung) VALUES (?, ?, ?)",
                  (session["user_id"], bild, beschreibung))
        conn.commit()
        conn.close()
        return redirect("/")
    return render_template("post_neu.html")

# ============================================================
# LIKE
# ============================================================
@app.route("/like/<int:post_id>")
def liken(post_id):
    if "user_id" not in session:
        return redirect("/login")
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    try:
        c.execute("INSERT INTO likes (user_id, post_id) VALUES (?, ?)",
                  (session["user_id"], post_id))
        conn.commit()
    except:
        # Schon geliked → Unlike
        c.execute("DELETE FROM likes WHERE user_id = ? AND post_id = ?",
                  (session["user_id"], post_id))
        conn.commit()
    conn.close()
    return redirect("/")

# ============================================================
# KOMMENTAR
# ============================================================
@app.route("/kommentar/<int:post_id>", methods=["POST"])
def kommentieren(post_id):
    if "user_id" not in session:
        return redirect("/login")
    inhalt = request.form["inhalt"]
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    c.execute("INSERT INTO comments (user_id, post_id, inhalt) VALUES (?, ?, ?)",
              (session["user_id"], post_id, inhalt))
    conn.commit()
    conn.close()
    return redirect("/")

# ============================================================
# PROFIL
# ============================================================
@app.route("/profil/<username>")
def profil(username):
    if "user_id" not in session:
        return redirect("/login")
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    
    user = c.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    
    posts = c.execute("""
        SELECT * FROM posts WHERE user_id = ?
        ORDER BY datum DESC
    """, (user[0],)).fetchall()
    
    # Follower Anzahl
    follower = c.execute("SELECT COUNT(*) FROM follows WHERE following_id = ?", 
                         (user[0],)).fetchone()[0]
    
    # Following Anzahl
    following = c.execute("SELECT COUNT(*) FROM follows WHERE follower_id = ?", 
                          (user[0],)).fetchone()[0]
    
    # Folgt man diesem User?
    folgt = c.execute("SELECT id FROM follows WHERE follower_id = ? AND following_id = ?",
                      (session["user_id"], user[0])).fetchone()
    
    conn.close()
    return render_template("profil.html", user=user, posts=posts, 
                          follower=follower, following=following, folgt=folgt)

# ============================================================
# PROFIL BEARBEITEN
# ============================================================
@app.route("/profil/bearbeiten", methods=["GET", "POST"])
def profil_bearbeiten():
    if "user_id" not in session:
        return redirect("/login")
    if request.method == "POST":
        bio = request.form["bio"]
        
        profilbild = session["profilbild"]
        if "profilbild" in request.files:
            datei = request.files["profilbild"]
            if datei and allowed_file(datei.filename):
                dateiname = secure_filename(datei.filename)
                datei.save(os.path.join(app.config["UPLOAD_FOLDER"], dateiname))
                profilbild = dateiname
        
        conn = sqlite3.connect("database.db")
        c = conn.cursor()
        c.execute("UPDATE users SET bio = ?, profilbild = ? WHERE id = ?",
                  (bio, profilbild, session["user_id"]))
        conn.commit()
        conn.close()
        session["profilbild"] = profilbild
        return redirect(f"/profil/{session['username']}")
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    user = c.execute("SELECT * FROM users WHERE id = ?", 
                     (session["user_id"],)).fetchone()
    conn.close()
    return render_template("profil_bearbeiten.html", user=user)

# ============================================================
# FOLGEN / ENTFOLGEN
# ============================================================
@app.route("/folgen/<int:user_id>")
def folgen(user_id):
    if "user_id" not in session:
        return redirect("/login")
    
    conn = sqlite3.connect("database.db")
    c = conn.cursor()
    try:
        # Folgen
        c.execute("INSERT INTO follows (follower_id, following_id) VALUES (?, ?)",
                  (session["user_id"], user_id))
        conn.commit()
    except:
        # Entfolgen
        c.execute("DELETE FROM follows WHERE follower_id = ? AND following_id = ?",
                  (session["user_id"], user_id))
        conn.commit()
    conn.close()
    return redirect(f"/profil/{session['username']}")

# ============================================================
# SUCHE
# ============================================================
@app.route("/suche")
def suche():
    if "user_id" not in session:
        return redirect("/login")
    
    suchbegriff = request.args.get("q", "")
    ergebnisse = []
    
    if suchbegriff:
        conn = sqlite3.connect("database.db")
        c = conn.cursor()
        ergebnisse = c.execute("""
            SELECT id, username, profilbild, bio
            FROM users
            WHERE username LIKE ?
            AND id != ?
        """, (f"%{suchbegriff}%", session["user_id"])).fetchall()
        conn.close()
    
    return render_template("suche.html", ergebnisse=ergebnisse, suchbegriff=suchbegriff)

# ============================================================
# UPLOADS
# ============================================================
@app.route("/uploads/<dateiname>")
def datei_anzeigen(dateiname):
    from flask import send_from_directory
    return send_from_directory("../FRONTEND/uploads", dateiname)
if __name__ == "__main__":
    app.run(debug=True)