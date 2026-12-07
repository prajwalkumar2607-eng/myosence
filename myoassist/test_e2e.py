"""End-to-end verification tests for MyoAssist."""

import os
import tempfile

# Use an isolated temporary database for testing so we don't pollute myoassist.db
fd, temp_db = tempfile.mkstemp(suffix=".db")
os.close(fd)
os.environ["MYOASSIST_DB_PATH"] = temp_db

from app import app  # noqa: E402


def run_tests():
    client = app.test_client()

    # 1. Public pages load
    for path in ["/", "/about", "/assessment", "/results", "/exercises", "/chatbot", "/login", "/register"]:
        r = client.get(path)
        assert r.status_code == 200, f"GET {path} returned {r.status_code}"

    # Protected /progress redirects when not logged in
    r = client.get("/progress")
    assert r.status_code == 302, f"Expected 302 redirect on /progress, got {r.status_code}"

    # 2. Register & Login
    r = client.post("/api/auth/register", json={
        "name": "Test Student",
        "email": "student@myoassist.edu",
        "password": "password123",
    })
    assert r.status_code == 201, r.get_json()

    r = client.get("/progress")
    assert r.status_code == 200, "Logged-in user should access /progress"

    # 3. Mild Shoulder Assessment -> Safe to stretch + matched exercises
    r = client.post("/api/assessment/analyze", json={
        "affected_areas": ["Shoulders"],
        "pain_intensity": 4,
        "pain_duration": "1–3 days",
        "symptom_type": "Muscle tightness",
        "activity_context": "While sitting",
        "movement_effect": "No, movement eases or does not change it",
        "previous_history": "No",
    })
    assert r.status_code == 200, r.get_json()
    res_data = r.get_json()["result"]
    assert res_data["safe_to_stretch"] is True
    assert res_data["caution_level"] == "low"

    r = client.get("/api/exercises/recommend")
    rec_data = r.get_json()
    assert rec_data["safe_to_stretch"] is True
    assert len(rec_data["recommendations"]) >= 1
    assert all(e["muscle_group"] == "Shoulders" for e in rec_data["recommendations"])

    # 4. Save and complete an exercise
    ex_id = rec_data["recommendations"][0]["exercise_id"]
    assert client.post("/api/exercises/save", json={"exercise_id": ex_id}).status_code == 200
    assert client.post("/api/exercises/complete", json={"exercise_id": ex_id}).status_code == 200

    # 5. Chatbot with assessment context + urgent safety check
    r = client.post("/api/chat", json={"message": "Explain my assessment results", "include_context": True})
    assert r.status_code == 200
    chat_data = r.get_json()
    assert "Shoulders" in chat_data["response"]

    r = client.post("/api/chat", json={"message": "I have sudden chest pain and numbness"})
    assert r.status_code == 200
    urgent_data = r.get_json()
    assert urgent_data["source"] == "safety_protocol"
    assert "urgent medical" in urgent_data["response"].lower()

    # 6. Pain progress & Dashboard
    assert client.post("/api/progress", json={
        "affected_area": "Shoulders",
        "pain_level": 4,
        "notes": "Day 1 baseline",
    }).status_code == 201

    r = client.get("/api/progress?range=daily")
    assert r.status_code == 200
    assert len(r.get_json()["progress"]) == 1

    r = client.get("/api/dashboard")
    assert r.status_code == 200
    dash = r.get_json()
    assert dash["stats"]["assessments_count"] == 1
    assert dash["stats"]["saved_count"] == 1
    assert dash["stats"]["completed_count"] == 1

    # 7. High-risk assessment -> blocks stretching
    r = client.post("/api/assessment/analyze", json={
        "affected_areas": ["Chest"],
        "pain_intensity": 8,
        "pain_duration": "Less than 24 hours",
        "symptom_type": "Burning sensation",
        "activity_context": "While resting",
        "movement_effect": "Yes, movement increases discomfort",
        "previous_history": "No",
    })
    assert r.status_code == 200
    assert r.get_json()["result"]["safe_to_stretch"] is False
    assert client.get("/api/exercises/recommend").get_json()["safe_to_stretch"] is False

    # 8. Logout
    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/progress").status_code == 302

    print("ALL E2E TESTS PASSED!")


if __name__ == "__main__":
    try:
        run_tests()
    finally:
        if os.path.exists(temp_db):
            os.remove(temp_db)
