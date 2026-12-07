"""Database initialization, schema management, and exercise seeding for MyoAssist."""

import json
import os
import sqlite3
import re
from typing import Optional

DB_PATH = os.environ.get(
    "MYOASSIST_DB_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "myoassist.db"),
)


DATABASE_URL = os.environ.get("DATABASE_URL") or os.environ.get("NEON_DATABASE_URL")


class HybridRow(dict):
    """Dict-like row that also supports SQLite's row[0] access pattern."""
    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)


def _row_factory(cursor):
    names = [column.name for column in cursor.description]
    return lambda values: HybridRow(zip(names, values))


class PostgresCursor:
    def __init__(self, cursor):
        self._cursor = cursor
        self.lastrowid = None

    def execute(self, sql, params=()):
        sql = _postgres_sql(sql)
        insert_match = re.search(r"\bINSERT\s+INTO\s+(\w+)", sql, re.I)
        if insert_match and "RETURNING" not in sql.upper():
            table = insert_match.group(1).lower()
            id_column = {"users": "user_id", "muscle_assessments": "assessment_id", "exercises": "exercise_id", "saved_exercises": "id", "exercise_history": "history_id", "pain_progress": "progress_id", "chat_history": "chat_id"}.get(table)
            if id_column:
                sql = sql.rstrip().rstrip(";") + f" RETURNING {id_column}"
        self._cursor.execute(sql, params)
        if insert_match and self._cursor.description:
            returned = self._cursor.fetchone()
            self.lastrowid = returned[0] if returned else None
            self._returned = returned
        else:
            self._returned = None
        return self

    def fetchone(self):
        if self._returned is not None:
            row, self._returned = self._returned, None
            return row
        return self._cursor.fetchone()

    def fetchall(self):
        rows = self._cursor.fetchall()
        if self._returned is not None:
            rows.insert(0, self._returned)
            self._returned = None
        return rows

    def executescript(self, script):
        for statement in script.split(";"):
            if statement.strip():
                self.execute(statement)


class PostgresConnection:
    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, params=()):
        return PostgresCursor(self._conn.cursor()).execute(sql, params)

    def cursor(self):
        return PostgresCursor(self._conn.cursor())

    def commit(self): self._conn.commit()
    def close(self): self._conn.close()


def _postgres_sql(sql):
    ignore_conflict = bool(re.search(r"INSERT\s+OR\s+IGNORE\s+INTO", sql, re.I))
    sql = re.sub(r"INSERT\s+OR\s+IGNORE\s+INTO", "INSERT INTO", sql, flags=re.I)
    sql = sql.replace("strftime('%w', completed_at)", "EXTRACT(DOW FROM completed_at)::int")
    sql = sql.replace("datetime('now', '-7 days')", "(CURRENT_TIMESTAMP - INTERVAL '7 days')")
    if ignore_conflict and re.search(r"ON\s+CONFLICT", sql, re.I) is None:
        sql = sql.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    return sql.replace("?", "%s")


def get_db_connection():
    """Return a SQLite connection with row_factory enabled and foreign keys on."""
    if DATABASE_URL:
        import psycopg
        conn = psycopg.connect(DATABASE_URL, row_factory=_row_factory)
        return PostgresConnection(conn)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    """Create all required tables if they do not exist and seed initial exercises."""
    conn = get_db_connection()
    cur = conn.cursor()

    schema = (
        """
        CREATE TABLE IF NOT EXISTS Users (
            user_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        );

        CREATE TABLE IF NOT EXISTS Muscle_Assessments (
            assessment_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            affected_area TEXT NOT NULL,
            pain_intensity INTEGER NOT NULL,
            pain_duration TEXT NOT NULL,
            symptom_type TEXT NOT NULL,
            activity_context TEXT NOT NULL,
            movement_effect TEXT NOT NULL,
            previous_history TEXT NOT NULL,
            assessment_result TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS Exercises (
            exercise_id INTEGER PRIMARY KEY AUTOINCREMENT,
            exercise_name TEXT NOT NULL,
            muscle_group TEXT NOT NULL,
            description TEXT NOT NULL,
            instructions TEXT NOT NULL,
            duration INTEGER NOT NULL,
            repetitions TEXT NOT NULL,
            image_url TEXT NOT NULL,
            video_url TEXT NOT NULL,
            precautions TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS Saved_Exercises (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            exercise_id INTEGER NOT NULL,
            saved_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(user_id, exercise_id),
            FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE CASCADE,
            FOREIGN KEY (exercise_id) REFERENCES Exercises(exercise_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS Exercise_History (
            history_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            exercise_id INTEGER NOT NULL,
            completion_status TEXT NOT NULL DEFAULT 'completed',
            completed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE CASCADE,
            FOREIGN KEY (exercise_id) REFERENCES Exercises(exercise_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS Pain_Progress (
            progress_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            affected_area TEXT NOT NULL,
            pain_level INTEGER NOT NULL,
            notes TEXT DEFAULT '',
            recorded_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS Chat_History (
            chat_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            message TEXT NOT NULL,
            response TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE CASCADE
        );
        """
    )
    if DATABASE_URL:
        schema = re.sub(r"INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY", schema)
        schema = re.sub(r"DATETIME DEFAULT CURRENT_TIMESTAMP", "TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP", schema)
    cur.executescript(schema)

    # Seed exercises if table is empty
    count = cur.execute("SELECT COUNT(*) FROM Exercises").fetchone()[0]
    if count == 0:
        seed_exercises(cur)

    conn.commit()
    conn.close()


def seed_exercises(cur: sqlite3.Cursor) -> None:
    """Populate the Exercises table with educational stretching & mobility exercises."""
    exercises = [
        {
            "exercise_name": "Gentle Neck Side Tilt",
            "muscle_group": "Neck",
            "description": "A slow, controlled lateral stretch to ease tension in the upper trapezius and side neck muscles.",
            "instructions": json.dumps([
                "Sit or stand upright with your shoulders relaxed and away from your ears.",
                "Slowly tilt your right ear toward your right shoulder without raising the shoulder.",
                "Hold gently for 20–30 seconds while breathing steadily.",
                "Return smoothly to center and repeat on the left side."
            ]),
            "duration": 30,
            "repetitions": "2–3 reps per side",
            "image_url": "neck-tilt",
            "video_url": "https://www.youtube.com/results?search_query=gentle+neck+side+tilt+stretch+physiotherapy",
            "precautions": "Avoid forcing the head with your hand. Stop immediately if you feel dizziness, tingling, or sharp radiating pain."
        },
        {
            "exercise_name": "Chin Tuck Posture Reset",
            "muscle_group": "Neck",
            "description": "Gentle deep neck flexor activation to counter forward-head posture from desk or screen work.",
            "instructions": json.dumps([
                "Sit tall looking straight ahead.",
                "Gently glide your chin straight back as if making a double chin, keeping your eyes level.",
                "Hold for 5 seconds, feeling a mild lengthen at the back of the neck.",
                "Relax back to neutral."
            ]),
            "duration": 30,
            "repetitions": "8–10 slow repetitions",
            "image_url": "chin-tuck",
            "video_url": "https://www.youtube.com/results?search_query=chin+tuck+exercise+neck+posture",
            "precautions": "Keep the movement small and pain-free. Do not tilt your head up or down."
        },
        {
            "exercise_name": "Slow Shoulder Rolls",
            "muscle_group": "Shoulders",
            "description": "Circular shoulder mobility movement to relieve upper-shoulder stiffness and encourage blood flow.",
            "instructions": json.dumps([
                "Stand or sit comfortably with your arms resting by your sides.",
                "Inhale as you lift your shoulders up toward your ears.",
                "Exhale as you roll them back and down in a smooth circle.",
                "Complete the set backward, then reverse direction forward."
            ]),
            "duration": 40,
            "repetitions": "10 backward, 10 forward",
            "image_url": "shoulder-rolls",
            "video_url": "https://www.youtube.com/results?search_query=shoulder+rolls+mobility+exercise",
            "precautions": "Move within a comfortable range. Skip if you have acute shoulder joint catching or sharp pain."
        },
        {
            "exercise_name": "Cross-Body Shoulder Stretch",
            "muscle_group": "Shoulders",
            "description": "Targeted stretch for the posterior deltoid and outer shoulder musculature.",
            "instructions": json.dumps([
                "Stand tall and bring your right arm across your chest at shoulder height.",
                "Use your left forearm to gently support the right upper arm (avoid pressing on the elbow joint).",
                "Hold for 20–30 seconds while keeping the right shoulder relaxed down.",
                "Switch arms and repeat."
            ]),
            "duration": 30,
            "repetitions": "2 reps per arm",
            "image_url": "cross-body-shoulder",
            "video_url": "https://www.youtube.com/results?search_query=cross+body+shoulder+stretch+form",
            "precautions": "Do not pull on the elbow joint directly. Stop if you feel pinching in the front of the shoulder."
        },
        {
            "exercise_name": "Seated Thoracic Open-Book",
            "muscle_group": "Upper back",
            "description": "Gentle rotational mobility exercise for the upper and mid-back (thoracic spine).",
            "instructions": json.dumps([
                "Sit upright on a chair with feet flat on the floor.",
                "Cross your arms over your chest or place fingertips lightly behind your ears.",
                "Slowly rotate your upper torso to the right while keeping your hips facing forward.",
                "Pause for 3 seconds, return to center, and rotate left."
            ]),
            "duration": 45,
            "repetitions": "6–8 rotations per side",
            "image_url": "thoracic-rotation",
            "video_url": "https://www.youtube.com/results?search_query=seated+thoracic+rotation+stretch",
            "precautions": "Keep rotations gentle and controlled. Avoid twisting forcefully if you have spinal disc concerns."
        },
        {
            "exercise_name": "Scapular Squeeze (Shoulder Blade Pinch)",
            "muscle_group": "Upper back",
            "description": "Strengthens and wakes up mid-back postural muscles between the shoulder blades.",
            "instructions": json.dumps([
                "Sit or stand with arms at your sides and elbows bent at 90 degrees.",
                "Gently draw your shoulder blades together and slightly downward.",
                "Hold the squeeze for 5 seconds without shrugging your shoulders up.",
                "Release slowly."
            ]),
            "duration": 40,
            "repetitions": "10–12 repetitions",
            "image_url": "scapular-squeeze",
            "video_url": "https://www.youtube.com/results?search_query=scapular+squeeze+exercise",
            "precautions": "Do not arch your lower back or shrug toward your ears."
        },
        {
            "exercise_name": "Cat-Cow Gentle Spine Mobility",
            "muscle_group": "Lower back",
            "description": "Rhythmic flexion and extension on hands and knees to ease lower and mid-back stiffness.",
            "instructions": json.dumps([
                "Start on hands and knees with wrists under shoulders and knees under hips.",
                "Inhale: gently lower your belly and lift your chest slightly (Cow).",
                "Exhale: softly round your spine toward the ceiling and tuck your tailbone (Cat).",
                "Move smoothly with your breath."
            ]),
            "duration": 45,
            "repetitions": "8–10 slow cycles",
            "image_url": "cat-cow",
            "video_url": "https://www.youtube.com/results?search_query=cat+cow+stretch+gentle+lower+back",
            "precautions": "Use a folded towel under knees if needed. Stop if bending forward or backward causes radiating leg pain."
        },
        {
            "exercise_name": "Supine Knee-to-Chest Mobility",
            "muscle_group": "Lower back",
            "description": "Gentle lower-back and glute lengthening performed lying flat on your back.",
            "instructions": json.dumps([
                "Lie on your back on a mat with knees bent and feet flat.",
                "Slowly bring one knee toward your chest, holding behind the thigh.",
                "Keep your lower back relaxed against the mat and hold 20–30 seconds.",
                "Lower the foot slowly and repeat on the other side."
            ]),
            "duration": 30,
            "repetitions": "2 reps per leg",
            "image_url": "knee-to-chest",
            "video_url": "https://www.youtube.com/results?search_query=single+knee+to+chest+stretch+lower+back",
            "precautions": "Do not yank the knee. Avoid if you feel sharp pain in the hip crease or lower back."
        },
        {
            "exercise_name": "Doorway Chest Opener",
            "muscle_group": "Chest",
            "description": "Opens tight pectoral muscles caused by rounded-shoulder sitting posture.",
            "instructions": json.dumps([
                "Stand in an open doorway with elbows bent at 90 degrees and forearms resting on the doorframe.",
                "Step one foot gently forward until you feel a mild stretch across your chest.",
                "Keep your core engaged and avoid overarching your lower back.",
                "Hold for 20–30 seconds and step back."
            ]),
            "duration": 30,
            "repetitions": "2–3 holds",
            "image_url": "chest-opener",
            "video_url": "https://www.youtube.com/results?search_query=doorway+pectoral+chest+stretch",
            "precautions": "Avoid over-stretching if you have anterior shoulder instability or numbness in your arms."
        },
        {
            "exercise_name": "Gentle Biceps & Forearm Stretch",
            "muscle_group": "Arms",
            "description": "Lengthens the front of the upper arm and forearm after lifting or typing.",
            "instructions": json.dumps([
                "Extend your right arm forward at shoulder height with palm facing up.",
                "With your left hand, gently guide the fingers downward toward the floor.",
                "Keep the elbow soft (not locked) and hold for 20 seconds.",
                "Switch sides and repeat."
            ]),
            "duration": 25,
            "repetitions": "2 reps per arm",
            "image_url": "arm-stretch",
            "video_url": "https://www.youtube.com/results?search_query=gentle+bicep+and+forearm+stretch",
            "precautions": "Keep pressure very light. Stop if you notice tingling in your fingers."
        },
        {
            "exercise_name": "Elbow Flexion & Extension Glide",
            "muscle_group": "Elbows",
            "description": "Smooth range-of-motion glide to reduce stiffness around the elbow joint.",
            "instructions": json.dumps([
                "Stand or sit with your upper arm resting comfortably at your side.",
                "Slowly bend your elbow to bring your palm toward your shoulder.",
                "Slowly straighten the arm back down with control.",
                "Repeat in a smooth, pain-free arc."
            ]),
            "duration": 30,
            "repetitions": "10–12 slow reps per arm",
            "image_url": "elbow-glide",
            "video_url": "https://www.youtube.com/results?search_query=elbow+range+of+motion+exercises",
            "precautions": "Do not force full extension if the joint feels blocked or swollen."
        },
        {
            "exercise_name": "Wrist Flexor & Extensor Stretch",
            "muscle_group": "Wrists",
            "description": "Relieves forearm and wrist tightness from keyboard, mouse, or repetitive hand tasks.",
            "instructions": json.dumps([
                "Extend one arm forward with palm facing away (fingers pointing up).",
                "Gently pull the fingers back with your other hand for 15–20 seconds.",
                "Then point fingers toward the floor (palm facing you) and gently stretch the top of the wrist for 15–20 seconds.",
                "Repeat on the opposite wrist."
            ]),
            "duration": 30,
            "repetitions": "2 cycles per wrist",
            "image_url": "wrist-stretch",
            "video_url": "https://www.youtube.com/results?search_query=wrist+flexor+and+extensor+stretch",
            "precautions": "Use light pressure only. Stop if you experience numbness or pins-and-needles in the hand."
        },
        {
            "exercise_name": "Diaphragmatic Core Breathing",
            "muscle_group": "Abdomen",
            "description": "Gentle abdominal relaxation and deep core breathing to ease braced or tight abdominal muscles.",
            "instructions": json.dumps([
                "Lie on your back with knees bent or sit comfortably upright.",
                "Place one hand on your chest and one on your abdomen.",
                "Inhale slowly through your nose for 4 seconds, letting your belly rise gently.",
                "Exhale slowly through pursed lips for 6 seconds, letting tension soften."
            ]),
            "duration": 60,
            "repetitions": "6–8 deep breaths",
            "image_url": "core-breathing",
            "video_url": "https://www.youtube.com/results?search_query=diaphragmatic+breathing+core+relaxation",
            "precautions": "Stop if abdominal pain worsens with breathing or if you feel lightheaded."
        },
        {
            "exercise_name": "Seated Figure-4 Hip Stretch",
            "muscle_group": "Hips",
            "description": "Gentle piriformis and outer hip stretch you can do right from a chair.",
            "instructions": json.dumps([
                "Sit upright on a sturdy chair with both feet flat.",
                "Cross your right ankle over your left thigh just above the knee.",
                "Keep your back straight and hinge slightly forward from the hips until a mild stretch is felt.",
                "Hold 20–30 seconds, then switch sides."
            ]),
            "duration": 30,
            "repetitions": "2 reps per side",
            "image_url": "figure-4-hip",
            "video_url": "https://www.youtube.com/results?search_query=seated+figure+4+hip+stretch",
            "precautions": "Do not press down on the raised knee. Skip if you have acute hip or knee joint pain."
        },
        {
            "exercise_name": "Standing Supported Quad Stretch",
            "muscle_group": "Thighs",
            "description": "Lengthens the front thigh (quadriceps) muscles while using a wall or chair for balance.",
            "instructions": json.dumps([
                "Stand next to a wall or sturdy chair and hold it with one hand for balance.",
                "Bend your right knee and gently hold your right ankle behind you.",
                "Keep your knees close together and stand tall without arching your lower back.",
                "Hold 20–30 seconds, then switch legs."
            ]),
            "duration": 30,
            "repetitions": "2 reps per leg",
            "image_url": "quad-stretch",
            "video_url": "https://www.youtube.com/results?search_query=standing+quad+stretch+supported",
            "precautions": "Use a strap or towel if you cannot comfortably reach your ankle. Stop if your knee hurts."
        },
        {
            "exercise_name": "Seated Hamstring Lengthening",
            "muscle_group": "Thighs",
            "description": "Safe, supported stretch for the back of the thigh without straining the lower back.",
            "instructions": json.dumps([
                "Sit near the front edge of a chair with one leg extended forward and heel on the floor.",
                "Keep your back tall and hinge forward slightly from the hips.",
                "Feel a gentle stretch along the back of the extended thigh.",
                "Hold 20–30 seconds and switch legs."
            ]),
            "duration": 30,
            "repetitions": "2 reps per leg",
            "image_url": "hamstring-stretch",
            "video_url": "https://www.youtube.com/results?search_query=seated+hamstring+stretch+chair",
            "precautions": "Avoid rounding your lower back or locking the knee aggressively."
        },
        {
            "exercise_name": "Seated Knee Extension Mobility",
            "muscle_group": "Knees",
            "description": "Gentle, low-load knee joint lubrication and quadriceps activation.",
            "instructions": json.dumps([
                "Sit upright in a chair with both feet flat on the floor.",
                "Slowly straighten your right knee until the leg is parallel to the floor.",
                "Pause for 3 seconds, then slowly lower your foot back down.",
                "Repeat smoothly and switch legs."
            ]),
            "duration": 35,
            "repetitions": "10 reps per leg",
            "image_url": "knee-extension",
            "video_url": "https://www.youtube.com/results?search_query=seated+knee+extension+mobility+exercise",
            "precautions": "Avoid if the knee is acutely swollen, locked, or painful with unweighted movement."
        },
        {
            "exercise_name": "Wall-Supported Calf Stretch",
            "muscle_group": "Calves",
            "description": "Classic gentle stretch for the gastrocnemius and soleus muscles in the lower leg.",
            "instructions": json.dumps([
                "Stand facing a wall with both hands resting against it at chest height.",
                "Step your right foot back about two feet, keeping the heel flat on the floor and toes pointing straight ahead.",
                "Gently bend your front left knee until you feel a mild stretch in your right calf.",
                "Hold 25–30 seconds, then switch legs."
            ]),
            "duration": 30,
            "repetitions": "2 reps per leg",
            "image_url": "calf-stretch",
            "video_url": "https://www.youtube.com/results?search_query=wall+calf+stretch+proper+form",
            "precautions": "Do not bounce. Stop if you feel sharp Achilles tendon pain."
        },
        {
            "exercise_name": "Seated Ankle Circles & Pumps",
            "muscle_group": "Ankles",
            "description": "Improves ankle joint mobility and lower-leg circulation after prolonged sitting or standing.",
            "instructions": json.dumps([
                "Sit comfortably and lift one foot slightly off the floor.",
                "Slowly point your toes away from you, then pull them back toward your shin (5 times).",
                "Draw 8 slow, wide circles with your big toe clockwise, then 8 counterclockwise.",
                "Switch to the other ankle."
            ]),
            "duration": 35,
            "repetitions": "1 set per ankle",
            "image_url": "ankle-circles",
            "video_url": "https://www.youtube.com/results?search_query=ankle+pumps+and+circles+exercise",
            "precautions": "Keep movements smooth and pain-free. Avoid if you have a recent ankle sprain with swelling."
        },
    ]

    for ex in exercises:
        cur.execute(
            """
            INSERT INTO Exercises (
                exercise_name, muscle_group, description, instructions,
                duration, repetitions, image_url, video_url, precautions
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ex["exercise_name"],
                ex["muscle_group"],
                ex["description"],
                ex["instructions"],
                ex["duration"],
                ex["repetitions"],
                ex["image_url"],
                ex["video_url"],
                ex["precautions"],
            ),
        )
