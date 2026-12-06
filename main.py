import asyncio
import logging
import os
from datetime import datetime, timezone

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from dotenv import load_dotenv

from database import Database
from services import public_search, inspect_domain, inspect_url, safe_target

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip().isdigit()}
DB = Database(os.getenv("DB_PATH", "probe_x.sqlite3"))
dp = Dispatcher()
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("probe-x")

WELCOME = (
    "⚡ <b>PROBE X</b>\n"
    "<i>Публичная информация. Быстрые проверки.</i>\n\n"
    "Выбери инструмент ниже. Бот работает только с открытыми источниками "
    "и техническими данными сайтов."
)

def menu():
    kb = InlineKeyboardBuilder()
    buttons = [
        ("🔎 Поиск в открытых источниках", "search"),
        ("🌐 Проверить домен", "domain"),
        ("🔗 Проверить ссылку", "url"),
        ("📡 DNS-информация", "dns"),
        ("📰 RSS / новости", "news"),
        ("⭐ Избранное", "favorites"),
        ("🕘 История", "history"),
        ("👤 Мой профиль", "profile"),
        ("ℹ️ Помощь и правила", "help"),
    ]
    for label, data in buttons:
        kb.button(text=label, callback_data=data)
    kb.adjust(1)
    return kb.as_markup()

def back_menu():
    kb = InlineKeyboardBuilder()
    kb.button(text="⬅️ Главное меню", callback_data="home")
    return kb.as_markup()

def admin_menu():
    kb = InlineKeyboardBuilder()
    kb.button(text="📊 Статистика", callback_data="admin_stats")
    kb.button(text="⬅️ Меню", callback_data="home")
    kb.adjust(1)
    return kb.as_markup()

async def ask(message: Message, key: str, prompt: str):
    await DB.set_state(message.from_user.id, key)
    await message.answer(prompt, reply_markup=back_menu())

@dp.message(CommandStart())
async def start(message: Message):
    await DB.ensure_user(message.from_user.id, message.from_user.username or "")
    await DB.clear_state(message.from_user.id)
    await message.answer(WELCOME, reply_markup=menu())

@dp.message(Command("id"))
async def show_id(message: Message):
    await message.answer(f"Твой Telegram ID: <code>{message.from_user.id}</code>")

@dp.message(Command("admin"))
async def admin(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        await message.answer("⛔ Нет доступа.")
        return
    await message.answer("🛠 <b>Панель администратора</b>", reply_markup=admin_menu())

@dp.callback_query(F.data == "home")
async def home(call: CallbackQuery):
    await DB.clear_state(call.from_user.id)
    await call.message.edit_text(WELCOME, reply_markup=menu())
    await call.answer()

@dp.callback_query(F.data == "search")
async def search_start(call: CallbackQuery):
    await ask(call.message, "search", "🔎 Отправь поисковый запрос. Только общедоступные темы, организации, события и сайты.")
    await call.answer()

@dp.callback_query(F.data == "domain")
async def domain_start(call: CallbackQuery):
    await ask(call.message, "domain", "🌐 Введи домен, например: example.com")
    await call.answer()

@dp.callback_query(F.data == "url")
async def url_start(call: CallbackQuery):
    await ask(call.message, "url", "🔗 Отправь публичную ссылку для технической проверки.")
    await call.answer()

@dp.callback_query(F.data == "dns")
async def dns_start(call: CallbackQuery):
    await ask(call.message, "dns", "📡 Введи домен для DNS-проверки.")
    await call.answer()

@dp.callback_query(F.data == "news")
async def news_start(call: CallbackQuery):
    await ask(call.message, "news", "📰 Введи тему для поиска публичных новостей.")
    await call.answer()

@dp.callback_query(F.data == "help")
async def help_page(call: CallbackQuery):
    text = (
        "ℹ️ <b>Правила PROBE X</b>\n\n"
        "• Поиск выполняется по открытым веб-источникам.\n"
        "• Проверки домена и URL показывают технические сведения.\n"
        "• Не отправляй пароли, токены, документы или приватные данные.\n"
        "• Бот не ищет адреса проживания, телефоны частных лиц, "
        "закрытые аккаунты и не устанавливает личность человека.\n"
        "• Запрещены преследование, доксинг и массовые запросы.\n\n"
        "Результаты могут быть неполными — проверяй первоисточники."
    )
    await call.message.edit_text(text, reply_markup=back_menu())
    await call.answer()

@dp.callback_query(F.data == "profile")
async def profile(call: CallbackQuery):
    user = await DB.get_user(call.from_user.id)
    count = await DB.count_history(call.from_user.id)
    joined = user["created_at"] if user else "—"
    text = f"👤 <b>Профиль</b>\nID: <code>{call.from_user.id}</code>\nЗапросов: <b>{count}</b>\nС нами с: {joined}"
    await call.message.edit_text(text, reply_markup=back_menu())
    await call.answer()

@dp.callback_query(F.data == "history")
async def history(call: CallbackQuery):
    rows = await DB.history(call.from_user.id, 8)
    if not rows:
        text = "🕘 История пока пуста."
    else:
        text = "🕘 <b>Последние запросы</b>\n\n" + "\n".join(
            f"• <code>{r['kind']}</code>: {escape_html(r['query'][:90])}" for r in rows
        )
    await call.message.edit_text(text, reply_markup=back_menu())
    await call.answer()

@dp.callback_query(F.data == "favorites")
async def favorites(call: CallbackQuery):
    rows = await DB.favorites(call.from_user.id)
    if not rows:
        text = "⭐ Избранное пусто. Сохранять результаты можно будет из карточек."
    else:
        text = "⭐ <b>Избранное</b>\n\n" + "\n".join(f"• {escape_html(x['value'])}" for x in rows[:15])
    await call.message.edit_text(text, reply_markup=back_menu())
    await call.answer()

@dp.callback_query(F.data == "admin_stats")
async def admin_stats(call: CallbackQuery):
    if call.from_user.id not in ADMIN_IDS:
        await call.answer("Нет доступа", show_alert=True)
        return
    stats = await DB.stats()
    await call.message.edit_text(
        f"📊 <b>Статистика</b>\nПользователей: {stats['users']}\nЗапросов: {stats['requests']}",
        reply_markup=admin_menu()
    )
    await call.answer()

def escape_html(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

@dp.message()
async def handle_text(message: Message):
    state = await DB.get_state(message.from_user.id)
    if not state:
        await message.answer("Выбери действие в меню: /start", reply_markup=menu())
        return
    value = (message.text or "").strip()
    if not value:
        await message.answer("Отправь текстовый запрос.")
        return
    if len(value) > 250:
        await message.answer("Слишком длинный запрос. Максимум 250 символов.")
        return

    await DB.clear_state(message.from_user.id)
    await message.answer("⏳ Выполняю проверку…")
    try:
        if state == "search" or state == "news":
            results = await public_search(value)
            title = "📰 Публичные результаты" if state == "news" else "🔎 Результаты поиска"
            lines = [title, ""]
            for item in results[:6]:
                lines.append(f"• <b>{escape_html(item['title'][:180])}</b>\n{escape_html(item['url'])}\n{escape_html(item['snippet'][:260])}")
            output = "\n\n".join(lines) if results else "Ничего не найдено. Попробуй изменить запрос."
        elif state in ("domain", "dns"):
            output = await inspect_domain(value)
        elif state == "url":
            output = await inspect_url(value)
        else:
            output = "Неизвестная команда. Нажми /start."
        await DB.add_history(message.from_user.id, state, value)
        await message.answer(output[:3900], reply_markup=menu(), disable_web_page_preview=True)
    except ValueError as exc:
        await message.answer(f"⚠️ {escape_html(str(exc))}", reply_markup=menu())
    except Exception:
        log.exception("Request failed")
        await message.answer("⚠️ Не удалось выполнить запрос. Попробуй позже.", reply_markup=menu())

async def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is missing. Set it in hosting environment variables.")
    await DB.connect()
    bot = Bot(TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    try:
        await dp.start_polling(bot)
    finally:
        await DB.close()
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())
