"""Talabalar boshqaruvi - veb-ilova (Flask + MongoDB).
Lokal ishga tushirish: python app.py   (http://127.0.0.1:5000)
Render da:             gunicorn app:app
"""
import os

from flask import Flask, abort, redirect, render_template, request, url_for
from jinja2 import DictLoader
from pymongo.errors import PyMongoError

from database import Database

app = Flask(__name__)
_db = None


def get_db():
    """Bazaga birinchi so'rovda ulanadi (ulanish xatosi bo'lsa, keyingi so'rovda qayta urinadi)."""
    global _db
    if _db is None:
        _db = Database()
    return _db


TEMPLATES = {
"base.html": """<!doctype html>
<html lang="uz"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Talabalar boshqaruvi</title>
<style>
 body{font-family:system-ui,sans-serif;margin:0;background:#f4f6f8;color:#1f2933}
 header{background:#1f4e79;color:#fff;padding:14px 24px}
 header h1{margin:0 0 8px;font-size:20px}
 nav a{color:#cfe3f5;margin-right:16px;text-decoration:none}
 nav a:hover{color:#fff}
 main{max-width:900px;margin:24px auto;padding:0 16px}
 table{width:100%;border-collapse:collapse;background:#fff;border-radius:8px;overflow:hidden}
 th,td{padding:10px 12px;text-align:left;border-bottom:1px solid #e4e7eb}
 th{background:#e9eef3}
 form.box{background:#fff;padding:16px;border-radius:8px;max-width:420px}
 label{display:block;margin:10px 0 4px;font-size:14px}
 input{width:100%;padding:8px;border:1px solid #b6c0ca;border-radius:6px;box-sizing:border-box}
 button,.btn{background:#1f4e79;color:#fff;border:0;padding:8px 14px;border-radius:6px;cursor:pointer;text-decoration:none;font-size:14px}
 button.red{background:#b42318}
 .inline{display:inline}
 .err{background:#fde8e8;color:#9b1c1c;padding:10px;border-radius:6px;margin-bottom:12px}
 .search{display:flex;gap:8px;margin-bottom:14px}
 .muted{color:#6b7885}
</style></head><body>
<header><h1>Talabalar boshqaruvi</h1>
<nav><a href="{{ url_for('index') }}">Talabalar</a>
<a href="{{ url_for('add') }}">Talaba qo'shish</a>
<a href="{{ url_for('rating') }}">Reyting</a></nav></header>
<main>{% block body %}{% endblock %}</main></body></html>""",

"index.html": """{% extends 'base.html' %}{% block body %}
<form class="search" method="get">
 <input name="q" value="{{ q }}" placeholder="Ism, familiya yoki guruh bo'yicha qidirish">
 <button>Qidirish</button></form>
{% if students %}
<table><tr><th>ID</th><th>Familiya</th><th>Ism</th><th>Guruh</th><th>Telefon</th><th></th></tr>
{% for s in students %}<tr>
 <td>{{ s.id }}</td><td>{{ s.last_name }}</td><td>{{ s.first_name }}</td>
 <td>{{ s.group_name }}</td><td>{{ s.phone }}</td>
 <td><a class="btn" href="{{ url_for('grades', student_id=s.id) }}">Baholar</a>
 <a class="btn" href="{{ url_for('edit', student_id=s.id) }}">Tahrirlash</a>
 <form class="inline" method="post" action="{{ url_for('delete', student_id=s.id) }}"
  onsubmit="return confirm('{{ s.first_name }} {{ s.last_name }} o\\'chirilsinmi?')">
  <button class="red">O'chirish</button></form></td></tr>{% endfor %}</table>
{% else %}<p class="muted">Talabalar topilmadi.</p>{% endif %}{% endblock %}""",

"form.html": """{% extends 'base.html' %}{% block body %}
<h2>{{ title }}</h2>
{% if error %}<div class="err">{{ error }}</div>{% endif %}
<form class="box" method="post">
 <label>Ism</label><input name="first_name" value="{{ s.first_name }}" required>
 <label>Familiya</label><input name="last_name" value="{{ s.last_name }}" required>
 <label>Telefon (ixtiyoriy)</label><input name="phone" value="{{ s.phone }}">
 <label>Guruh</label><input name="group" value="{{ s.group }}" required>
 <p><button>Saqlash</button></p></form>{% endblock %}""",

"grades.html": """{% extends 'base.html' %}{% block body %}
<h2>{{ student.first_name }} {{ student.last_name }}, {{ student.group_name }}</h2>
{% if grades %}<table><tr><th>Fan</th><th>Ball</th></tr>
{% for g in grades %}<tr><td>{{ g.subject }}</td><td>{{ g.score }}</td></tr>{% endfor %}
<tr><th>O'rtacha</th><th>{{ average }}</th></tr></table>
{% else %}<p class="muted">Hali baho qo'yilmagan.</p>{% endif %}
<h3>Baho qo'yish</h3>
{% if error %}<div class="err">{{ error }}</div>{% endif %}
<form class="box" method="post">
 <label>Fan</label><input name="subject" required>
 <label>Ball (0-100)</label><input name="score" type="number" min="0" max="100" required>
 <p><button>Saqlash</button></p></form>{% endblock %}""",

"rating.html": """{% extends 'base.html' %}{% block body %}
<h2>Reyting</h2>
{% if rows %}<table><tr><th>#</th><th>Talaba</th><th>Guruh</th><th>O'rtacha</th><th>Baholar soni</th></tr>
{% for r in rows %}<tr><td>{{ loop.index }}</td><td>{{ r.last_name }} {{ r.first_name }}</td>
<td>{{ r.group_name }}</td><td>{{ r.average }}</td><td>{{ r.grade_count }}</td></tr>{% endfor %}</table>
{% else %}<p class="muted">Hali baho qo'yilmagan.</p>{% endif %}{% endblock %}""",

"error.html": """{% extends 'base.html' %}{% block body %}
<div class="err">Bazaga ulanib bo'lmadi. MONGO_URI va Atlas Network Access sozlamalarini tekshiring.</div>
{% endblock %}""",
}
app.jinja_loader = DictLoader(TEMPLATES)

@app.errorhandler(PyMongoError)
def db_error(error):
    app.logger.error("MongoDB xatosi: %s", error)
    return render_template("error.html"), 500

def read_form():
    f = request.form
    return {
        "first_name": f.get("first_name", "").strip(),
        "last_name": f.get("last_name", "").strip(),
        "phone": f.get("phone", "").strip(),
        "group": f.get("group", "").strip(),
    }


@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    db = get_db()
    students = db.search_students(q) if q else db.all_students()
    return render_template("index.html", students=students, q=q)


@app.route("/add", methods=["GET", "POST"])
def add():
    data, error = read_form(), None
    if request.method == "POST":
        if data["first_name"] and data["last_name"] and data["group"]:
            get_db().add_student(data["first_name"], data["last_name"],
                                 data["phone"], data["group"])
            return redirect(url_for("index"))
        error = "Ism, familiya va guruh bo'sh bo'lmasligi kerak."
    return render_template("form.html", title="Talaba qo'shish", s=data, error=error)


@app.route("/edit/<int:student_id>", methods=["GET", "POST"])
def edit(student_id):
    db = get_db()
    student = db.get_student(student_id)
    if student is None:
        abort(404)
    data, error = {**student, "group": student["group_name"]}, None
    if request.method == "POST":
        data = read_form()
        if data["first_name"] and data["last_name"] and data["group"]:
            db.update_student(student_id, data["first_name"], data["last_name"],
                              data["phone"], data["group"])
            return redirect(url_for("index"))
        error = "Ism, familiya va guruh bo'sh bo'lmasligi kerak."
    return render_template("form.html", title="Talabani tahrirlash", s=data, error=error)


@app.route("/delete/<int:student_id>", methods=["POST"])
def delete(student_id):
    get_db().delete_student(student_id)
    return redirect(url_for("index"))


@app.route("/grades/<int:student_id>", methods=["GET", "POST"])
def grades(student_id):
    db = get_db()
    student = db.get_student(student_id)
    if student is None:
        abort(404)
    error = None
    if request.method == "POST":
        subject = request.form.get("subject", "").strip()
        try:
            score = int(request.form.get("score", ""))
        except ValueError:
            score = -1
        if subject and 0 <= score <= 100:
            db.add_grade(student_id, subject, score)
            return redirect(url_for("grades", student_id=student_id))
        error = "Fan nomini va 0 dan 100 gacha ball kiriting."
    items = db.student_grades(student_id)
    average = round(sum(g["score"] for g in items) / len(items), 1) if items else 0
    return render_template("grades.html", student=student, grades=items,
                           average=average, error=error)


@app.route("/rating")
def rating():
    return render_template("rating.html", rows=get_db().rating())


if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 5000)))
