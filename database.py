import aiosqlite
from datetime import datetime, timezone, timedelta
import random

def now():
    return datetime.now(timezone.utc)
def stamp(dt=None):
    return (dt or now()).isoformat(timespec="seconds")

class Database:
    def __init__(self,path="black_city.sqlite3"):
        self.path=path
        self.db=None

    async def connect(self):
        self.db=await aiosqlite.connect(self.path)
        self.db.row_factory=aiosqlite.Row
        await self.db.execute("PRAGMA journal_mode=WAL")
        await self.db.execute("PRAGMA foreign_keys=ON")
        await self.db.executescript("""
        CREATE TABLE IF NOT EXISTS users(user_id INTEGER PRIMARY KEY,username TEXT NOT NULL DEFAULT '',created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS players(
          user_id INTEGER PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
          name TEXT NOT NULL,cash INTEGER NOT NULL DEFAULT 5000,bank INTEGER NOT NULL DEFAULT 10000,
          level INTEGER NOT NULL DEFAULT 1,xp INTEGER NOT NULL DEFAULT 0,rep INTEGER NOT NULL DEFAULT 0,
          health INTEGER NOT NULL DEFAULT 100,energy INTEGER NOT NULL DEFAULT 100,job TEXT,
          total_earned INTEGER NOT NULL DEFAULT 0,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS states(user_id INTEGER PRIMARY KEY,state TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS cooldowns(user_id INTEGER NOT NULL,action TEXT NOT NULL,at TEXT NOT NULL,PRIMARY KEY(user_id,action));
        CREATE TABLE IF NOT EXISTS inventory(user_id INTEGER NOT NULL,item TEXT NOT NULL,qty INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(user_id,item));
        CREATE TABLE IF NOT EXISTS cars(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL,car_key TEXT NOT NULL,name TEXT NOT NULL,price INTEGER NOT NULL,created_at TEXT NOT NULL,UNIQUE(user_id,car_key));
        CREATE TABLE IF NOT EXISTS businesses(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL,biz_key TEXT NOT NULL,name TEXT NOT NULL,price INTEGER NOT NULL,income INTEGER NOT NULL,stored INTEGER NOT NULL DEFAULT 0,last_collect TEXT NOT NULL,UNIQUE(user_id,biz_key));
        CREATE TABLE IF NOT EXISTS duels(id INTEGER PRIMARY KEY AUTOINCREMENT,challenger_id INTEGER NOT NULL,opponent_id INTEGER NOT NULL,status TEXT NOT NULL DEFAULT 'pending',created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_duels_opponent ON duels(opponent_id,status);
        CREATE INDEX IF NOT EXISTS idx_players_rank ON players(cash,bank);
        """)
        await self.db.commit()

    async def close(self):
        if self.db: await self.db.close()
    async def one(self,sql,args=()):
        cur=await self.db.execute(sql,args); return await cur.fetchone()
    async def all(self,sql,args=()):
        cur=await self.db.execute(sql,args); return await cur.fetchall()
    async def run(self,sql,args=()):
        cur=await self.db.execute(sql,args); await self.db.commit(); return cur.rowcount

    async def ensure_user(self,uid,username):
        await self.run("INSERT INTO users VALUES(?,?,?) ON CONFLICT(user_id) DO UPDATE SET username=excluded.username",(uid,username,stamp()))
    async def player(self,uid):
        return await self.one("SELECT * FROM players WHERE user_id=?",(uid,))
    async def create_player(self,uid,name):
        await self.run("INSERT OR IGNORE INTO players(user_id,name,created_at) VALUES(?,?,?)",(uid,name,stamp()))
    async def set_state(self,uid,state):
        await self.run("INSERT INTO states VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET state=excluded.state",(uid,state))
    async def get_state(self,uid):
        r=await self.one("SELECT state FROM states WHERE user_id=?",(uid,)); return r["state"] if r else None
    async def clear_state(self,uid):
        await self.run("DELETE FROM states WHERE user_id=?",(uid,))
    async def set_job(self,uid,job):
        await self.run("UPDATE players SET job=? WHERE user_id=?",(job,uid))
    async def cooldown(self,uid,action,seconds):
        row=await self.one("SELECT at FROM cooldowns WHERE user_id=? AND action=?",(uid,action))
        if row and (now()-datetime.fromisoformat(row["at"])).total_seconds()<seconds: return False
        await self.run("INSERT INTO cooldowns VALUES(?,?,?) ON CONFLICT(user_id,action) DO UPDATE SET at=excluded.at",(uid,action,stamp()))
        return True
    async def cooldown_left(self,uid,action,seconds):
        row=await self.one("SELECT at FROM cooldowns WHERE user_id=? AND action=?",(uid,action))
        if not row: return 0
        return max(0,int(seconds-(now()-datetime.fromisoformat(row["at"])).total_seconds()))
    async def work_result(self,uid,amount,energy,xp):
        await self.db.execute("UPDATE players SET cash=cash+?,total_earned=total_earned+?,energy=MAX(0,energy-?),xp=xp+? WHERE user_id=?",(amount,amount,energy,xp,uid))
        await self._level(uid); await self.db.commit()
    async def _level(self,uid):
        row=await self.one("SELECT level,xp FROM players WHERE user_id=?",(uid,))
        if row:
            level=row["level"]; xp=row["xp"]
            while level<100 and xp>=level*100:
                xp-=level*100; level+=1
            await self.db.execute("UPDATE players SET level=?,xp=? WHERE user_id=?",(level,xp,uid))
    async def bank_move(self,uid,action):
        p=await self.player(uid)
        if not p: return False,0
        if action.startswith("deposit"):
            amount=p["cash"] if action.endswith("_all") else 1000
            if amount<=0 or p["cash"]<amount: return False,0
            await self.run("UPDATE players SET cash=cash-?,bank=bank+? WHERE user_id=?",(amount,amount,uid))
        else:
            amount=p["bank"] if action.endswith("_all") else 1000
            if amount<=0 or p["bank"]<amount: return False,0
            await self.run("UPDATE players SET cash=cash+?,bank=bank-? WHERE user_id=?",(amount,amount,uid))
        return True,amount
    async def buy_item(self,uid,key,price):
        p=await self.player(uid)
        if not p or p["cash"]<price: return False
        await self.db.execute("UPDATE players SET cash=cash-? WHERE user_id=?",(price,uid))
        await self.db.execute("INSERT INTO inventory VALUES(?,?,1) ON CONFLICT(user_id,item) DO UPDATE SET qty=qty+1",(uid,key))
        if key=="food": await self.db.execute("UPDATE players SET energy=MIN(100,energy+35) WHERE user_id=?",(uid,))
        if key=="medkit": await self.db.execute("UPDATE players SET health=MIN(100,health+35) WHERE user_id=?",(uid,))
        await self.db.commit(); return True
    async def inventory(self,uid):
        return await self.all("SELECT item,qty FROM inventory WHERE user_id=? AND qty>0 ORDER BY item",(uid,))
    async def buy_car(self,uid,key,name,price):
        p=await self.player(uid)
        if not p or p["cash"]<price: return False
        try:
            await self.db.execute("UPDATE players SET cash=cash-? WHERE user_id=?",(price,uid))
            await self.db.execute("INSERT INTO cars(user_id,car_key,name,price,created_at) VALUES(?,?,?,?,?)",(uid,key,name,price,stamp()))
            await self.db.commit(); return True
        except Exception:
            await self.db.rollback(); return False
    async def cars(self,uid):
        return await self.all("SELECT name,car_key FROM cars WHERE user_id=? ORDER BY id DESC",(uid,))
    async def count_cars(self,uid):
        r=await self.one("SELECT COUNT(*) n FROM cars WHERE user_id=?",(uid,)); return r["n"]
    async def count_business(self,uid):
        r=await self.one("SELECT COUNT(*) n FROM businesses WHERE user_id=?",(uid,)); return r["n"]
    async def buy_business(self,uid,key,name,price,income):
        p=await self.player(uid)
        if not p or p["cash"]<price: return False
        try:
            await self.db.execute("UPDATE players SET cash=cash-? WHERE user_id=?",(price,uid))
            await self.db.execute("INSERT INTO businesses(user_id,biz_key,name,price,income,last_collect) VALUES(?,?,?,?,?,?)",(uid,key,name,price,income,stamp()))
            await self.db.commit(); return True
        except Exception:
            await self.db.rollback(); return False
    async def collect_business(self,uid):
        rows=await self.all("SELECT * FROM businesses WHERE user_id=?",(uid,))
        total=0; t=now()
        for r in rows:
            last=datetime.fromisoformat(r["last_collect"])
            hours=max(0,(t-last).total_seconds()/3600)
            amount=min(r["income"]*24,int(hours*r["income"]))
            if amount:
                await self.db.execute("UPDATE businesses SET last_collect=?,stored=0 WHERE id=?",(stamp(t),r["id"]))
                total+=amount
        if total: await self.db.execute("UPDATE players SET cash=cash+?,total_earned=total_earned+? WHERE user_id=?",(total,total,uid))
        await self.db.commit(); return total
    async def daily(self,uid):
        if not await self.cooldown(uid,"daily",86400): return 0
        amount=random.randint(1500,3000)
        await self.db.execute("UPDATE players SET cash=cash+?,total_earned=total_earned+?,xp=xp+25 WHERE user_id=?",(amount,amount,uid))
        await self._level(uid); await self.db.commit(); return amount
    async def create_duel(self,a,b):
        await self.run("INSERT INTO duels(challenger_id,opponent_id,created_at) VALUES(?,?,?)",(a,b,stamp()))
    async def pending_duels(self,uid):
        return await self.all("SELECT id,challenger_id FROM duels WHERE opponent_id=? AND status='pending' ORDER BY id DESC LIMIT 5",(uid,))
    async def resolve_duel(self,did,uid):
        d=await self.one("SELECT * FROM duels WHERE id=? AND opponent_id=? AND status='pending'",(did,uid))
        if not d: return None
        a,b=d["challenger_id"],d["opponent_id"]
        pa,pb=await self.player(a),await self.player(b)
        if not pa or not pb: return None
        winner,loser=(a,b) if random.random()<0.5 else (b,a)
        reward=1000
        loser_p=await self.player(loser); loss=min(500,loser_p["cash"])
        await self.db.execute("UPDATE duels SET status='done' WHERE id=?",(did,))
        await self.db.execute("UPDATE players SET cash=cash+?,rep=rep+2 WHERE user_id=?",(reward,winner))
        await self.db.execute("UPDATE players SET cash=cash-?,rep=MAX(0,rep-1) WHERE user_id=?",(loss,loser))
        await self.db.commit(); return winner,loser,reward
    async def decline_duel(self,did,uid):
        await self.run("UPDATE duels SET status='declined' WHERE id=? AND opponent_id=? AND status='pending'",(did,uid))
    async def top(self):
        return await self.all("SELECT name,cash,bank,level FROM players ORDER BY cash+bank DESC LIMIT 10")
    async def stats(self):
        a=await self.one("SELECT COUNT(*) n FROM players")
        b=await self.one("SELECT COALESCE(SUM(cash+bank),0) n FROM players")
        c=await self.one("SELECT COALESCE(SUM(total_earned),0) n FROM players")
        return {"players":a["n"],"cash":b["n"],"earned":c["n"]}
    async def user_ids(self):
        return [r["user_id"] for r in await self.all("SELECT user_id FROM users")]
    async def change_cash(self,uid,amount):
        if not await self.player(uid): return False
        await self.run("UPDATE players SET cash=MAX(0,cash+?) WHERE user_id=?",(amount,uid)); return True
    async def set_level(self,uid,level):
        await self.run("UPDATE players SET level=?,xp=0 WHERE user_id=?",(level,uid))
    async def quest_status(self,uid):
        return {}
