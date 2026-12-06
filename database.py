import aiosqlite
from datetime import datetime, timezone

class Database:
    def __init__(self, path="probe_x.sqlite3"):
        self.path = path
        self.db = None

    async def connect(self):
        self.db = await aiosqlite.connect(self.path)
        self.db.row_factory = aiosqlite.Row
        await self.db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS states (
            user_id INTEGER PRIMARY KEY,
            state TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            query TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS favorites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            value TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(user_id, value)
        );
        """)
        await self.db.commit()

    async def close(self):
        if self.db:
            await self.db.close()

    async def ensure_user(self, user_id, username):
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        await self.db.execute(
            "INSERT INTO users(user_id, username, created_at) VALUES(?,?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET username=excluded.username",
            (user_id, username, now)
        )
        await self.db.commit()

    async def get_user(self, user_id):
        cur = await self.db.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
        return await cur.fetchone()

    async def set_state(self, user_id, state):
        await self.db.execute(
            "INSERT INTO states(user_id,state) VALUES(?,?) "
            "ON CONFLICT(user_id) DO UPDATE SET state=excluded.state",
            (user_id, state)
        )
        await self.db.commit()

    async def get_state(self, user_id):
        cur = await self.db.execute("SELECT state FROM states WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
        return row["state"] if row else None

    async def clear_state(self, user_id):
        await self.db.execute("DELETE FROM states WHERE user_id=?", (user_id,))
        await self.db.commit()

    async def add_history(self, user_id, kind, query):
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        await self.db.execute(
            "INSERT INTO history(user_id,kind,query,created_at) VALUES(?,?,?,?)",
            (user_id, kind, query[:250], now)
        )
        await self.db.commit()

    async def history(self, user_id, limit=8):
        cur = await self.db.execute(
            "SELECT kind,query,created_at FROM history WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit)
        )
        return await cur.fetchall()

    async def count_history(self, user_id):
        cur = await self.db.execute("SELECT COUNT(*) AS n FROM history WHERE user_id=?", (user_id,))
        row = await cur.fetchone()
        return row["n"]

    async def favorites(self, user_id):
        cur = await self.db.execute(
            "SELECT value FROM favorites WHERE user_id=? ORDER BY id DESC", (user_id,)
        )
        return await cur.fetchall()

    async def stats(self):
        a = await self.db.execute("SELECT COUNT(*) AS n FROM users")
        b = await self.db.execute("SELECT COUNT(*) AS n FROM history")
        return {"users": (await a.fetchone())["n"], "requests": (await b.fetchone())["n"]}
