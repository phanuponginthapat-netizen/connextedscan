"""Regression tests against an isolated offline school, never production data."""
import datetime as dt
import os
import tempfile
import unittest
from unittest.mock import patch

_data = tempfile.TemporaryDirectory(prefix="facegate-test-")
os.environ["FACEGATE_DATA_DIR"] = _data.name

from fastapi import FastAPI
from fastapi.testclient import TestClient
import local_api as api
import localdb as db
import local_rules as rules


class StandaloneParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = FastAPI()
        app.include_router(api.router, prefix="/local")
        cls.client = TestClient(app)
        cls.headers = {"x-local-token": api.issue_token()}

    def setUp(self):
        for table in ("attendance_logs", "student_faces", "students", "broadcast_media"):
            db.run(f"DELETE FROM {table}")
        db.save_settings({"checkin_only_mode": True, "block_non_work_days": False})

    def person(self, code, kind="student"):
        response = self.client.post("/local/api/local/people", headers=self.headers,
                                    json={"student_code": code, "full_name": code, "person_type": kind})
        self.assertEqual(response.status_code, 200)
        return response.json()["id"]

    def log(self, person, direction="in"):
        db.run("INSERT INTO attendance_logs (id,student_id,direction,status,scanned_at) VALUES (?,?,?,?,?)",
               (db.new_id(), person, direction, "ok", "2026-11-27T10:00:00Z"))

    def stats(self):
        with patch.object(rules, "bangkok_date_iso", return_value="2026-11-27"):
            return api.today_stats()

    def test_local_people_require_admin(self):
        self.assertEqual(self.client.get("/local/api/local/people").status_code, 401)

    def test_separate_student_staff_lists(self):
        self.person("S001")
        self.person("T001", "staff")
        rows = self.client.get("/local/api/local/people?group=staff", headers=self.headers).json()["items"]
        self.assertEqual([r["student_code"] for r in rows], ["T001"])

    def test_staff_fields_and_disabled_state_roundtrip(self):
        person = self.person("T001", "staff")
        self.client.post("/local/api/local/people", headers=self.headers, json={
            "id": person, "student_code": "T001", "full_name": "ครูทดสอบ", "person_type": "staff",
            "department": "วิทยาศาสตร์", "position": "ครู", "is_active": False})
        row = self.client.get("/local/api/local/people?group=staff", headers=self.headers).json()["items"][0]
        self.assertEqual((row["department"], row["position"], row["is_active"]), ("วิทยาศาสตร์", "ครู", False))

    def test_visitors_excluded_from_school_attendance(self):
        student = self.person("S001")
        self.person("S002")
        visitor = self.person("V001")
        db.run("UPDATE students SET person_type='visitor' WHERE id=?", (visitor,))
        self.log(student)
        self.log(visitor)
        stats = self.stats()
        self.assertEqual((stats["present"], stats["absent"], stats["visitors_present"]), (1, 1, 1))
        self.assertEqual(stats["students_present"], 1)

    def test_checkin_only_has_no_late_checkout_or_closing_time(self):
        student = self.person("S001")
        self.log(student)
        self.log(student, "out")
        stats = self.stats()
        self.assertEqual((stats["late"], stats["left"], stats["windows_closed"]), (0, 0, False))

    def test_disabled_people_not_counted_as_present(self):
        student = self.person("S001")
        self.log(student)
        db.run("UPDATE students SET is_active=0 WHERE id=?", (student,))
        self.assertEqual(self.stats()["students_present"], 0)

    def test_thai_time_crosses_utc_day(self):
        stamp = rules.bangkok_datetime("2026-11-26T18:30:00Z")
        self.assertEqual(stamp.strftime("%Y-%m-%d %H:%M"), "2026-11-27 01:30")
        self.assertEqual(rules.bangkok_datetime("2026-11-26T18:30:00").hour, 1)

    def test_media_settings_roundtrip(self):
        db.run("INSERT INTO broadcast_media (id,file_path,title,media_type,created_at) VALUES (?,?,?,?,?)",
               ("media-test", "broadcast/test.jpg", "test", "image", db.now_iso()))
        response = self.client.patch("/local/api/local/broadcast-media/media-test", headers=self.headers,
                                     json={"volume": 30, "duration_seconds": 15, "sort_order": 2, "is_active": False})
        self.assertEqual(response.status_code, 200)
        row = db.one("SELECT * FROM broadcast_media WHERE id='media-test'")
        self.assertIsNotNone(row)
        self.assertEqual((row["volume"], row["duration_seconds"], row["sort_order"], row["is_active"]), (30, 15, 2, 0))
        self.assertEqual(api.kiosk_recent()["broadcast_media"], [])
        self.assertEqual(self.client.patch("/local/api/local/broadcast-media/media-test", json={"volume": 0}).status_code, 401)


if __name__ == "__main__":
    unittest.main()