import asyncio
import logging
import os
import random
from datetime import datetime, timedelta, timezone

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from dotenv import load_dotenv

from database import Database

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()}
DB = Database(os.getenv("DB_PATH", "black_city.sqlite3"))
dp = Dispatcher()
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("black-city-rp")

JOBS = {
    "courier": ("Курьер", 650, 90),
    "taxi": ("Таксист", 850, 120),
    "builder": ("Строитель", 1100, 160),
    "mechanic": ("Механик", 1250, 180),
    "programmer": ("Программист", 1700, 240),
}
ITEMS = {
    "food": ("🍔 Еда", 120, "Восстанавливает энергию"),
    "medkit": ("🩹 Аптечка", 450, "Восстанавливает здоровье"),
    "phone": ("📱 Телефон", 1200, "Предмет коллекции"),
    "toolkit": ("🧰 Набор инструментов", 900, "Нужен механику"),
}
CARS = {
    "lada": ("Lada Granta", 18000, 12),
    "sedan": ("Седан", 55000, 24),
    "sport": ("Спорткар", 180000, 55),
    "suv": ("Внедорожник", 260000, 70),
}
def money(n): return f"{int(n):,}".replace(",", " ") + " ₽"
def esc(s): return str(s).replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")

def keyboard(rows):
    kb = InlineKeyboardBuilder()
    for row in rows:
        for label, data in row: kb.button(text=label, callback_data=data)
    kb.adjust(*[len(r) for r in rows])
    return kb.as_markup()

def home_kb():
    return keyboard([
        [("👤 Персонаж","profile"),("📊 Характеристики","stats")],
        [("💼 Работа","jobs"),("💰 Банк","bank")],
        [("🛒 Магазин","shop"),("🚘 Автосалон","cars")],
        [("🏢 Бизнес","business"),("🎒 Инвентарь","inventory")],
        [("📅 Ежедневный бонус","daily"),("📜 Задания","quests")],
        [("⚔️ Дуэли","pvp"),("🏆 Рейтинг","top")],
        [("ℹ️ Помощь","help")]
    ])

def back(): return keyboard([[("⬅️ Главное меню","home")]])
def job_kb():
    return keyboard([[("🚴 Курьер","job:courier"),("🚕 Таксист","job:taxi")],
                     [("👷 Строитель","job:builder"),("🔧 Механик","job:mechanic")],
                     [("💻 Программист","job:programmer")],[("🧹 Уволиться","job:quit")],[("⬅️ Назад","home")]])
def shop_kb():
    rows = [[(f"{v[0]} — {money(v[1])}",f"buy:{k}")] for k,v in ITEMS.items()]
    rows.append([("⬅️ Назад","home")])
    return keyboard(rows)
def car_kb():
    rows = [[(f"🚘 {v[0]} — {money(v[1])}",f"car:{k}")] for k,v in CARS.items()]
    rows.append([("⬅️ Назад","home")])
    return keyboard(rows)

async def render(call, text, markup=None):
    try: await call.message.edit_text(text, reply_markup=markup or back(), disable_web_page_preview=True)
    except Exception: await call.message.answer(text, reply_markup=markup or back(), disable_web_page_preview=True)
    await call.answer()

async def require_player(user_id):
    return await DB.player(user_id)

@dp.message(CommandStart())
async def start(message: Message):
    await DB.ensure_user(message.from_user.id, message.from_user.username or "")
    p = await DB.player(message.from_user.id)
    if not p:
        await DB.set_state(message.from_user.id, "register")
        await message.answer(
            "🔴 <b>BLACK CITY RP</b>\n<i>Твоя жизнь. Твои правила.</i>\n\n"
            "Добро пожаловать в большой город. Здесь ты можешь начать с нуля, найти работу, "
            "заработать состояние, купить транспорт и построить собственную империю.\n\n"
            "✍️ Напиши имя и фамилию персонажа (2–32 символа):"
        )
    else:
        await message.answer(f"🔴 <b>BLACK CITY RP</b>\nС возвращением, <b>{esc(p['name'])}</b>!\n\nВыбирай, чем займёшься сегодня.", reply_markup=home_kb())

@dp.message(Command("id"))
async def show_id(message: Message):
    await message.answer(f"Твой Telegram ID: <code>{message.from_user.id}</code>")

@dp.message(Command("admin"))
async def admin(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        await message.answer("⛔ Нет доступа."); return
    s = await DB.stats()
    await message.answer(f"🛠 <b>BLACK CITY — админ-панель</b>\nИгроков: {s['players']}\nВ обращении: {money(s['cash'])}\nВсего заработано: {money(s['earned'])}\n\nКоманды:\n/addmoney ID СУММА\n/setlevel ID УРОВЕНЬ\n/announce ТЕКСТ")

@dp.message(Command("addmoney"))
async def addmoney(message: Message):
    if message.from_user.id not in ADMIN_IDS: return
    parts=(message.text or "").split()
    if len(parts)!=3 or not parts[1].isdigit() or not parts[2].lstrip("-").isdigit():
        await message.answer("Формат: /addmoney ID СУММА"); return
    ok=await DB.change_cash(int(parts[1]),int(parts[2]))
    await message.answer("Готово." if ok else "Игрок не найден.")

@dp.message(Command("setlevel"))
async def setlevel(message: Message):
    if message.from_user.id not in ADMIN_IDS: return
    parts=(message.text or "").split()
    if len(parts)!=3 or not parts[1].isdigit() or not parts[2].isdigit():
        await message.answer("Формат: /setlevel ID УРОВЕНЬ"); return
    await DB.set_level(int(parts[1]),max(1,min(100,int(parts[2]))))
    await message.answer("Уровень обновлён.")

@dp.message(Command("announce"))
async def announce(message: Message, bot: Bot):
    if message.from_user.id not in ADMIN_IDS: return
    text=(message.text or "").partition(" ")[2].strip()
    if not text: await message.answer("Напиши текст после команды."); return
    ids=await DB.user_ids(); sent=0
    for uid in ids:
        try: await bot.send_message(uid,"📢 <b>Объявление администрации</b>\n\n"+esc(text)); sent+=1
        except Exception: pass
    await message.answer(f"Рассылка завершена: {sent} игроков.")

@dp.message()
async def text_handler(message: Message):
    state=await DB.get_state(message.from_user.id)
    if state=="register":
        name=" ".join((message.text or "").split())
        if not 2 <= len(name) <= 32 or any(ch.isdigit() for ch in name):
            await message.answer("Имя должно содержать 2–32 символа без цифр. Попробуй ещё раз."); return
        await DB.create_player(message.from_user.id,name)
        await DB.clear_state(message.from_user.id)
        await message.answer(f"✅ Персонаж <b>{esc(name)}</b> создан!\n\n🎁 Стартовый капитал: {money(5000)}\n🏦 На банковском счёте: {money(10000)}\n\nДобро пожаловать в BLACK CITY RP.",reply_markup=home_kb())
    elif state=="duel":
        target=(message.text or "").strip()
        if not target.isdigit():
            await message.answer("Отправь Telegram ID соперника числом."); return
        opponent=int(target)
        if opponent==message.from_user.id:
            await message.answer("Нельзя вызвать самого себя."); return
        if not await DB.player(opponent):
            await message.answer("Игрок не найден. Попроси его открыть бота командой /start."); return
        await DB.clear_state(message.from_user.id)
        await DB.create_duel(message.from_user.id,opponent)
        await message.answer("⚔️ Вызов отправлен! Соперник должен принять его в боте.",reply_markup=home_kb())
        try:
            await message.bot.send_message(opponent,f"⚔️ Игрок <code>{message.from_user.id}</code> вызывает тебя на дуэль! Открой /start → Дуэли.")
        except Exception: pass
    else:
        await message.answer("Используй кнопки игрового меню. Напиши /start.",reply_markup=home_kb())

@dp.callback_query(F.data=="home")
async def home(call: CallbackQuery):
    await DB.clear_state(call.from_user.id)
    p=await require_player(call.from_user.id)
    if not p: await call.answer("Сначала создай персонажа через /start",show_alert=True); return
    await render(call,f"🔴 <b>BLACK CITY RP</b>\n\nПривет, <b>{esc(p['name'])}</b>!\n💵 Наличные: <b>{money(p['cash'])}</b>\n🏦 Банк: <b>{money(p['bank'])}</b>\n⭐ Уровень: <b>{p['level']}</b>",home_kb())

@dp.callback_query(F.data=="profile")
async def profile(call: CallbackQuery):
    p=await require_player(call.from_user.id)
    if not p: await call.answer("Создай персонажа: /start",show_alert=True); return
    job=JOBS.get(p["job"],("Безработный",0,0))[0]
    await render(call,f"👤 <b>ПАСПОРТ ГРАЖДАНИНА</b>\n\nИмя: <b>{esc(p['name'])}</b>\nID: <code>{p['user_id']}</code>\nПрофессия: {job}\nУровень: <b>{p['level']}</b>\nОпыт: {p['xp']} XP\nРепутация: {p['rep']}\n\n💵 Наличные: {money(p['cash'])}\n🏦 Счёт: {money(p['bank'])}\n❤️ Здоровье: {p['health']}/100\n⚡ Энергия: {p['energy']}/100")

@dp.callback_query(F.data=="stats")
async def stats(call: CallbackQuery):
    p=await require_player(call.from_user.id)
    await render(call,f"📊 <b>ХАРАКТЕРИСТИКИ</b>\n\n❤️ Здоровье: {p['health']}/100\n⚡ Энергия: {p['energy']}/100\n⭐ Уровень: {p['level']}\n✨ Опыт: {p['xp']}/{p['level']*100}\n🏅 Репутация: {p['rep']}\n🚘 Машин: {await DB.count_cars(call.from_user.id)}\n🏢 Бизнесов: {await DB.count_business(call.from_user.id)}")

@dp.callback_query(F.data=="jobs")
async def jobs(call: CallbackQuery):
    p=await require_player(call.from_user.id)
    current=JOBS.get(p["job"],("Безработный",0,0))[0]
    text="💼 <b>ЦЕНТР ЗАНЯТОСТИ</b>\n\nТекущая работа: <b>"+current+"</b>\n\nВыбери профессию. Работать можно раз в несколько минут.\n\n"
    for k,(n,pay,energy) in JOBS.items(): text+=f"• {n}: {money(pay)} за смену, −{energy} энергии\n"
    await render(call,text,job_kb())

@dp.callback_query(F.data.startswith("job:"))
async def choose_job(call: CallbackQuery):
    key=call.data.split(":",1)[1]
    if key=="quit":
        await DB.set_job(call.from_user.id,None); await render(call,"Ты уволился. Теперь ты безработный."); return
    if key not in JOBS: await call.answer(); return
    await DB.set_job(call.from_user.id,key)
    await render(call,f"✅ Ты устроился на работу: <b>{JOBS[key][0]}</b>!\nВозвращайся в меню и выходи на смену.",home_kb())

@dp.callback_query(F.data=="work")
async def work(call: CallbackQuery):
    p=await require_player(call.from_user.id)
    if not p["job"]:
        await render(call,"Сначала найди работу в центре занятости.",job_kb()); return
    name,pay,energy=JOBS[p["job"]]
    if p["energy"]<energy:
        await render(call,"😴 Недостаточно энергии. Купи еду в магазине или отдохни позже."); return
    ok=await DB.cooldown(call.from_user.id,"work",900)
    if not ok:
        left=await DB.cooldown_left(call.from_user.id,"work",900)
        await render(call,f"⏳ Ты уже работал. Следующая смена через {left//60} мин. {left%60} сек."); return
    bonus=random.randint(0,max(50,pay//5))
    earned=pay+bonus
    await DB.work_result(call.from_user.id,earned,energy,random.randint(18,35))
    await render(call,f"✅ <b>Смена завершена!</b>\nПрофессия: {name}\nЗарплата: {money(pay)}\nПремия: {money(bonus)}\n\n💵 Получено: <b>{money(earned)}</b>\n⚡ Потрачено энергии: {energy}\n✨ Получен опыт.",home_kb())

@dp.callback_query(F.data=="bank")
async def bank(call: CallbackQuery):
    p=await require_player(call.from_user.id)
    kb=keyboard([[("➕ Положить 1 000","deposit"),("➖ Снять 1 000","withdraw")],[("➕ Положить всё","deposit_all"),("➖ Снять всё","withdraw_all")],[("⬅️ Назад","home")]])
    await render(call,f"🏦 <b>BLACK CITY BANK</b>\n\n💵 Наличные: {money(p['cash'])}\n💳 На счёте: {money(p['bank'])}\n\nВыбери операцию:",kb)

@dp.callback_query(F.data.in_({"deposit","withdraw","deposit_all","withdraw_all"}))
async def bank_action(call: CallbackQuery):
    ok,amount=await DB.bank_move(call.from_user.id,call.data)
    await render(call,(f"✅ Операция выполнена: {money(amount)}" if ok else "❌ Недостаточно средств."),home_kb())

@dp.callback_query(F.data=="shop")
async def shop(call: CallbackQuery):
    await render(call,"🛒 <b>ГОРОДСКОЙ МАГАЗИН</b>\n\nПокупай предметы для своего персонажа.",shop_kb())

@dp.callback_query(F.data.startswith("buy:"))
async def buy_item(call: CallbackQuery):
    key=call.data.split(":")[1]
    if key not in ITEMS: await call.answer(); return
    name,price,_=ITEMS[key]
    ok=await DB.buy_item(call.from_user.id,key,price)
    await render(call,(f"✅ Куплено: {name}" if ok else f"❌ Не хватает денег. Цена: {money(price)}"),shop_kb())

@dp.callback_query(F.data=="inventory")
async def inventory(call: CallbackQuery):
    items=await DB.inventory(call.from_user.id)
    text="🎒 <b>ИНВЕНТАРЬ</b>\n\n"
    text += "\n".join(f"• {ITEMS.get(x['item'],(x['item'],))[0]} × {x['qty']}" for x in items) if items else "Пока пусто."
    await render(call,text)

@dp.callback_query(F.data=="cars")
async def cars(call: CallbackQuery):
    owned=await DB.cars(call.from_user.id)
    text="🚘 <b>АВТОСАЛОН</b>\n\n"
    text+="Твой гараж:\n"+("\n".join(f"• {esc(x['name'])}" for x in owned) if owned else "Пока нет автомобилей.")+"\n\nВыбери автомобиль для покупки:"
    await render(call,text,car_kb())

@dp.callback_query(F.data.startswith("car:"))
async def buy_car(call: CallbackQuery):
    key=call.data.split(":")[1]
    if key not in CARS: await call.answer(); return
    name,price,bonus=CARS[key]
    ok=await DB.buy_car(call.from_user.id,key,name,price)
    await render(call,(f"🚘 Поздравляем! Ты купил <b>{name}</b>." if ok else f"❌ Не хватает денег или такая машина уже есть. Цена: {money(price)}"),car_kb())

@dp.callback_query(F.data=="business")
async def business(call: CallbackQuery):
    p=await require_player(call.from_user.id)
    owned=await DB.count_business(call.from_user.id)
    kb=keyboard([[("🏪 Купить продуктовый магазин — 80 000","biz:shop")],[("🔧 Купить автосервис — 150 000","biz:service")],[("🏢 Купить офис — 300 000","biz:office")],[("💸 Собрать доход","biz:collect")],[("⬅️ Назад","home")]])
    await render(call,f"🏢 <b>БИЗНЕС-ЦЕНТР</b>\n\nТвои предприятия: {owned}\n💵 Наличные: {money(p['cash'])}\n\nПокупай бизнес и получай пассивный доход.",kb)

@dp.callback_query(F.data.startswith("biz:"))
async def biz_action(call: CallbackQuery):
    key=call.data.split(":")[1]
    if key=="collect":
        amount=await DB.collect_business(call.from_user.id)
        await render(call,(f"💰 Ты собрал доход: {money(amount)}" if amount else "Пока нет накопленного дохода.")); return
    catalog={"shop":("Продуктовый магазин",80000,2200),"service":("Автосервис",150000,4500),"office":("Офис",300000,9000)}
    if key not in catalog: await call.answer(); return
    name,price,income=catalog[key]
    ok=await DB.buy_business(call.from_user.id,key,name,price,income)
    await render(call,(f"🏢 Поздравляем! Теперь тебе принадлежит: <b>{name}</b>.\nДоход начисляется со временем." if ok else f"❌ Не хватает денег или этот бизнес уже куплен. Цена: {money(price)}"))

@dp.callback_query(F.data=="daily")
async def daily(call: CallbackQuery):
    amount=await DB.daily(call.from_user.id)
    if amount: await render(call,f"🎁 <b>ЕЖЕДНЕВНЫЙ БОНУС</b>\n\nТы получил {money(amount)} и 25 XP. Заходи каждый день!",home_kb())
    else: await render(call,"⏳ Ты уже забрал ежедневный бонус. Возвращайся завтра.")

@dp.callback_query(F.data=="quests")
async def quests(call: CallbackQuery):
    p=await require_player(call.from_user.id)
    done=await DB.quest_status(call.from_user.id)
    kb=keyboard([[("💼 Отработать смену","work")],[("🎁 Получить ежедневный бонус","daily")],[("⬅️ Назад","home")]])
    await render(call,f"📜 <b>ЗАДАНИЯ</b>\n\n1. Устройся на работу и отработай смену.\n2. Забирай ежедневный бонус.\n3. Повышай уровень и покупай имущество.\n\nТвой прогресс: уровень {p['level']}, XP {p['xp']}.",kb)

@dp.callback_query(F.data=="pvp")
async def pvp(call: CallbackQuery):
    pending=await DB.pending_duels(call.from_user.id)
    rows=[]
    for d in pending:
        rows.append([(f"⚔️ Принять вызов от {d['challenger_id']}","duel_accept:"+str(d["id"])),( "❌ Отклонить","duel_decline:"+str(d["id"]))])
    rows.append([("🎯 Вызвать игрока по ID","duel_new")]); rows.append([("⬅️ Назад","home")])
    await render(call,"⚔️ <b>АРЕНА ДУЭЛЕЙ</b>\n\nПобедитель получает награду, проигравший теряет немного наличных.\nЧтобы вызвать игрока, нажми кнопку и отправь его Telegram ID.",keyboard(rows))

@dp.callback_query(F.data=="duel_new")
async def duel_new(call: CallbackQuery):
    await DB.set_state(call.from_user.id,"duel")
    await call.message.answer("Отправь Telegram ID игрока, которого хочешь вызвать на дуэль.")
    await call.answer()

@dp.callback_query(F.data.startswith("duel_accept:"))
async def duel_accept(call: CallbackQuery):
    did=int(call.data.split(":")[1])
    result=await DB.resolve_duel(did,call.from_user.id)
    if not result: await render(call,"Вызов уже недоступен или адресован не тебе."); return
    winner,loser,reward=result
    await render(call,f"⚔️ <b>ДУЭЛЬ ЗАВЕРШЕНА</b>\n\n🏆 Победитель: <code>{winner}</code>\n💀 Второй участник: <code>{loser}</code>\n💰 Награда победителю: {money(reward)}",home_kb())
    try: await call.bot.send_message(winner,f"🏆 Ты выиграл дуэль! Награда: {money(reward)}")
    except Exception: pass

@dp.callback_query(F.data.startswith("duel_decline:"))
async def duel_decline(call: CallbackQuery):
    await DB.decline_duel(int(call.data.split(":")[1]),call.from_user.id)
    await render(call,"Вызов отклонён.")

@dp.callback_query(F.data=="top")
async def top(call: CallbackQuery):
    rows=await DB.top()
    text="🏆 <b>ТОП БОГАТЕЙ BLACK CITY</b>\n\n"
    text+="\n".join(f"{i}. {esc(r['name'])} — {money(r['cash']+r['bank'])} · ур. {r['level']}" for i,r in enumerate(rows,1)) if rows else "Пока нет игроков."
    await render(call,text)

@dp.callback_query(F.data=="help")
async def help_page(call: CallbackQuery):
    await render(call,"ℹ️ <b>BLACK CITY RP — помощь</b>\n\nСоздай персонажа, выбери профессию и зарабатывай. Используй банк, чтобы хранить деньги. Покупай предметы, машины и бизнес. Ежедневные бонусы помогают быстрее развиваться. В дуэлях соревнуйся с другими игроками.\n\nКоманды:\n/start — открыть игру\n/id — узнать свой Telegram ID\n/admin — панель администратора")

@dp.callback_query()
async def unknown(call: CallbackQuery):
    await call.answer("Кнопка устарела. Нажми /start.",show_alert=True)

async def main():
    if not TOKEN: raise RuntimeError("BOT_TOKEN is missing. Set it in hosting environment variables.")
    await DB.connect()
    bot=Bot(TOKEN,default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    try: await dp.start_polling(bot)
    finally:
        await DB.close()
        await bot.session.close()

if __name__=="__main__":
    asyncio.run(main())
