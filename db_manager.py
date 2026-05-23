import aiosqlite
import logging
from datetime import datetime, timedelta, timezone

logger = logging.getLogger("LifeLoger.DBManager")
DB_FILE = "health_tracker.db"

def get_today_kst() -> str:
    """Returns today's date in KST (Korean Standard Time, UTC+9) as YYYY-MM-DD."""
    kst = timezone(timedelta(hours=9))
    now_kst = datetime.now(kst)
    return now_kst.strftime("%Y-%m-%d")

async def init_db():
    """Initializes the SQLite database with the updated rich schema matching the Excel dashboard."""
    async with aiosqlite.connect(DB_FILE) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS health_logs (
                date TEXT PRIMARY KEY,
                weight REAL,
                body_fat REAL,
                sleep_bedtime TEXT,
                sleep_waketime TEXT,
                sleep_hours REAL,
                first_meal_time TEXT,
                last_meal_time TEXT,
                diet_memo TEXT,
                exercise_start_time TEXT,
                exercise_item TEXT,
                exercise_memo TEXT,
                remarks TEXT
            )
        """)
        await db.commit()
    logger.info("Database initialized successfully with rich schema.")

async def upsert_log(
    date_str: str,
    weight: float | None = None,
    body_fat: float | None = None,
    sleep_bedtime: str | None = None,
    sleep_waketime: str | None = None,
    sleep_hours: float | None = None,
    first_meal_time: str | None = None,
    last_meal_time: str | None = None,
    diet_memo: str | None = None,
    exercise_start_time: str | None = None,
    exercise_item: str | None = None,
    exercise_memo: str | None = None,
    remarks: str | None = None
) -> dict:
    """
    Inserts a new log or updates an existing one for the given date.
    If the date already exists, it merges the data:
    - Retains previous non-null values if incoming values are None.
    - Concatenates text memos (diet_memo, exercise_memo, remarks) with a newline separator if both exist.
    """
    async with aiosqlite.connect(DB_FILE) as db:
        db.row_factory = aiosqlite.Row
        # 1. Fetch existing log for the date
        async with db.execute("SELECT * FROM health_logs WHERE date = ?", (date_str,)) as cursor:
            existing = await cursor.fetchone()

        if existing:
            # Merge with existing values
            merged_weight = weight if weight is not None else existing["weight"]
            merged_body_fat = body_fat if body_fat is not None else existing["body_fat"]
            merged_sleep_bedtime = sleep_bedtime if sleep_bedtime is not None else existing["sleep_bedtime"]
            merged_sleep_waketime = sleep_waketime if sleep_waketime is not None else existing["sleep_waketime"]
            merged_sleep_hours = sleep_hours if sleep_hours is not None else existing["sleep_hours"]
            merged_first_meal_time = first_meal_time if first_meal_time is not None else existing["first_meal_time"]
            merged_last_meal_time = last_meal_time if last_meal_time is not None else existing["last_meal_time"]
            merged_exercise_start_time = exercise_start_time if exercise_start_time is not None else existing["exercise_start_time"]
            merged_exercise_item = exercise_item if exercise_item is not None else existing["exercise_item"]
            
            # Intelligent text field concatenation
            def merge_text(new_val, old_val):
                if new_val:
                    if old_val:
                        return f"{old_val}\n{new_val}"
                    return new_val
                return old_val

            merged_diet_memo = merge_text(diet_memo, existing["diet_memo"])
            merged_exercise_memo = merge_text(exercise_memo, existing["exercise_memo"])
            merged_remarks = merge_text(remarks, existing["remarks"])
        else:
            # Use raw incoming values
            merged_weight = weight
            merged_body_fat = body_fat
            merged_sleep_bedtime = sleep_bedtime
            merged_sleep_waketime = sleep_waketime
            merged_sleep_hours = sleep_hours
            merged_first_meal_time = first_meal_time
            merged_last_meal_time = last_meal_time
            merged_diet_memo = diet_memo
            merged_exercise_start_time = exercise_start_time
            merged_exercise_item = exercise_item
            merged_exercise_memo = exercise_memo
            merged_remarks = remarks

        # 2. Perform the UPSERT
        await db.execute("""
            INSERT OR REPLACE INTO health_logs (
                date, weight, body_fat, sleep_bedtime, sleep_waketime, sleep_hours,
                first_meal_time, last_meal_time, diet_memo, 
                exercise_start_time, exercise_item, exercise_memo, remarks
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            date_str, merged_weight, merged_body_fat, merged_sleep_bedtime, merged_sleep_waketime, merged_sleep_hours,
            merged_first_meal_time, merged_last_meal_time, merged_diet_memo,
            merged_exercise_start_time, merged_exercise_item, merged_exercise_memo, merged_remarks
        ))
        await db.commit()
        
        logger.info(f"Upserted health log for date={date_str}")
        return {
            "date": date_str,
            "weight": merged_weight,
            "body_fat": merged_body_fat,
            "sleep_bedtime": merged_sleep_bedtime,
            "sleep_waketime": merged_sleep_waketime,
            "sleep_hours": merged_sleep_hours,
            "first_meal_time": merged_first_meal_time,
            "last_meal_time": merged_last_meal_time,
            "diet_memo": merged_diet_memo,
            "exercise_start_time": merged_exercise_start_time,
            "exercise_item": merged_exercise_item,
            "exercise_memo": merged_exercise_memo,
            "remarks": merged_remarks
        }

async def get_summary_data(days: int = 7) -> list[dict]:
    """
    Retrieves health logs from (today - days + 1) to today (KST).
    Returns a list of dicts, sorted by date in ascending order.
    """
    today_str = get_today_kst()
    today_dt = datetime.strptime(today_str, "%Y-%m-%d")
    start_dt = today_dt - timedelta(days=days - 1)
    start_date_str = start_dt.strftime("%Y-%m-%d")

    async with aiosqlite.connect(DB_FILE) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM health_logs WHERE date >= ? AND date <= ? ORDER BY date ASC",
            (start_date_str, today_str)
        ) as cursor:
            rows = await cursor.fetchall()
            
            summary = []
            for row in rows:
                summary.append({
                    "date": row["date"],
                    "weight": row["weight"],
                    "body_fat": row["body_fat"],
                    "sleep_bedtime": row["sleep_bedtime"],
                    "sleep_waketime": row["sleep_waketime"],
                    "sleep_hours": row["sleep_hours"],
                    "first_meal_time": row["first_meal_time"],
                    "last_meal_time": row["last_meal_time"],
                    "diet_memo": row["diet_memo"],
                    "exercise_start_time": row["exercise_start_time"],
                    "exercise_item": row["exercise_item"],
                    "exercise_memo": row["exercise_memo"],
                    "remarks": row["remarks"]
                })
            return summary

async def delete_log(date_str: str) -> bool:
    """Deletes the health log for the given date. Returns True if deleted, False if not found."""
    async with aiosqlite.connect(DB_FILE) as db:
        async with db.execute("SELECT 1 FROM health_logs WHERE date = ?", (date_str,)) as cursor:
            exists = await cursor.fetchone()
        if not exists:
            return False
        await db.execute("DELETE FROM health_logs WHERE date = ?", (date_str,))
        await db.commit()
    logger.info(f"Deleted health log for date={date_str}")
    return True

async def check_log_exists(date_str: str) -> bool:
    """Checks if a log entry exists for the given date."""
    async with aiosqlite.connect(DB_FILE) as db:
        async with db.execute("SELECT 1 FROM health_logs WHERE date = ?", (date_str,)) as cursor:
            row = await cursor.fetchone()
            return row is not None

