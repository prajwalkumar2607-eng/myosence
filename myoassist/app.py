"""Main Flask application for MyoAssist."""

import json
import os
import re
from functools import wraps
from typing import Any, Dict, Optional

from flask import (
    Flask,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from assessment_engine import analyze_muscle_assessment
from chatbot_engine import generate_chat_response
from database import get_db_connection, init_db

app = Flask(__name__)
app.secret_key = os.environ.get("MYOASSIST_SECRET_KEY", "myoassist-dev-secret-key-change-in-prod")
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("VERCEL", "").lower() == "1",
    PERMANENT_SESSION_LIFETIME=60 * 60 * 24 * 30,
)

# Initialize database on startup
init_db()


def login_required_api(fn):
    """Decorator for API endpoints that require an authenticated user."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return jsonify({"error": "Authentication required. Please log in."}), 401
        return fn(*args, **kwargs)
    return wrapper


def get_current_user() -> Optional[Dict[str, Any]]:
    """Return current authenticated user dict or None."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    conn = get_db_connection()
    row = conn.execute(
        "SELECT user_id, name, email, created_at FROM Users WHERE user_id = ?",
        (user_id,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_latest_assessment_for_request() -> Optional[Dict[str, Any]]:
    """Fetch latest assessment from DB for logged-in user, or from session for guest."""
    user_id = session.get("user_id")
    if user_id:
        conn = get_db_connection()
        row = conn.execute(
            """
            SELECT assessment_id, affected_area, pain_intensity, pain_duration,
                   symptom_type, activity_context, movement_effect, previous_history,
                   assessment_result, created_at
            FROM Muscle_Assessments
            WHERE user_id = ?
            ORDER BY created_at DESC, assessment_id DESC
            LIMIT 1
            """,
            (user_id,),
        ).fetchone()
        conn.close()
        if row:
            result = json.loads(row["assessment_result"])
            result["assessment_id"] = row["assessment_id"]
            result["created_at"] = row["created_at"]
            return result
    return session.get("latest_assessment")


# ---------------------------------------------------------------------------
# Page Routes
# ---------------------------------------------------------------------------

@app.route("/")
def home_page():
    return render_template("index.html", active_page="home", user=get_current_user())


@app.route("/about")
def about_page():
    return render_template("about.html", active_page="about", user=get_current_user())


@app.route("/assessment")
def assessment_page():
    return render_template("assessment.html", active_page="assessment", user=get_current_user())


@app.route("/results")
def results_page():
    return render_template("results.html", active_page="results", user=get_current_user())


@app.route("/exercises")
def exercises_page():
    return render_template("exercises.html", active_page="exercises", user=get_current_user())


@app.route("/chatbot")
def chatbot_page():
    return render_template("chatbot.html", active_page="chatbot", user=get_current_user())


@app.route("/progress")
def progress_page():
    user = get_current_user()
    if not user:
        return redirect(url_for("login_page", next="/progress"))
    return render_template("progress.html", active_page="progress", user=user)


@app.route("/login")
def login_page():
    if session.get("user_id"):
        return redirect(url_for("progress_page"))
    return render_template("login.html", active_page="login", user=None)


@app.route("/register")
def register_page():
    if session.get("user_id"):
        return redirect(url_for("progress_page"))
    return render_template("register.html", active_page="register", user=None)


# ---------------------------------------------------------------------------
# Authentication API
# ---------------------------------------------------------------------------

@app.route("/api/auth/register", methods=["POST"])
def api_register():
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if len(name) < 2:
        return jsonify({"error": "Please enter your full name (at least 2 characters)."}), 400
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        return jsonify({"error": "Please enter a valid email address."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters long."}), 400

    conn = get_db_connection()
    existing = conn.execute("SELECT user_id FROM Users WHERE email = ?", (email,)).fetchone()
    if existing:
        conn.close()
        return jsonify({"error": "An account with this email already exists."}), 409

    pw_hash = generate_password_hash(password)
    cur = conn.execute(
        "INSERT INTO Users (name, email, password_hash) VALUES (?, ?, ?)",
        (name, email, pw_hash),
    )
    conn.commit()
    user_id = cur.lastrowid
    conn.close()

    session["user_id"] = user_id
    session.permanent = True
    return jsonify({
        "message": "Account created successfully.",
        "user": {"user_id": user_id, "name": name, "email": email},
    }), 201


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.get_json(silent=True) or {}
    email = str(data.get("email", "")).strip().lower()
    password = str(data.get("password", ""))

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    conn = get_db_connection()
    row = conn.execute(
        "SELECT user_id, name, email, password_hash FROM Users WHERE email = ?",
        (email,),
    ).fetchone()
    conn.close()

    if not row or not check_password_hash(row["password_hash"], password):
        return jsonify({"error": "Invalid email or password."}), 401

    session["user_id"] = row["user_id"]
    session.permanent = True
    return jsonify({
        "message": "Logged in successfully.",
        "user": {"user_id": row["user_id"], "name": row["name"], "email": row["email"]},
    })


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    session.pop("user_id", None)
    return jsonify({"message": "Logged out successfully."})


@app.route("/api/auth/me", methods=["GET"])
def api_me():
    user = get_current_user()
    if not user:
        return jsonify({"authenticated": False, "user": None})
    return jsonify({"authenticated": True, "user": user})


# ---------------------------------------------------------------------------
# Muscle Assessment API
# ---------------------------------------------------------------------------

@app.route("/api/assessment/analyze", methods=["POST"])
def api_analyze_assessment():
    data = request.get_json(silent=True) or {}
    affected_areas = data.get("affected_areas") or []
    if not affected_areas:
        return jsonify({"error": "Please select at least one affected body region on the diagram."}), 400

    try:
        intensity = int(data.get("pain_intensity", 0))
        if intensity < 1 or intensity > 10:
            raise ValueError()
    except (TypeError, ValueError):
        return jsonify({"error": "Pain intensity must be a number between 1 and 10."}), 400

    result = analyze_muscle_assessment(data)
    session["latest_assessment"] = result

    user_id = session.get("user_id")
    saved_to_db = False
    if user_id:
        conn = get_db_connection()
        cur = conn.execute(
            """
            INSERT INTO Muscle_Assessments (
                user_id, affected_area, pain_intensity, pain_duration,
                symptom_type, activity_context, movement_effect,
                previous_history, assessment_result
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                ", ".join(result["affected_areas"]),
                result["pain_intensity"],
                result["pain_duration"],
                result["symptom_type"],
                result["activity_context"],
                result["movement_effect"],
                result["previous_history"],
                json.dumps(result),
            ),
        )
        conn.commit()
        result["assessment_id"] = cur.lastrowid
        conn.close()
        saved_to_db = True

    return jsonify({"result": result, "saved_to_db": saved_to_db})


@app.route("/api/assessment/latest", methods=["GET"])
def api_latest_assessment():
    latest = get_latest_assessment_for_request()
    return jsonify({"result": latest})


@app.route("/api/assessments", methods=["GET"])
@login_required_api
def api_assessment_history():
    user_id = session["user_id"]
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT assessment_id, affected_area, pain_intensity, pain_duration,
               symptom_type, activity_context, movement_effect, previous_history,
               assessment_result, created_at
        FROM Muscle_Assessments
        WHERE user_id = ?
        ORDER BY created_at DESC, assessment_id DESC
        """,
        (user_id,),
    ).fetchall()
    conn.close()

    items = []
    for r in rows:
        item = dict(r)
        try:
            item["parsed_result"] = json.loads(r["assessment_result"])
        except Exception:
            item["parsed_result"] = {}
        items.append(item)
    return jsonify({"assessments": items})


# ---------------------------------------------------------------------------
# Stretching Exercises API
# ---------------------------------------------------------------------------

def _serialize_exercise(row) -> Dict[str, Any]:
    ex = dict(row)
    try:
        ex["instructions"] = json.loads(row["instructions"])
    except Exception:
        ex["instructions"] = [row["instructions"]]
    return ex


@app.route("/api/exercises", methods=["GET"])
def api_get_exercises():
    muscle_group = request.args.get("muscle_group", "").strip()
    search = request.args.get("search", "").strip().lower()

    conn = get_db_connection()
    if muscle_group and muscle_group.lower() != "all":
        rows = conn.execute(
            "SELECT * FROM Exercises WHERE LOWER(muscle_group) = LOWER(?) ORDER BY exercise_id",
            (muscle_group,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM Exercises ORDER BY exercise_id").fetchall()

    saved_ids = set()
    user_id = session.get("user_id")
    if user_id:
        s_rows = conn.execute(
            "SELECT exercise_id FROM Saved_Exercises WHERE user_id = ?", (user_id,)
        ).fetchall()
        saved_ids = {r["exercise_id"] for r in s_rows}
    conn.close()

    exercises = []
    for r in rows:
        ex = _serialize_exercise(r)
        if search:
            haystack = f"{ex['exercise_name']} {ex['muscle_group']} {ex['description']}".lower()
            if search not in haystack:
                continue
        ex["is_saved"] = ex["exercise_id"] in saved_ids
        exercises.append(ex)

    return jsonify({"exercises": exercises})


@app.route("/api/exercises/recommend", methods=["GET", "POST"])
def api_recommend_exercises():
    latest = get_latest_assessment_for_request()
    if request.method == "POST":
        body = request.get_json(silent=True) or {}
        if body.get("affected_areas"):
            latest = analyze_muscle_assessment(body)

    if not latest:
        return jsonify({
            "has_assessment": False,
            "safe_to_stretch": True,
            "caution_level": "low",
            "recommendations": [],
            "message": "Complete a Muscle Assessment to receive personalized stretching recommendations.",
        })

    if not latest.get("safe_to_stretch", True):
        return jsonify({
            "has_assessment": True,
            "safe_to_stretch": False,
            "caution_level": latest.get("caution_level", "high"),
            "affected_areas": latest.get("affected_areas", []),
            "red_flags": latest.get("red_flags", []),
            "recommendations": [],
            "message": (
                "Based on your reported symptoms or pain intensity, self-directed stretching is not recommended right now. "
                "Please follow the safety guidance and consult a healthcare professional."
            ),
        })

    areas = latest.get("affected_areas", [])
    conn = get_db_connection()
    if areas:
        placeholders = ",".join(["?"] * len(areas))
        rows = conn.execute(
            f"SELECT * FROM Exercises WHERE muscle_group IN ({placeholders}) ORDER BY exercise_id",
            areas,
        ).fetchall()
    else:
        rows = []

    saved_ids = set()
    user_id = session.get("user_id")
    if user_id:
        s_rows = conn.execute(
            "SELECT exercise_id FROM Saved_Exercises WHERE user_id = ?", (user_id,)
        ).fetchall()
        saved_ids = {r["exercise_id"] for r in s_rows}
    conn.close()

    recs = []
    for r in rows:
        ex = _serialize_exercise(r)
        ex["is_saved"] = ex["exercise_id"] in saved_ids
        recs.append(ex)

    return jsonify({
        "has_assessment": True,
        "safe_to_stretch": True,
        "caution_level": latest.get("caution_level", "low"),
        "affected_areas": areas,
        "recommendations": recs,
        "message": f"Showing gentle educational exercises matched to: {', '.join(areas)}.",
    })


@app.route("/api/exercises/save", methods=["POST"])
@login_required_api
def api_save_exercise():
    data = request.get_json(silent=True) or {}
    exercise_id = data.get("exercise_id")
    if not exercise_id:
        return jsonify({"error": "exercise_id is required."}), 400

    user_id = session["user_id"]
    conn = get_db_connection()
    conn.execute(
        "INSERT OR IGNORE INTO Saved_Exercises (user_id, exercise_id) VALUES (?, ?)",
        (user_id, exercise_id),
    )
    conn.commit()
    conn.close()
    return jsonify({"message": "Exercise saved to your library.", "saved": True})


@app.route("/api/exercises/save/<int:exercise_id>", methods=["DELETE"])
@login_required_api
def api_unsave_exercise(exercise_id: int):
    user_id = session["user_id"]
    conn = get_db_connection()
    conn.execute(
        "DELETE FROM Saved_Exercises WHERE user_id = ? AND exercise_id = ?",
        (user_id, exercise_id),
    )
    conn.commit()
    conn.close()
    return jsonify({"message": "Exercise removed from saved list.", "saved": False})


@app.route("/api/exercises/saved", methods=["GET"])
@login_required_api
def api_get_saved_exercises():
    user_id = session["user_id"]
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT e.*, s.saved_at
        FROM Saved_Exercises s
        JOIN Exercises e ON e.exercise_id = s.exercise_id
        WHERE s.user_id = ?
        ORDER BY s.saved_at DESC
        """,
        (user_id,),
    ).fetchall()
    conn.close()
    return jsonify({"saved_exercises": [_serialize_exercise(r) for r in rows]})


@app.route("/api/exercises/complete", methods=["POST"])
@login_required_api
def api_complete_exercise():
    data = request.get_json(silent=True) or {}
    exercise_id = data.get("exercise_id")
    if not exercise_id:
        return jsonify({"error": "exercise_id is required."}), 400

    user_id = session["user_id"]
    conn = get_db_connection()
    conn.execute(
        "INSERT INTO Exercise_History (user_id, exercise_id, completion_status) VALUES (?, ?, 'completed')",
        (user_id, exercise_id),
    )
    conn.commit()
    conn.close()
    return jsonify({"message": "Exercise marked as completed!"})


@app.route("/api/exercises/history", methods=["GET"])
@login_required_api
def api_exercise_history():
    user_id = session["user_id"]
    conn = get_db_connection()
    rows = conn.execute(
        """
        SELECT h.history_id, h.completion_status, h.completed_at,
               e.exercise_id, e.exercise_name, e.muscle_group, e.duration
        FROM Exercise_History h
        JOIN Exercises e ON e.exercise_id = h.exercise_id
        WHERE h.user_id = ?
        ORDER BY h.completed_at DESC, h.history_id DESC
        LIMIT 50
        """,
        (user_id,),
    ).fetchall()
    conn.close()
    return jsonify({"history": [dict(r) for r in rows]})


# ---------------------------------------------------------------------------
# AI Chatbot API
# ---------------------------------------------------------------------------

@app.route("/api/chat", methods=["POST"])
def api_chat():
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", "")).strip()
    include_context = bool(data.get("include_context", True))

    if not message:
        return jsonify({"error": "Please enter a message."}), 400

    assessment_context = get_latest_assessment_for_request() if include_context else None
    result = generate_chat_response(message, assessment_context)

    user_id = session.get("user_id")
    if user_id:
        conn = get_db_connection()
        conn.execute(
            "INSERT INTO Chat_History (user_id, message, response) VALUES (?, ?, ?)",
            (user_id, message, result["response"]),
        )
        conn.commit()
        conn.close()

    return jsonify(result)


@app.route("/api/chat/history", methods=["GET", "DELETE"])
@login_required_api
def api_chat_history():
    user_id = session["user_id"]
    conn = get_db_connection()
    if request.method == "DELETE":
        conn.execute("DELETE FROM Chat_History WHERE user_id = ?", (user_id,))
        conn.commit()
        conn.close()
        return jsonify({"message": "Conversation history cleared."})

    rows = conn.execute(
        """
        SELECT chat_id, message, response, created_at
        FROM Chat_History
        WHERE user_id = ?
        ORDER BY chat_id ASC
        LIMIT 50
        """,
        (user_id,),
    ).fetchall()
    conn.close()
    return jsonify({"history": [dict(r) for r in rows]})


# ---------------------------------------------------------------------------
# Progress & Dashboard API
# ---------------------------------------------------------------------------

@app.route("/api/progress", methods=["GET", "POST"])
@login_required_api
def api_progress():
    user_id = session["user_id"]
    conn = get_db_connection()

    if request.method == "POST":
        data = request.get_json(silent=True) or {}
        affected_area = str(data.get("affected_area", "")).strip()
        notes = str(data.get("notes", "")).strip()
        try:
            pain_level = int(data.get("pain_level", 0))
            if pain_level < 1 or pain_level > 10:
                raise ValueError()
        except (TypeError, ValueError):
            conn.close()
            return jsonify({"error": "Pain level must be between 1 and 10."}), 400

        if not affected_area:
            conn.close()
            return jsonify({"error": "Please specify the affected area."}), 400

        conn.execute(
            "INSERT INTO Pain_Progress (user_id, affected_area, pain_level, notes) VALUES (?, ?, ?, ?)",
            (user_id, affected_area, pain_level, notes),
        )
        conn.commit()
        conn.close()
        return jsonify({"message": "Discomfort level recorded."}), 201

    time_range = request.args.get("range", "daily").lower()
    date_filter = ""
    if time_range == "daily":
        date_filter = "AND recorded_at >= datetime('now', '-14 days')"
    elif time_range == "weekly":
        date_filter = "AND recorded_at >= datetime('now', '-60 days')"
    elif time_range == "monthly":
        date_filter = "AND recorded_at >= datetime('now', '-365 days')"

    rows = conn.execute(
        f"""
        SELECT progress_id, affected_area, pain_level, notes, recorded_at
        FROM Pain_Progress
        WHERE user_id = ? {date_filter}
        ORDER BY recorded_at ASC, progress_id ASC
        """,
        (user_id,),
    ).fetchall()
    conn.close()
    return jsonify({"progress": [dict(r) for r in rows], "range": time_range})


@app.route("/api/dashboard", methods=["GET"])
@login_required_api
def api_dashboard():
    user_id = session["user_id"]
    conn = get_db_connection()

    assessments_count = conn.execute(
        "SELECT COUNT(*) FROM Muscle_Assessments WHERE user_id = ?", (user_id,)
    ).fetchone()[0]
    saved_count = conn.execute(
        "SELECT COUNT(*) FROM Saved_Exercises WHERE user_id = ?", (user_id,)
    ).fetchone()[0]
    completed_count = conn.execute(
        "SELECT COUNT(*) FROM Exercise_History WHERE user_id = ?", (user_id,)
    ).fetchone()[0]
    progress_count = conn.execute(
        "SELECT COUNT(*) FROM Pain_Progress WHERE user_id = ?", (user_id,)
    ).fetchone()[0]

    weekly_rows = conn.execute(
        """
        SELECT strftime('%w', completed_at) AS dow, COUNT(*) AS cnt
        FROM Exercise_History
        WHERE user_id = ? AND completed_at >= datetime('now', '-7 days')
        GROUP BY dow
        """,
        (user_id,),
    ).fetchall()
    conn.close()

    weekly_map = {int(r["dow"]): r["cnt"] for r in weekly_rows}
    # Sun=0..Sat=6 -> Mon..Sun
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    dow_order = [1, 2, 3, 4, 5, 6, 0]
    weekly_activity = [
        {"day": d, "count": weekly_map.get(idx, 0)} for d, idx in zip(days, dow_order)
    ]

    latest = get_latest_assessment_for_request()
    return jsonify({
        "stats": {
            "assessments_count": assessments_count,
            "saved_count": saved_count,
            "completed_count": completed_count,
            "progress_count": progress_count,
        },
        "latest_assessment": latest,
        "weekly_activity": weekly_activity,
    })


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
