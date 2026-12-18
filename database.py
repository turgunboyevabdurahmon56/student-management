"""Ma'lumotlar bazasi: MongoDB (pymongo orqali).

Kolleksiyalar:
    groups     {_id, name}
    students   {_id, first_name, last_name, phone, group_id}
    grades     {_id, student_id, subject, score}
    counters   {_id: kolleksiya nomi, seq}   -- 1, 2, 3... ID lar uchun

Sozlash (ixtiyoriy, muhit o'zgaruvchilari):
    MONGO_URI  -- standart: mongodb://localhost:27017
    MONGO_DB   -- standart: students_db
"""
import os
import re

from pymongo import MongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.environ.get("MONGO_DB", "students_db")


def by_name(student):
    return student["last_name"].lower(), student["first_name"].lower()


def clean(doc):
    """Mongo hujjatini oddiy lug'atga aylantiradi: _id -> id."""
    if doc is None:
        return None
    doc = dict(doc)
    doc["id"] = doc.pop("_id")
    return doc


class Database:
    def __init__(self, uri=MONGO_URI, name=MONGO_DB, client=None):
        self.client = client or MongoClient(uri, serverSelectionTimeoutMS=3000)
        self.client.admin.command("ping")  # server ishlamasa, shu yerda xato beradi
        db = self.client[name]
        self.groups = db.groups
        self.students = db.students
        self.grades = db.grades
        self.counters = db.counters
        self.groups.create_index("name", unique=True)
        self.students.create_index("group_id")
        self.grades.create_index("student_id")

    def close(self):
        self.client.close()

    def _next_id(self, collection):
        """1, 2, 3... ketma-ket ID beradi (talabalar uchun qulay, butun son)."""
        counter = self.counters.find_one_and_update(
            {"_id": collection},
            {"$inc": {"seq": 1}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        return counter["seq"]

    # --- Guruhlar ---
    def _group_id(self, name):
        """Guruh ID sini qaytaradi, guruh bo'lmasa yaratadi."""
        name = name.strip().upper()
        group = self.groups.find_one({"name": name})
        if group:
            return group["_id"]
        try:
            return self.groups.insert_one(
                {"_id": self._next_id("groups"), "name": name}
            ).inserted_id
        except DuplicateKeyError:  # boshqa jarayon xuddi shu guruhni yaratib qo'ydi
            return self.groups.find_one({"name": name})["_id"]

    def _group_names(self):
        return {g["_id"]: g["name"] for g in self.groups.find()}

    def _with_groups(self, students):
        """Talabalarga guruh nomini qo'shadi (guruhlar bir marta o'qiladi)."""
        names = self._group_names()
        return [
            {**clean(s), "group_name": names.get(s["group_id"], "?")}
            for s in students
        ]

    # --- Talabalar (CRUD) ---
    def add_student(self, first_name, last_name, phone, group_name):
        return self.students.insert_one({
            "_id": self._next_id("students"),
            "first_name": first_name,
            "last_name": last_name,
            "phone": phone,
            "group_id": self._group_id(group_name),
        }).inserted_id

    def all_students(self):
        students = self._with_groups(self.students.find())
        return sorted(students, key=lambda s: (s["group_name"], by_name(s)))

    def get_student(self, student_id):
        student = self.students.find_one({"_id": student_id})
        return self._with_groups([student])[0] if student else None

    def search_students(self, text):
        pattern = {"$regex": re.escape(text), "$options": "i"}
        group_ids = [g["_id"] for g in self.groups.find({"name": pattern})]
        found = self.students.find({"$or": [
            {"first_name": pattern},
            {"last_name": pattern},
            {"group_id": {"$in": group_ids}},
        ]})
        return sorted(self._with_groups(found), key=by_name)

    def update_student(self, student_id, first_name, last_name, phone, group_name):
        self.students.update_one({"_id": student_id}, {"$set": {
            "first_name": first_name,
            "last_name": last_name,
            "phone": phone,
            "group_id": self._group_id(group_name),
        }})

    def delete_student(self, student_id):
        """Avval talabaning baholarini, keyin o'zini o'chiradi."""
        self.grades.delete_many({"student_id": student_id})
        self.students.delete_one({"_id": student_id})

    # --- Baholar ---
    def add_grade(self, student_id, subject, score):
        self.grades.insert_one({
            "_id": self._next_id("grades"),
            "student_id": student_id,
            "subject": subject,
            "score": score,
        })

    def student_grades(self, student_id):
        return [clean(g) for g in
                self.grades.find({"student_id": student_id}).sort("subject")]

    def rating(self):
        """Talabalar o'rtacha ball bo'yicha, eng yuqorisidan boshlab."""
        stats = {
            r["_id"]: r for r in self.grades.aggregate([
                {"$group": {
                    "_id": "$student_id",
                    "average": {"$avg": "$score"},
                    "grade_count": {"$sum": 1},
                }},
            ])
        }
        rows = []
        for student in self.all_students():
            stat = stats.get(student["id"])
            if stat:
                rows.append({
                    **student,
                    "average": round(stat["average"], 1),
                    "grade_count": stat["grade_count"],
                })
        return sorted(rows, key=lambda r: r["average"], reverse=True)
