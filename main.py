import asyncio
import sqlite3
import string
import random
from datetime import datetime, timedelta
from aiogram import Bot, Dispatcher, Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import CommandStart, Command
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup

CONFIG = {
    "TOKEN": "8515772142:AAFiqPMjan8xkjli5BCjln4xt7yyrazHQ2g",
    "SUPPORT": "@stuffiny",
    "REVIEWS": "@stuffiny",
    "COMMISSION": 0.03,
    "ADMIN_ID": 7380616001,
    "LOG_GROUP_ID": -1003729706394,
    "LOG_THREAD_ID": None,
    "DB_PATH": r"C:\Users\katao\Desktop\пррпр\bot.db",
    "PAYMENT_TIMEOUT": 900,
    "CHANNEL_ID": "@GiftGuarantor1",
}

bot = Bot(token=CONFIG["TOKEN"], default=DefaultBotProperties(parse_mode="HTML"))
dp = Dispatcher()
router = Router()
dp.include_router(router)

conn = sqlite3.connect(CONFIG["DB_PATH"])
conn.row_factory = sqlite3.Row
cur = conn.cursor()
cur.execute("CREATE TABLE IF NOT EXISTS users (user_id INTEGER PRIMARY KEY, language TEXT, username TEXT, ref_code TEXT, referred_by INTEGER, banned INTEGER DEFAULT 0, ban_until TEXT, is_admin INTEGER DEFAULT 0)")
cur.execute("CREATE TABLE IF NOT EXISTS wallets (id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, address TEXT, name TEXT)")
cur.execute("""CREATE TABLE IF NOT EXISTS deals (
    id TEXT PRIMARY KEY, seller_id INTEGER, buyer_id INTEGER, deal_type TEXT,
    description TEXT, currency TEXT, amount REAL, status TEXT DEFAULT 'active',
    wallet_address TEXT, paid INTEGER DEFAULT 0, seller_sent_to_support INTEGER DEFAULT 0,
    support_verified INTEGER DEFAULT 0, support_delivered INTEGER DEFAULT 0,
    buyer_received INTEGER DEFAULT 0,
    created_at TEXT, buyer_joined_at TEXT, paid_at TEXT, completed_at TEXT)""")
for col_name, col_type in [("paid", "INTEGER DEFAULT 0"), ("seller_sent_to_support", "INTEGER DEFAULT 0"),
    ("support_verified", "INTEGER DEFAULT 0"), ("support_delivered", "INTEGER DEFAULT 0"),
    ("buyer_received", "INTEGER DEFAULT 0"), ("created_at", "TEXT"), ("buyer_joined_at", "TEXT"),
    ("paid_at", "TEXT"), ("completed_at", "TEXT"), ("seller_confirmed", "INTEGER DEFAULT 0"),
    ("admin_approved", "INTEGER DEFAULT 0")]:
    try:
        cur.execute(f"ALTER TABLE deals ADD COLUMN {col_name} {col_type}")
    except:
        pass
for col_name, col_type in [("ref_code", "TEXT"), ("referred_by", "INTEGER"),
    ("banned", "INTEGER DEFAULT 0"), ("ban_until", "TEXT"), ("is_admin", "INTEGER DEFAULT 0")]:
    try:
        cur.execute(f"ALTER TABLE users ADD COLUMN {col_name} {col_type}")
    except:
        pass
conn.commit()

BOT_USERNAME = None
payment_timers = {}


class WS(StatesGroup):
    addr = State()
    name = State()
    edit = State()


class DS(StatesGroup):
    desc = State()
    curr = State()
    amt = State()


class AW(StatesGroup):
    addr = State()


class AdminMsg(StatesGroup):
    text = State()


class AdminBroadcast(StatesGroup):
    text = State()


class AdminBanTime(StatesGroup):
    duration = State()


def gid():
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=10))


def grc():
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))


def gl(uid):
    cur.execute("SELECT language FROM users WHERE user_id=?", (uid,))
    r = cur.fetchone()
    return r["language"] if r and r["language"] in ("ru", "en") else None


def gdc(uid):
    cur.execute("SELECT COUNT(*) as c FROM deals WHERE (seller_id=? OR buyer_id=?) AND status='completed'", (uid, uid))
    return cur.fetchone()["c"]


def gun(uid):
    cur.execute("SELECT username FROM users WHERE user_id=?", (uid,))
    r = cur.fetchone()
    return r["username"] if r and r["username"] else "None"


def gref(uid):
    cur.execute("SELECT ref_code FROM users WHERE user_id=?", (uid,))
    r = cur.fetchone()
    if r and r["ref_code"]:
        return r["ref_code"]
    rc = grc()
    cur.execute("UPDATE users SET ref_code=? WHERE user_id=?", (rc, uid))
    conn.commit()
    return rc


def grefcount(uid):
    cur.execute("SELECT COUNT(*) as c FROM users WHERE referred_by=?", (uid,))
    return cur.fetchone()["c"]


def su(uid, un):
    cur.execute("INSERT OR IGNORE INTO users (user_id, username) VALUES (?,?)", (uid, un or ""))
    cur.execute("UPDATE users SET username=? WHERE user_id=?", (un or "", uid))
    conn.commit()


def ia(uid):
    if uid == CONFIG["ADMIN_ID"]:
        return True
    cur.execute("SELECT is_admin FROM users WHERE user_id=?", (uid,))
    r = cur.fetchone()
    return r and r["is_admin"] == 1


def is_banned(uid):
    cur.execute("SELECT banned, ban_until FROM users WHERE user_id=?", (uid,))
    r = cur.fetchone()
    if not r or not r["banned"]:
        return False
    if r["ban_until"]:
        try:
            ban_end = datetime.strptime(r["ban_until"], "%Y-%m-%d %H:%M:%S")
            if datetime.now() > ban_end:
                cur.execute("UPDATE users SET banned=0, ban_until=NULL WHERE user_id=?", (uid,))
                conn.commit()
                return False
        except:
            pass
    return True


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def support_url():
    return f"https://t.me/{CONFIG['SUPPORT'].replace('@', '')}"


def status_ru(s):
    m = {
        "active": "🟢 Активна", "waiting_payment": "⏳ Ожидание оплаты", "paid": "💰 Оплачена",
        "support_checking": "🔍 Саппорт проверяет", "support_delivering": "🚚 Саппорт доставляет",
        "buyer_confirming": "📬 Покупатель подтверждает", "completed": "✅ Завершена",
        "cancelled": "❌ Отменена", "dispute": "🚨 Спор", "refunded": "💸 Возврат", "expired": "⏰ Истекла",
    }
    return m.get(s, s)


def status_en(s):
    m = {
        "active": "🟢 Active", "waiting_payment": "⏳ Waiting payment", "paid": "💰 Paid",
        "support_checking": "🔍 Support checking", "support_delivering": "🚚 Support delivering",
        "buyer_confirming": "📬 Buyer confirming", "completed": "✅ Completed",
        "cancelled": "❌ Cancelled", "dispute": "🚨 Dispute", "refunded": "💸 Refunded", "expired": "⏰ Expired",
    }
    return m.get(s, s)


def deal_progress(d):
    steps = [("💰", "Оплата покупателем", d["paid"]), ("📦", "Товар передан саппорту", d["seller_sent_to_support"]),
        ("🔍", "Саппорт проверил", d["support_verified"]), ("🚚", "Саппорт доставил", d["support_delivered"]),
        ("📬", "Покупатель подтвердил", d["buyer_received"])]
    return "\n".join([f"{e} {n}: {'✅' if v else '❌'}" for e, n, v in steps])


def deal_progress_en(d):
    steps = [("💰", "Buyer paid", d["paid"]), ("📦", "Sent to support", d["seller_sent_to_support"]),
        ("🔍", "Support verified", d["support_verified"]), ("🚚", "Support delivered", d["support_delivered"]),
        ("📬", "Buyer confirmed", d["buyer_received"])]
    return "\n".join([f"{e} {n}: {'✅' if v else '❌'}" for e, n, v in steps])


def get_stats():
    def cnt(q, *a):
        cur.execute(q, a)
        return cur.fetchone()["c"]
    s = {}
    s["total_users"] = cnt("SELECT COUNT(*) as c FROM users")
    s["banned_users"] = cnt("SELECT COUNT(*) as c FROM users WHERE banned=1")
    s["admin_users"] = cnt("SELECT COUNT(*) as c FROM users WHERE is_admin=1")
    s["total_wallets"] = cnt("SELECT COUNT(*) as c FROM wallets")
    s["total_deals"] = cnt("SELECT COUNT(*) as c FROM deals")
    for st in ["active", "waiting_payment", "paid", "support_checking", "support_delivering", "buyer_confirming", "completed", "dispute", "cancelled", "expired", "refunded"]:
        s[st] = cnt("SELECT COUNT(*) as c FROM deals WHERE status=?", st)
    cur.execute("SELECT SUM(amount) as s FROM deals WHERE status='completed'")
    r = cur.fetchone()
    s["total_sum"] = round(r["s"], 2) if r["s"] else 0
    return s


async def post_completed_deal(deal_id, description, amount, currency):
    try:
        await bot.send_message(chat_id=CONFIG["CHANNEL_ID"],
            text=f"<b>Сделка #{deal_id}</b>\n\n<b>Описание:</b> <code>{description}</code>\n\n<b>Сумма:</b> <code>{amount} {currency}</code>\n\n@GiftGuarantRoBot")
    except Exception as e:
        print(f"[CHANNEL ERR] {e}")


async def lg(t, uid=None, un=None):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    txt = f"🔄 {now}\n👤 {uid} (@{un or gun(uid)}) {t}" if uid else f"🔄 {now}\n{t}"
    print(f"[LOG] {txt}")
    try:
        kw = {"chat_id": CONFIG["LOG_GROUP_ID"], "text": txt}
        if CONFIG["LOG_THREAD_ID"]:
            kw["message_thread_id"] = CONFIG["LOG_THREAD_ID"]
        await bot.send_message(**kw)
    except Exception as e:
        print(f"[LOG ERR] {e}")


def R(lang):
    return lang == "ru"


def mb(lang):
    return "📋 В меню" if R(lang) else "📋 Menu"


def mkb(lang):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=mb(lang), callback_data="menu")]])


async def check_ban(obj):
    uid = obj.from_user.id
    if not is_banned(uid):
        return False
    cur.execute("SELECT ban_until FROM users WHERE user_id=?", (uid,))
    r = cur.fetchone()
    bt = f"\n\n⏰ До: {r['ban_until']}" if r and r["ban_until"] else "\n\n⛔ Навсегда"
    if isinstance(obj, Message):
        await obj.answer(f"<b>🚫 Вы заблокированы!{bt}</b>\n\n<b>Свяжитесь с {CONFIG['SUPPORT']}</b>")
    else:
        await obj.answer("🚫 Вы заблокированы!", show_alert=True)
    return True


async def cancel_deal_timeout(did):
    await asyncio.sleep(CONFIG["PAYMENT_TIMEOUT"])
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d:
        return
    if d["status"] == "waiting_payment" and not d["paid"]:
        cur.execute("UPDATE deals SET status='expired' WHERE id=?", (did,))
        conn.commit()
        for uid in [d["seller_id"], d["buyer_id"]]:
            if uid:
                ul = gl(uid) or "en"
                try:
                    if R(ul):
                        await bot.send_message(uid, f"<b>⏰ Время оплаты по <code>{did}</code> истекло!</b>\n\n<blockquote><b>Сделка отменена.</b></blockquote>", reply_markup=mkb(ul))
                    else:
                        await bot.send_message(uid, f"<b>⏰ Payment time for <code>{did}</code> expired!</b>\n\n<blockquote><b>Deal cancelled.</b></blockquote>", reply_markup=mkb(ul))
                except:
                    pass
        await lg(f"⏰ истекла {did}")
    if did in payment_timers:
        del payment_timers[did]


async def smenu(tgt, lang, edit=False):
    if R(lang):
        t = ("<b>👋 Добро пожаловать!\n\n💼 Надёжный сервис для безопасных сделок!\n✨ Быстро и без хлопот!</b>\n\n"
             f"<blockquote>🔹 Комиссия: {int(CONFIG['COMMISSION'] * 100)}%\n🔹 Поддержка: {CONFIG['SUPPORT']}\n🔹 Отзывы: {CONFIG['REVIEWS']}</blockquote>\n\n"
             "<b>💌 Сделки под защитой!</b>")
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="👛 Мой кошелёк", callback_data="wallet")],
            [InlineKeyboardButton(text="📝 Создать сделку", callback_data="create_deal")],
            [InlineKeyboardButton(text="📂 Мои сделки", callback_data="my_deals"), InlineKeyboardButton(text="⚙️ Настройки", callback_data="settings")]])
    else:
        t = ("<b>👋 Welcome!\n\n💼 Reliable escrow service!\n✨ Fast and hassle-free!</b>\n\n"
             f"<blockquote>🔹 Fee: {int(CONFIG['COMMISSION'] * 100)}%\n🔹 Support: {CONFIG['SUPPORT']}\n🔹 Reviews: {CONFIG['REVIEWS']}</blockquote>\n\n"
             "<b>💌 Deals protected!</b>")
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="👛 My wallet", callback_data="wallet")],
            [InlineKeyboardButton(text="📝 Create deal", callback_data="create_deal")],
            [InlineKeyboardButton(text="📂 My deals", callback_data="my_deals"), InlineKeyboardButton(text="⚙️ Settings", callback_data="settings")]])
    if edit and isinstance(tgt, CallbackQuery):
        await tgt.message.edit_text(t, reply_markup=kb)
    elif isinstance(tgt, Message):
        await tgt.answer(t, reply_markup=kb)
    else:
        await tgt.message.edit_text(t, reply_markup=kb)


async def send_user_profile(target, uid):
    cur.execute("SELECT * FROM users WHERE user_id=?", (uid,))
    u = cur.fetchone()
    if not u:
        return
    cur.execute("SELECT id,address,name FROM wallets WHERE user_id=?", (uid,))
    ws = cur.fetchall()
    dc = gdc(uid)
    rc = grefcount(uid)
    if u["banned"]:
        ban_st = f"🚫 До: {u['ban_until']}" if u["ban_until"] else "🚫 Навсегда"
    else:
        ban_st = "✅ Активен"
    admin_st = "👑 Админ" if u["is_admin"] else "👤 Юзер"
    t = (f"<b>👤 <code>{uid}</code> @{u['username'] or '—'}</b>\n"
         f"<b>🌐 {u['language'] or '—'} | {ban_st} | {admin_st}</b>\n"
         f"<b>🤝 Сделок: {dc} | 👥 Рефов: {rc}</b>\n\n<b>👛:</b>\n")
    for w in ws:
        t += f"• {w['name'] or '—'}: <code>{w['address']}</code>\n"
    if not ws:
        t += "— нет —\n"
    btns = []
    if u["banned"]:
        btns.append([InlineKeyboardButton(text="✅ Разбанить", callback_data=f"adunban_{uid}")])
    else:
        btns.append([InlineKeyboardButton(text="🚫 Бан навсегда", callback_data=f"adban_{uid}")])
        btns.append([InlineKeyboardButton(text="⏰ Бан на время", callback_data=f"adbantime_{uid}")])
    if u["is_admin"]:
        btns.append([InlineKeyboardButton(text="👤 Снять админку", callback_data=f"adrmadmin_{uid}")])
    else:
        btns.append([InlineKeyboardButton(text="👑 Выдать админку", callback_data=f"admakeadmin_{uid}")])
    btns.append([InlineKeyboardButton(text="✉️ Написать", callback_data=f"adsendmsg_{uid}")])
    for w in ws:
        btns.append([InlineKeyboardButton(text=f"✏️ {w['name'] or w['address'][:15]}", callback_data=f"adew_{w['id']}"),
            InlineKeyboardButton(text="🗑", callback_data=f"addw_{w['id']}_{uid}")])
    cur.execute("SELECT id,status,amount,currency FROM deals WHERE seller_id=? OR buyer_id=? ORDER BY rowid DESC LIMIT 5", (uid, uid))
    for d in cur.fetchall():
        btns.append([InlineKeyboardButton(text=f"💼 {d['id']} | {d['amount']}{d['currency']} | {status_ru(d['status'])}", callback_data=f"add_{d['id']}")])
    btns.append([InlineKeyboardButton(text="🔙 Назад", callback_data="adu_0")])
    kb = InlineKeyboardMarkup(inline_keyboard=btns)
    if isinstance(target, Message):
        await target.answer(t, reply_markup=kb)
    elif isinstance(target, CallbackQuery):
        await target.message.edit_text(t, reply_markup=kb)


@router.message(Command("r"))
async def cmd_r(message: Message):
    if not ia(message.from_user.id):
        return
    args = message.text.split()
    if len(args) > 1:
        await message.answer(args[1])
    else:
        cur.execute("SELECT COUNT(*) as c FROM users")
        total = cur.fetchone()["c"]
        await message.answer(str(total))


@router.message(Command("admin"))
async def cmd_admin(message: Message):
    if not ia(message.from_user.id):
        return
    s = get_stats()
    t = (f"<b>🔧 Админ-панель</b>\n\n"
         f"<b>📊 Статистика:</b>\n"
         f"👥 Пользователей: <b>{s['total_users']}</b>\n"
         f"🚫 Забанено: <b>{s['banned_users']}</b>\n"
         f"👑 Админов: <b>{s['admin_users'] + 1}</b>\n"
         f"👛 Кошельков: <b>{s['total_wallets']}</b>\n\n"
         f"<b>💼 Сделки ({s['total_deals']}):</b>\n"
         f"🟢 Активные: <b>{s['active']}</b>\n"
         f"⏳ Ожидание: <b>{s['waiting_payment']}</b>\n"
         f"💰 Оплаченные: <b>{s['paid']}</b>\n"
         f"🔍 Проверка: <b>{s['support_checking']}</b>\n"
         f"🚚 Доставка: <b>{s['support_delivering']}</b>\n"
         f"📬 Подтверждение: <b>{s['buyer_confirming']}</b>\n"
         f"✅ Завершённые: <b>{s['completed']}</b>\n"
         f"🚨 Споры: <b>{s['dispute']}</b>\n"
         f"❌ Отменённые: <b>{s['cancelled']}</b>\n"
         f"⏰ Истекшие: <b>{s['expired']}</b>\n"
         f"💸 Возвраты: <b>{s['refunded']}</b>\n\n"
         f"💰 Сумма: <b>{s['total_sum']}</b>")
    await message.answer(t, reply_markup=adm_kb())


def adm_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Статистика", callback_data="adstats")],
        [InlineKeyboardButton(text="🟢 Активные", callback_data="ad_active"), InlineKeyboardButton(text="⏳ Ожидание", callback_data="ad_waiting_payment")],
        [InlineKeyboardButton(text="💰 Оплаченные", callback_data="ad_paid"), InlineKeyboardButton(text="🔍 Проверка", callback_data="ad_support_checking")],
        [InlineKeyboardButton(text="🚚 Доставка", callback_data="ad_support_delivering"), InlineKeyboardButton(text="📬 Подтв.", callback_data="ad_buyer_confirming")],
        [InlineKeyboardButton(text="✅ Завершённые", callback_data="ad_completed"), InlineKeyboardButton(text="🚨 Споры", callback_data="ad_dispute")],
        [InlineKeyboardButton(text="❌ Отменённые", callback_data="ad_cancelled"), InlineKeyboardButton(text="📂 Все", callback_data="ad_all")],
        [InlineKeyboardButton(text="👥 Пользователи", callback_data="adu_0")],
        [InlineKeyboardButton(text="👛 Кошельки", callback_data="adw_0")],
        [InlineKeyboardButton(text="📢 Рассылка", callback_data="adbroadcast")],
        [InlineKeyboardButton(text="🔍 Найти", callback_data="adsearch")]])


@router.callback_query(F.data == "adstats")
async def adstats_cb(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    s = get_stats()
    t = (f"<b>📊 Статистика</b>\n\n"
         f"👥 {s['total_users']} | 🚫 {s['banned_users']} | 👑 {s['admin_users'] + 1} | 👛 {s['total_wallets']}\n\n"
         f"<b>💼 Сделки ({s['total_deals']}):</b>\n"
         f"🟢{s['active']} ⏳{s['waiting_payment']} 💰{s['paid']} 🔍{s['support_checking']}\n"
         f"🚚{s['support_delivering']} 📬{s['buyer_confirming']} ✅{s['completed']} 🚨{s['dispute']}\n"
         f"❌{s['cancelled']} ⏰{s['expired']} 💸{s['refunded']}\n\n💰 Сумма: <b>{s['total_sum']}</b>")
    await callback.message.edit_text(t, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙", callback_data="adm")]]))
    await callback.answer()


@router.callback_query(F.data == "adm")
async def adm_cb(callback: CallbackQuery, state: FSMContext):
    if not ia(callback.from_user.id):
        return await callback.answer()
    await state.clear()
    s = get_stats()
    t = f"<b>🔧 Админ-панель</b>\n\n👥 <b>{s['total_users']}</b> | 💼 <b>{s['total_deals']}</b> | ✅ <b>{s['completed']}</b> | 🚨 <b>{s['dispute']}</b> | 💰 <b>{s['total_sum']}</b>"
    await callback.message.edit_text(t, reply_markup=adm_kb())
    await callback.answer()


@router.callback_query(F.data == "adsearch")
async def adsearch_cb(callback: CallbackQuery, state: FSMContext):
    if not ia(callback.from_user.id):
        return await callback.answer()
    await callback.message.edit_text("<b>🔍 Введите ID или @username:</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙", callback_data="adm")]]))
    await state.set_state(AdminMsg.text)
    await state.update_data(action="search")
    await callback.answer()


@router.callback_query(F.data == "adbroadcast")
async def adbroadcast_cb(callback: CallbackQuery, state: FSMContext):
    if not ia(callback.from_user.id):
        return await callback.answer()
    cur.execute("SELECT COUNT(*) as c FROM users")
    total = cur.fetchone()["c"]
    await callback.message.edit_text(f"<b>📢 Рассылка ({total})</b>\n\n<b>Введите текст:</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙 Отмена", callback_data="adm")]]))
    await state.set_state(AdminBroadcast.text)
    await callback.answer()


@router.message(AdminBroadcast.text)
async def adbroadcast_send(message: Message, state: FSMContext):
    if not ia(message.from_user.id):
        return await state.clear()
    text = message.text.strip()
    await state.clear()
    cur.execute("SELECT user_id FROM users WHERE banned=0")
    users = cur.fetchall()
    sent = 0
    failed = 0
    status_msg = await message.answer(f"<b>📢 0/{len(users)}</b>")
    for i, u in enumerate(users):
        try:
            await bot.send_message(u["user_id"], text)
            sent += 1
        except:
            failed += 1
        if (i + 1) % 20 == 0:
            try:
                await status_msg.edit_text(f"<b>📢 {i + 1}/{len(users)}</b>")
            except:
                pass
        await asyncio.sleep(0.05)
    await status_msg.edit_text(f"<b>✅ Рассылка!</b>\n📨 {sent} | ❌ {failed} | 👥 {len(users)}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙", callback_data="adm")]]))
    await lg(f"📢 Рассылка: {sent}/{len(users)}", message.from_user.id)


@router.message(AdminMsg.text)
async def adminmsg_handler(message: Message, state: FSMContext):
    if not ia(message.from_user.id):
        return await state.clear()
    d = await state.get_data()
    action = d.get("action", "")
    await state.clear()
    if action == "search":
        query = message.text.strip()
        uid = None
        if query.isdigit():
            uid = int(query)
        elif query.startswith("@"):
            cur.execute("SELECT user_id FROM users WHERE username=?", (query[1:],))
            r = cur.fetchone()
            if r:
                uid = r["user_id"]
        if uid:
            cur.execute("SELECT * FROM users WHERE user_id=?", (uid,))
            if cur.fetchone():
                await send_user_profile(message, uid)
                return
        await message.answer("<b>❌ Не найден!</b>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔍 Ещё", callback_data="adsearch")],[InlineKeyboardButton(text="🔙", callback_data="adm")]]))
    elif action == "send_msg":
        target_uid = d.get("target_uid")
        if target_uid:
            try:
                await bot.send_message(target_uid, message.text.strip())
                await message.answer(f"<b>✅ Отправлено {target_uid}!</b>",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙", callback_data=f"adui_{target_uid}")]]))
            except Exception as e:
                await message.answer(f"<b>❌ {e}</b>",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙", callback_data=f"adui_{target_uid}")]]))


@router.message(AdminBanTime.duration)
async def adminbantime_handler(message: Message, state: FSMContext):
    if not ia(message.from_user.id):
        return await state.clear()
    d = await state.get_data()
    target_uid = d.get("target_uid")
    await state.clear()
    if not target_uid:
        return
    text = message.text.strip().lower()
    ban_until = None
    label = ""
    try:
        if text.endswith("h") or text.endswith("ч"):
            h = int(text[:-1])
            ban_until = (datetime.now() + timedelta(hours=h)).strftime("%Y-%m-%d %H:%M:%S")
            label = f"{h} ч."
        elif text.endswith("d") or text.endswith("д"):
            d2 = int(text[:-1])
            ban_until = (datetime.now() + timedelta(days=d2)).strftime("%Y-%m-%d %H:%M:%S")
            label = f"{d2} дн."
        elif text.endswith("m") or text.endswith("м"):
            m = int(text[:-1])
            ban_until = (datetime.now() + timedelta(minutes=m)).strftime("%Y-%m-%d %H:%M:%S")
            label = f"{m} мин."
        elif text == "0" or text == "навсегда" or text == "perm":
            ban_until = None
            label = "навсегда"
        else:
            h = int(text)
            ban_until = (datetime.now() + timedelta(hours=h)).strftime("%Y-%m-%d %H:%M:%S")
            label = f"{h} ч."
    except:
        return await message.answer("<b>⚠️ Формат: 1h, 24h, 7d, 30m, 0</b>")
    cur.execute("UPDATE users SET banned=1, ban_until=? WHERE user_id=?", (ban_until, target_uid))
    conn.commit()
    try:
        ban_msg = f"<b>🚫 Вы заблокированы!</b>\n<b>⏰ {label}</b>" if ban_until else "<b>🚫 Заблокированы навсегда!</b>"
        await bot.send_message(target_uid, f"{ban_msg}\n\n<b>{CONFIG['SUPPORT']}</b>")
    except:
        pass
    await message.answer(f"<b>✅ {target_uid} забанен на {label}!</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙", callback_data=f"adui_{target_uid}")]]))
    await lg(f"🚫 Забанил {target_uid} на {label}", message.from_user.id)


@router.callback_query(F.data.startswith("adban_"))
async def adban_cb(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    uid = int(callback.data[6:])
    if uid == CONFIG["ADMIN_ID"]:
        return await callback.answer("❌ Нельзя!", show_alert=True)
    cur.execute("UPDATE users SET banned=1, ban_until=NULL WHERE user_id=?", (uid,))
    conn.commit()
    try:
        await bot.send_message(uid, f"<b>🚫 Заблокированы навсегда!</b>\n\n<b>{CONFIG['SUPPORT']}</b>")
    except:
        pass
    await lg(f"🚫 Бан навсегда {uid}", callback.from_user.id)
    await callback.answer("🚫 Забанен")
    await send_user_profile(callback, uid)


@router.callback_query(F.data.startswith("adbantime_"))
async def adbantime_cb(callback: CallbackQuery, state: FSMContext):
    if not ia(callback.from_user.id):
        return await callback.answer()
    uid = int(callback.data[10:])
    if uid == CONFIG["ADMIN_ID"]:
        return await callback.answer("❌ Нельзя!", show_alert=True)
    await state.set_state(AdminBanTime.duration)
    await state.update_data(target_uid=uid)
    await callback.message.edit_text(
        f"<b>⏰ Бан <code>{uid}</code> на сколько?</b>\n\n<code>30m</code> <code>1h</code> <code>24h</code> <code>7d</code> <code>0</code>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙", callback_data=f"adui_{uid}")]]))
    await callback.answer()


@router.callback_query(F.data.startswith("adunban_"))
async def adunban_cb(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    uid = int(callback.data[8:])
    cur.execute("UPDATE users SET banned=0, ban_until=NULL WHERE user_id=?", (uid,))
    conn.commit()
    try:
        await bot.send_message(uid, "<b>✅ Разблокированы!</b>")
    except:
        pass
    await lg(f"✅ Разбан {uid}", callback.from_user.id)
    await callback.answer("✅ Разбанен")
    await send_user_profile(callback, uid)


@router.callback_query(F.data.startswith("admakeadmin_"))
async def admakeadmin_cb(callback: CallbackQuery):
    if callback.from_user.id != CONFIG["ADMIN_ID"]:
        return await callback.answer("❌ Только главный!", show_alert=True)
    uid = int(callback.data[12:])
    cur.execute("UPDATE users SET is_admin=1 WHERE user_id=?", (uid,))
    conn.commit()
    try:
        await bot.send_message(uid, "<b>👑 Вам выдана админка! /admin</b>")
    except:
        pass
    await lg(f"👑 Админка {uid}", callback.from_user.id)
    await callback.answer("👑")
    await send_user_profile(callback, uid)


@router.callback_query(F.data.startswith("adrmadmin_"))
async def adrmadmin_cb(callback: CallbackQuery):
    if callback.from_user.id != CONFIG["ADMIN_ID"]:
        return await callback.answer("❌ Только главный!", show_alert=True)
    uid = int(callback.data[10:])
    cur.execute("UPDATE users SET is_admin=0 WHERE user_id=?", (uid,))
    conn.commit()
    try:
        await bot.send_message(uid, "<b>👤 Админка снята.</b>")
    except:
        pass
    await lg(f"👤 Снял админку {uid}", callback.from_user.id)
    await callback.answer("👤")
    await send_user_profile(callback, uid)


@router.callback_query(F.data.startswith("adsendmsg_"))
async def adsendmsg_cb(callback: CallbackQuery, state: FSMContext):
    if not ia(callback.from_user.id):
        return await callback.answer()
    uid = int(callback.data[10:])
    await state.set_state(AdminMsg.text)
    await state.update_data(action="send_msg", target_uid=uid)
    await callback.message.edit_text(f"<b>✉️ Сообщение для <code>{uid}</code>:</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙", callback_data=f"adui_{uid}")]]))
    await callback.answer()


@router.callback_query(F.data.startswith("ad_"))
async def ad_deals(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    st = callback.data[3:]
    if st == "all":
        cur.execute("SELECT id,deal_type,amount,currency,status FROM deals ORDER BY rowid DESC LIMIT 30")
    else:
        cur.execute("SELECT id,deal_type,amount,currency,status FROM deals WHERE status=? ORDER BY rowid DESC LIMIT 30", (st,))
    ds = cur.fetchall()
    title = status_ru(st) if st != "all" else "📂 Все"
    btns = []
    for d in ds:
        ic = {"gifts": "🎁", "channel": "📢", "accounts": "👤"}.get(d["deal_type"], "💼")
        btns.append([InlineKeyboardButton(text=f"{ic} {d['id']} | {d['amount']}{d['currency']} | {status_ru(d['status'])}", callback_data=f"add_{d['id']}")])
    if not ds:
        btns.append([InlineKeyboardButton(text="🚫 Пусто", callback_data="adm")])
    btns.append([InlineKeyboardButton(text="🔙", callback_data="adm")])
    await callback.message.edit_text(f"<b>{title}</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))
    await callback.answer()


@router.callback_query(F.data.startswith("add_"))
async def ad_deal_info(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    did = callback.data[4:]
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d:
        return await callback.answer("❌")
    dt = {"gifts": "🎁 Подарки", "channel": "📢 Канал", "accounts": "👤 Аккаунты"}.get(d["deal_type"], d["deal_type"])
    ta = round(d["amount"] * (1 + CONFIG["COMMISSION"]), 2)
    pr = deal_progress(d)
    t = (f"<b>💼 <code>{did}</code> | {dt}</b>\n"
         f"<b>📝 <code>{d['description']}</code></b>\n"
         f"<b>💰 {d['amount']} {d['currency']} ({ta})</b>\n"
         f"<b>📊 {status_ru(d['status'])}</b>\n\n"
         f"<b>👤 {d['seller_id']} @{gun(d['seller_id'])}</b>\n"
         f"<b>🛒 {d['buyer_id'] or '—'}</b>\n"
         f"<b>👛 <code>{d['wallet_address'] or '—'}</code></b>\n\n{pr}")
    btns = []
    if d["status"] == "waiting_payment" and not d["paid"]:
        btns.append([InlineKeyboardButton(text="✅ Подтвердить оплату", callback_data=f"adconfpay_{did}")])
        btns.append([InlineKeyboardButton(text="❌ Отклонить оплату", callback_data=f"adrejpay_{did}")])
    if d["status"] == "paid" and not d["seller_sent_to_support"]:
        btns.append([InlineKeyboardButton(text="📦 Напомнить", callback_data=f"adremind_{did}")])
    if d["status"] == "support_checking" and not d["support_verified"]:
        btns.append([InlineKeyboardButton(text="✅ Проверен", callback_data=f"adverify_{did}")])
        btns.append([InlineKeyboardButton(text="❌ Отклонить", callback_data=f"adrejectg_{did}")])
    if d["status"] == "support_delivering" and not d["support_delivered"]:
        btns.append([InlineKeyboardButton(text="🚚 Доставлено", callback_data=f"addeliver_{did}")])
    if d["status"] not in ("completed", "cancelled", "refunded", "expired"):
        btns.append([InlineKeyboardButton(text="🚨 Спор", callback_data=f"adfdispute_{did}"), InlineKeyboardButton(text="❌ Отмена", callback_data=f"adfcancel_{did}")])
    btns.append([InlineKeyboardButton(text="✏️ Кошелёк", callback_data=f"adcw_{did}"), InlineKeyboardButton(text="💰 Фейк", callback_data=f"adfake_{did}")])
    btns.append([InlineKeyboardButton(text=f"👤 {d['seller_id']}", callback_data=f"adui_{d['seller_id']}")])
    if d["buyer_id"]:
        btns.append([InlineKeyboardButton(text=f"🛒 {d['buyer_id']}", callback_data=f"adui_{d['buyer_id']}")])
    btns.append([InlineKeyboardButton(text="🔙", callback_data="ad_all")])
    await callback.message.edit_text(t, reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))
    await callback.answer()


@router.callback_query(F.data.startswith("adconfpay_"))
async def ad_confirm_payment(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    did = callback.data[10:]
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d or d["paid"]:
        return await callback.answer("⚠️")
    cur.execute("UPDATE deals SET paid=1, status='paid', paid_at=? WHERE id=?", (now_str(), did))
    conn.commit()
    if did in payment_timers:
        payment_timers[did].cancel()
        del payment_timers[did]
    ta = round(d["amount"] * (1 + CONFIG["COMMISSION"]), 2)
    sl = gl(d["seller_id"]) or "en"
    try:
        txt = f"<b>✅ Оплата <code>{did}</code> подтверждена!</b>\n<b>💰 {ta} {d['currency']}</b>\n\n<blockquote><b>📦 Передайте товар {CONFIG['SUPPORT']}.</b></blockquote>" if R(sl) else f"<b>✅ Payment <code>{did}</code> confirmed!</b>\n<b>💰 {ta} {d['currency']}</b>\n\n<blockquote><b>📦 Send goods to {CONFIG['SUPPORT']}.</b></blockquote>"
        await bot.send_message(d["seller_id"], txt,
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📦 Передан" if R(sl) else "📦 Sent", callback_data=f"ss_{did}")],[InlineKeyboardButton(text="🆘", url=support_url())],[InlineKeyboardButton(text=mb(sl), callback_data="menu")]]))
    except:
        pass
    if d["buyer_id"]:
        bl = gl(d["buyer_id"]) or "en"
        try:
            txt = f"<b>✅ Оплата <code>{did}</code> OK!</b>\n\n<blockquote><b>⏳ Ожидайте.</b></blockquote>" if R(bl) else f"<b>✅ Payment <code>{did}</code> OK!</b>\n\n<blockquote><b>⏳ Wait.</b></blockquote>"
            await bot.send_message(d["buyer_id"], txt, reply_markup=mkb(bl))
        except:
            pass
    await lg(f"✅ Оплата {did}", callback.from_user.id)
    await callback.answer("✅")
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    await ad_deal_info_refresh(callback, did)


async def ad_deal_info_refresh(callback, did):
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d:
        return
    dt = {"gifts": "🎁 Подарки", "channel": "📢 Канал", "accounts": "👤 Аккаунты"}.get(d["deal_type"], d["deal_type"])
    ta = round(d["amount"] * (1 + CONFIG["COMMISSION"]), 2)
    pr = deal_progress(d)
    t = (f"<b>💼 <code>{did}</code> | {dt}</b>\n<b>📝 <code>{d['description']}</code></b>\n"
         f"<b>💰 {d['amount']} {d['currency']} ({ta})</b>\n<b>📊 {status_ru(d['status'])}</b>\n\n"
         f"<b>👤 {d['seller_id']} @{gun(d['seller_id'])}</b>\n<b>🛒 {d['buyer_id'] or '—'}</b>\n"
         f"<b>👛 <code>{d['wallet_address'] or '—'}</code></b>\n\n{pr}")
    btns = []
    if d["status"] == "waiting_payment" and not d["paid"]:
        btns.append([InlineKeyboardButton(text="✅ Подтвердить", callback_data=f"adconfpay_{did}")])
        btns.append([InlineKeyboardButton(text="❌ Отклонить", callback_data=f"adrejpay_{did}")])
    if d["status"] == "paid" and not d["seller_sent_to_support"]:
        btns.append([InlineKeyboardButton(text="📦 Напомнить", callback_data=f"adremind_{did}")])
    if d["status"] == "support_checking" and not d["support_verified"]:
        btns.append([InlineKeyboardButton(text="✅ Проверен", callback_data=f"adverify_{did}")])
        btns.append([InlineKeyboardButton(text="❌ Отклонить", callback_data=f"adrejectg_{did}")])
    if d["status"] == "support_delivering" and not d["support_delivered"]:
        btns.append([InlineKeyboardButton(text="🚚 Доставлено", callback_data=f"addeliver_{did}")])
    if d["status"] not in ("completed", "cancelled", "refunded", "expired"):
        btns.append([InlineKeyboardButton(text="🚨 Спор", callback_data=f"adfdispute_{did}"), InlineKeyboardButton(text="❌ Отмена", callback_data=f"adfcancel_{did}")])
    btns.append([InlineKeyboardButton(text="✏️ Кошелёк", callback_data=f"adcw_{did}"), InlineKeyboardButton(text="💰 Фейк", callback_data=f"adfake_{did}")])
    btns.append([InlineKeyboardButton(text="🔙", callback_data="ad_all")])
    await callback.message.edit_text(t, reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))


@router.callback_query(F.data.startswith("adrejpay_"))
async def ad_reject_payment(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    did = callback.data[9:]
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d:
        return await callback.answer("❌")
    if d["buyer_id"]:
        bl = gl(d["buyer_id"]) or "en"
        try:
            txt = f"<b>❌ Оплата <code>{did}</code> не подтверждена!</b>" if R(bl) else f"<b>❌ Payment <code>{did}</code> rejected!</b>"
            await bot.send_message(d["buyer_id"], txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💰 Оплатил" if R(bl) else "💰 Paid", callback_data=f"buyer_paid_{did}")],[InlineKeyboardButton(text="🆘", url=support_url())]]))
        except:
            pass
    await callback.message.edit_text(f"<b>❌ Отклонено <code>{did}</code></b>")
    await callback.answer("❌")


@router.callback_query(F.data.startswith("adremind_"))
async def ad_remind(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    did = callback.data[9:]
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d:
        return await callback.answer("❌")
    sl = gl(d["seller_id"]) or "en"
    try:
        txt = f"<b>⏰ Напоминание <code>{did}</code>!</b>\n\n<blockquote><b>Передайте товар {CONFIG['SUPPORT']}.</b></blockquote>" if R(sl) else f"<b>⏰ Reminder <code>{did}</code>!</b>\n\n<blockquote><b>Send goods to {CONFIG['SUPPORT']}.</b></blockquote>"
        await bot.send_message(d["seller_id"], txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📦 Передан" if R(sl) else "📦 Sent", callback_data=f"ss_{did}")],[InlineKeyboardButton(text="🆘", url=support_url())]]))
    except:
        pass
    await callback.answer("📦 Напомнили")


@router.callback_query(F.data.startswith("adverify_"))
async def ad_verify(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    did = callback.data[9:]
    cur.execute("UPDATE deals SET support_verified=1, status='support_delivering' WHERE id=?", (did,))
    conn.commit()
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if d:
        for uid in [d["seller_id"], d["buyer_id"]]:
            if uid:
                ul = gl(uid) or "en"
                try:
                    txt = f"<b>🔍 Товар <code>{did}</code> проверен!</b>\n<blockquote><b>🚚 Доставляем.</b></blockquote>" if R(ul) else f"<b>🔍 Goods <code>{did}</code> verified!</b>\n<blockquote><b>🚚 Delivering.</b></blockquote>"
                    await bot.send_message(uid, txt, reply_markup=mkb(ul))
                except:
                    pass
    await lg(f"✅ Проверил {did}", callback.from_user.id)
    await callback.answer("✅")
    await ad_deal_info_refresh(callback, did)


@router.callback_query(F.data.startswith("adrejectg_"))
async def ad_reject_goods(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    did = callback.data[10:]
    cur.execute("UPDATE deals SET seller_sent_to_support=0, status='paid' WHERE id=?", (did,))
    conn.commit()
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if d:
        sl = gl(d["seller_id"]) or "en"
        try:
            txt = f"<b>❌ Товар <code>{did}</code> не прошёл!</b>\n<blockquote><b>{CONFIG['SUPPORT']}</b></blockquote>" if R(sl) else f"<b>❌ Goods <code>{did}</code> rejected!</b>\n<blockquote><b>{CONFIG['SUPPORT']}</b></blockquote>"
            await bot.send_message(d["seller_id"], txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📦 Передан" if R(sl) else "📦 Sent", callback_data=f"ss_{did}")],[InlineKeyboardButton(text="🆘", url=support_url())]]))
        except:
            pass
    await callback.answer("❌")
    await ad_deal_info_refresh(callback, did)


@router.callback_query(F.data.startswith("addeliver_"))
async def ad_deliver(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    did = callback.data[10:]
    cur.execute("UPDATE deals SET support_delivered=1, status='buyer_confirming' WHERE id=?", (did,))
    conn.commit()
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if d and d["buyer_id"]:
        bl = gl(d["buyer_id"]) or "en"
        try:
            txt = f"<b>📦 Товар <code>{did}</code> доставлен!</b>\n<b>🛒 <code>{d['description']}</code></b>" if R(bl) else f"<b>📦 Goods <code>{did}</code> delivered!</b>\n<b>🛒 <code>{d['description']}</code></b>"
            await bot.send_message(d["buyer_id"], txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ Получен" if R(bl) else "✅ Got it", callback_data=f"br_{did}")],[InlineKeyboardButton(text="❌ Спор" if R(bl) else "❌ Dispute", callback_data=f"od_{did}")],[InlineKeyboardButton(text="🆘", url=support_url())]]))
        except:
            pass
    if d:
        sl = gl(d["seller_id"]) or "en"
        try:
            await bot.send_message(d["seller_id"], f"<b>🚚 {'Доставлено' if R(sl) else 'Delivered'} <code>{did}</code>!</b>", reply_markup=mkb(sl))
        except:
            pass
    await lg(f"🚚 Доставил {did}", callback.from_user.id)
    await callback.answer("🚚")
    await ad_deal_info_refresh(callback, did)


@router.callback_query(F.data.startswith("adfdispute_"))
async def ad_force_dispute(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    did = callback.data[11:]
    cur.execute("UPDATE deals SET status='dispute' WHERE id=?", (did,))
    conn.commit()
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if d:
        for uid in [d["seller_id"], d["buyer_id"]]:
            if uid:
                ul = gl(uid) or "en"
                try:
                    await bot.send_message(uid, f"<b>🚨 {'Спор' if R(ul) else 'Dispute'} <code>{did}</code>!</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🆘", url=support_url())],[InlineKeyboardButton(text=mb(ul), callback_data="menu")]]))
                except:
                    pass
    await callback.answer("🚨")
    await ad_deal_info_refresh(callback, did)


@router.callback_query(F.data.startswith("adfcancel_"))
async def ad_force_cancel(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    did = callback.data[10:]
    cur.execute("UPDATE deals SET status='cancelled' WHERE id=?", (did,))
    conn.commit()
    if did in payment_timers:
        payment_timers[did].cancel()
        del payment_timers[did]
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if d:
        for uid in [d["seller_id"], d["buyer_id"]]:
            if uid:
                ul = gl(uid) or "en"
                try:
                    await bot.send_message(uid, f"<b>❌ <code>{did}</code> {'отменена' if R(ul) else 'cancelled'}.</b>", reply_markup=mkb(ul))
                except:
                    pass
    await callback.answer("❌")
    await ad_deal_info_refresh(callback, did)


@router.callback_query(F.data.startswith("adfake_"))
async def ad_fake(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    did = callback.data[7:]
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d or not d["buyer_id"] or d["paid"]:
        return await callback.answer("⚠️")
    cur.execute("UPDATE deals SET paid=1, status='paid', paid_at=? WHERE id=?", (now_str(), did))
    conn.commit()
    if did in payment_timers:
        payment_timers[did].cancel()
        del payment_timers[did]
    ta = round(d["amount"] * (1 + CONFIG["COMMISSION"]), 2)
    sl = gl(d["seller_id"]) or "en"
    try:
        txt = f"<b>✅ Оплата <code>{did}</code>!</b>\n<b>💰 {ta} {d['currency']}</b>\n\n<blockquote><b>📦 {CONFIG['SUPPORT']}</b></blockquote>" if R(sl) else f"<b>✅ Payment <code>{did}</code>!</b>\n<b>💰 {ta} {d['currency']}</b>\n\n<blockquote><b>📦 {CONFIG['SUPPORT']}</b></blockquote>"
        await bot.send_message(d["seller_id"], txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📦 Передан" if R(sl) else "📦 Sent", callback_data=f"ss_{did}")],[InlineKeyboardButton(text="🆘", url=support_url())]]))
    except:
        pass
    if d["buyer_id"]:
        bl = gl(d["buyer_id"]) or "en"
        try:
            await bot.send_message(d["buyer_id"], f"<b>✅ {'Оплата' if R(bl) else 'Payment'} <code>{did}</code> OK!</b>", reply_markup=mkb(bl))
        except:
            pass
    await callback.answer("💰")
    await ad_deal_info_refresh(callback, did)


@router.callback_query(F.data.startswith("adcw_"))
async def ad_cw(callback: CallbackQuery, state: FSMContext):
    if not ia(callback.from_user.id):
        return await callback.answer()
    did = callback.data[5:]
    await state.set_state(AW.addr)
    await state.update_data(deal_id=did)
    await callback.message.edit_text(f"<b>✏️ Кошелёк для <code>{did}</code>:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙", callback_data="adm")]]))
    await callback.answer()


@router.message(AW.addr)
async def aw_proc(message: Message, state: FSMContext):
    if not ia(message.from_user.id):
        return await state.clear()
    d = await state.get_data()
    na = message.text.strip()
    await state.clear()
    if "deal_id" in d:
        cur.execute("UPDATE deals SET wallet_address=? WHERE id=?", (na, d["deal_id"]))
        conn.commit()
        await message.answer(f"<b>✅ <code>{d['deal_id']}</code> → <code>{na}</code></b>")
    elif "wallet_id" in d:
        cur.execute("UPDATE wallets SET address=? WHERE id=?", (na, d["wallet_id"]))
        conn.commit()
        await message.answer(f"<b>✅ ID:{d['wallet_id']} → <code>{na}</code></b>")


@router.callback_query(F.data.startswith("adu_"))
async def adu(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    p = int(callback.data[4:])
    cur.execute("SELECT user_id,username,language,banned,is_admin FROM users ORDER BY rowid DESC LIMIT 10 OFFSET ?", (p * 10,))
    us = cur.fetchall()
    btns = []
    for u in us:
        f = ("🚫" if u["banned"] else "") + ("👑" if u["is_admin"] else "")
        btns.append([InlineKeyboardButton(text=f"{f}👤 {u['user_id']} @{u['username'] or '—'} | {gdc(u['user_id'])}сд", callback_data=f"adui_{u['user_id']}")])
    cur.execute("SELECT COUNT(*) as c FROM users")
    tot = cur.fetchone()["c"]
    nav = []
    if p > 0:
        nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"adu_{p - 1}"))
    nav.append(InlineKeyboardButton(text=f"{p + 1}/{(tot + 9) // 10}", callback_data="nothing"))
    if (p + 1) * 10 < tot:
        nav.append(InlineKeyboardButton(text="➡️", callback_data=f"adu_{p + 1}"))
    btns.append(nav)
    btns.append([InlineKeyboardButton(text="🔍 Поиск", callback_data="adsearch")])
    btns.append([InlineKeyboardButton(text="🔙", callback_data="adm")])
    await callback.message.edit_text(f"<b>👥 ({tot}) стр.{p + 1}</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))
    await callback.answer()


@router.callback_query(F.data.startswith("adui_"))
async def adui(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    uid = int(callback.data[5:])
    await send_user_profile(callback, uid)
    await callback.answer()


@router.callback_query(F.data.startswith("adew_"))
async def adew(callback: CallbackQuery, state: FSMContext):
    if not ia(callback.from_user.id):
        return await callback.answer()
    wid = int(callback.data[5:])
    await state.set_state(AW.addr)
    await state.update_data(wallet_id=wid)
    await callback.message.edit_text(f"<b>✏️ Адрес ID:{wid}:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙", callback_data="adm")]]))
    await callback.answer()


@router.callback_query(F.data.startswith("addw_"))
async def addw(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    p = callback.data[5:].split("_")
    wid, uid = int(p[0]), int(p[1])
    cur.execute("DELETE FROM wallets WHERE id=?", (wid,))
    conn.commit()
    await callback.answer("🗑")
    await send_user_profile(callback, uid)


@router.callback_query(F.data.startswith("adw_"))
async def adw(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    p = int(callback.data[4:])
    cur.execute("SELECT * FROM wallets ORDER BY rowid DESC LIMIT 10 OFFSET ?", (p * 10,))
    ws = cur.fetchall()
    btns = []
    for w in ws:
        btns.append([InlineKeyboardButton(text=f"👤{w['user_id']} | {w['name'] or '—'} | {w['address'][:20]}", callback_data=f"adew_{w['id']}")])
    nav = []
    if p > 0:
        nav.append(InlineKeyboardButton(text="⬅️", callback_data=f"adw_{p - 1}"))
    cur.execute("SELECT COUNT(*) as c FROM wallets")
    tot = cur.fetchone()["c"]
    if (p + 1) * 10 < tot:
        nav.append(InlineKeyboardButton(text="➡️", callback_data=f"adw_{p + 1}"))
    if nav:
        btns.append(nav)
    btns.append([InlineKeyboardButton(text="🔙", callback_data="adm")])
    await callback.message.edit_text(f"<b>👛 стр.{p + 1}</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))
    await callback.answer()


@router.callback_query(F.data == "locked")
async def locked_cb(callback: CallbackQuery):
    await callback.answer("🔒", show_alert=True)


@router.callback_query(F.data == "nothing")
async def nothing_cb(callback: CallbackQuery):
    await callback.answer()


@router.callback_query(F.data.startswith("buyer_paid_"))
async def buyer_paid_cb(callback: CallbackQuery):
    if await check_ban(callback):
        return
    did = callback.data[11:]
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d or d["buyer_id"] != callback.from_user.id or d["paid"]:
        return await callback.answer("⚠️", show_alert=True)
    lang = gl(callback.from_user.id) or "en"
    txt = f"<b>⏳ <code>{did}</code></b>\n\n<blockquote><b>{'Проверяем.' if R(lang) else 'Checking.'}</b></blockquote>"
    await callback.message.edit_text(txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🆘", url=support_url())],[InlineKeyboardButton(text=mb(lang), callback_data="menu")]]))
    ta = round(d["amount"] * (1 + CONFIG["COMMISSION"]), 2)
    try:
        await bot.send_message(CONFIG["ADMIN_ID"],
            f"<b>💰 Оплата!</b>\n<b><code>{did}</code></b>\n<b>🛒{d['buyer_id']} @{gun(d['buyer_id'])}</b>\n<b>👤{d['seller_id']} @{gun(d['seller_id'])}</b>\n<b>💰{ta} {d['currency']}</b>\n<b>👛<code>{d['wallet_address']}</code></b>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ OK", callback_data=f"adconfpay_{did}")],[InlineKeyboardButton(text="❌ Нет", callback_data=f"adrejpay_{did}")],[InlineKeyboardButton(text="💼", callback_data=f"add_{did}")]]))
    except:
        pass
    await lg(f"💰 Заявка {did}", callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data.startswith("ss_"))
async def ss_cb(callback: CallbackQuery):
    if await check_ban(callback):
        return
    did = callback.data[3:]
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d or d["seller_id"] != callback.from_user.id or not d["paid"] or d["seller_sent_to_support"]:
        return await callback.answer("⚠️", show_alert=True)
    cur.execute("UPDATE deals SET seller_sent_to_support=1, status='support_checking' WHERE id=?", (did,))
    conn.commit()
    sl = gl(callback.from_user.id) or "en"
    txt = f"<b>✅ Товар <code>{did}</code> передан!</b>\n\n<blockquote><b>⏳ Проверка.</b></blockquote>" if R(sl) else f"<b>✅ Goods <code>{did}</code> sent!</b>\n\n<blockquote><b>⏳ Checking.</b></blockquote>"
    await callback.message.edit_text(txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🆘", url=support_url())],[InlineKeyboardButton(text=mb(sl), callback_data="menu")]]))
    try:
        await bot.send_message(CONFIG["ADMIN_ID"], f"<b>📦 Товар саппорту!</b>\n<b><code>{did}</code></b>\n<b>👤{d['seller_id']} @{gun(d['seller_id'])}</b>\n<b><code>{d['description']}</code></b>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ OK", callback_data=f"adverify_{did}")],[InlineKeyboardButton(text="❌ Нет", callback_data=f"adrejectg_{did}")],[InlineKeyboardButton(text="💼", callback_data=f"add_{did}")]]))
    except:
        pass
    if d["buyer_id"]:
        bl = gl(d["buyer_id"]) or "en"
        try:
            await bot.send_message(d["buyer_id"], f"<b>📦 {'Товар у саппорта' if R(bl) else 'Goods at support'} <code>{did}</code>!</b>", reply_markup=mkb(bl))
        except:
            pass
    await lg(f"📦 Передал {did}", callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data.startswith("br_"))
async def br_cb(callback: CallbackQuery):
    if await check_ban(callback):
        return
    did = callback.data[3:]
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d or d["buyer_id"] != callback.from_user.id or d["buyer_received"]:
        return await callback.answer("⚠️", show_alert=True)
    cur.execute("UPDATE deals SET buyer_received=1, status='completed', completed_at=? WHERE id=?", (now_str(), did))
    conn.commit()
    await post_completed_deal(did, d["description"], d["amount"], d["currency"])
    bl = gl(callback.from_user.id) or "en"
    await callback.message.edit_text(f"<b>🎉 <code>{did}</code> {'завершена!' if R(bl) else 'completed!'}</b>\n\n<blockquote><b>💬 {CONFIG['REVIEWS']}</b></blockquote>", reply_markup=mkb(bl))
    sl = gl(d["seller_id"]) or "en"
    try:
        await bot.send_message(d["seller_id"], f"<b>🎉 <code>{did}</code> {'завершена!' if R(sl) else 'completed!'}\n💰 {d['amount']} {d['currency']}</b>", reply_markup=mkb(sl))
    except:
        pass
    try:
        await bot.send_message(CONFIG["ADMIN_ID"], f"<b>🎉 <code>{did}</code> {d['seller_id']}→{d['buyer_id']} {d['amount']}{d['currency']}</b>")
    except:
        pass
    await lg(f"🎉 {did}", callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data.startswith("od_"))
async def od_cb(callback: CallbackQuery):
    if await check_ban(callback):
        return
    did = callback.data[3:]
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d:
        return await callback.answer()
    cur.execute("UPDATE deals SET status='dispute' WHERE id=?", (did,))
    conn.commit()
    bl = gl(callback.from_user.id) or "en"
    await callback.message.edit_text(f"<b>⚠️ {'Спор' if R(bl) else 'Dispute'} <code>{did}</code>!</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🆘", url=support_url())],[InlineKeyboardButton(text=mb(bl), callback_data="menu")]]))
    try:
        await bot.send_message(CONFIG["ADMIN_ID"], f"<b>🚨 СПОР <code>{did}</code></b>\n<b>🛒{d['buyer_id']} 👤{d['seller_id']} {d['amount']}{d['currency']}</b>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅ Покупателю", callback_data=f"db_{did}")],[InlineKeyboardButton(text="✅ Продавцу", callback_data=f"ds_{did}")],[InlineKeyboardButton(text="💼", callback_data=f"add_{did}")]]))
    except:
        pass
    other = d["seller_id"] if callback.from_user.id != d["seller_id"] else d["buyer_id"]
    if other and other != callback.from_user.id:
        ol = gl(other) or "en"
        try:
            await bot.send_message(other, f"<b>⚠️ {'Спор' if R(ol) else 'Dispute'} <code>{did}</code>!</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🆘", url=support_url())]]))
        except:
            pass
    await lg(f"🚨 {did}", callback.from_user.id)
    await callback.answer()


@router.callback_query(F.data.startswith("db_"))
async def db_cb(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    did = callback.data[3:]
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d:
        return await callback.answer("❌")
    cur.execute("UPDATE deals SET status='refunded', completed_at=? WHERE id=?", (now_str(), did))
    conn.commit()
    await callback.message.edit_text(f"<b>✅ <code>{did}</code> → покупателю 💸</b>")
    for uid, win in [(d["buyer_id"], True), (d["seller_id"], False)]:
        if uid:
            ul = gl(uid) or "en"
            try:
                if win:
                    await bot.send_message(uid, f"<b>✅ {'В вашу пользу' if R(ul) else 'In your favor'} <code>{did}</code>! 💸</b>", reply_markup=mkb(ul))
                else:
                    await bot.send_message(uid, f"<b>❌ <code>{did}</code> → {'покупателю' if R(ul) else 'buyer'}.</b>", reply_markup=mkb(ul))
            except:
                pass
    await callback.answer("✅")


@router.callback_query(F.data.startswith("ds_"))
async def ds_cb(callback: CallbackQuery):
    if not ia(callback.from_user.id):
        return await callback.answer()
    did = callback.data[3:]
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d:
        return await callback.answer("❌")
    cur.execute("UPDATE deals SET status='completed', completed_at=? WHERE id=?", (now_str(), did))
    conn.commit()
    await callback.message.edit_text(f"<b>✅ <code>{did}</code> → продавцу 💰</b>")
    for uid, win in [(d["seller_id"], True), (d["buyer_id"], False)]:
        if uid:
            ul = gl(uid) or "en"
            try:
                if win:
                    await bot.send_message(uid, f"<b>✅ {'В вашу пользу' if R(ul) else 'In your favor'} <code>{did}</code>! 💰</b>", reply_markup=mkb(ul))
                else:
                    await bot.send_message(uid, f"<b>❌ <code>{did}</code> → {'продавцу' if R(ul) else 'seller'}.</b>", reply_markup=mkb(ul))
            except:
                pass
    await callback.answer("✅")


@router.callback_query(F.data.startswith("confirm_cancel_"))
async def confirm_cancel(callback: CallbackQuery):
    did = callback.data[15:]
    lang = gl(callback.from_user.id) or "en"
    await callback.message.edit_text(f"<b>⚠️ {'Отменить' if R(lang) else 'Cancel'} <code>{did}</code>?</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✅", callback_data=f"do_cancel_{did}"), InlineKeyboardButton(text="❌", callback_data=f"di_{did}")]]))
    await callback.answer()


@router.callback_query(F.data.startswith("do_cancel_"))
async def do_cancel(callback: CallbackQuery):
    did = callback.data[10:]
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d:
        return await callback.answer("❌")
    uid = callback.from_user.id
    if d["seller_id"] != uid and d["buyer_id"] != uid:
        return await callback.answer("❌")
    if d["paid"]:
        return await callback.answer("⚠️ Спор!", show_alert=True)
    cur.execute("UPDATE deals SET status='cancelled' WHERE id=?", (did,))
    conn.commit()
    if did in payment_timers:
        payment_timers[did].cancel()
        del payment_timers[did]
    lang = gl(uid) or "en"
    await callback.message.edit_text(f"<b>❌ <code>{did}</code> {'отменена' if R(lang) else 'cancelled'}.</b>", reply_markup=mkb(lang))
    other = d["buyer_id"] if d["seller_id"] == uid else d["seller_id"]
    if other:
        ol = gl(other) or "en"
        try:
            await bot.send_message(other, f"<b>❌ <code>{did}</code> {'отменена' if R(ol) else 'cancelled'}.</b>", reply_markup=mkb(ol))
        except:
            pass
    await callback.answer()


@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    if await check_ban(message):
        return
    await state.clear()
    su(message.from_user.id, message.from_user.username)
    args = message.text.split()
    if len(args) > 1:
        arg = args[1]
        if arg.startswith("ref_"):
            rc = arg[4:]
            cur.execute("SELECT user_id FROM users WHERE ref_code=?", (rc,))
            ref = cur.fetchone()
            if ref and ref["user_id"] != message.from_user.id:
                cur.execute("SELECT referred_by FROM users WHERE user_id=?", (message.from_user.id,))
                ex = cur.fetchone()
                if not ex or not ex["referred_by"]:
                    cur.execute("UPDATE users SET referred_by=? WHERE user_id=?", (ref["user_id"], message.from_user.id))
                    conn.commit()
        else:
            did = arg
            cur.execute("SELECT * FROM deals WHERE id=?", (did,))
            d = cur.fetchone()
            if d and d["seller_id"] != message.from_user.id and d["status"] == "active":
                lang = gl(message.from_user.id)
                if not lang:
                    return await message.answer("<blockquote><b>🇷🇺 Выберите язык.\n\n🇺🇸 Choose language.</b></blockquote>",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🇺🇸 English", callback_data=f"lang_en_deal_{did}"), InlineKeyboardButton(text="🇷🇺 Russian", callback_data=f"lang_ru_deal_{did}")]]))
                cur.execute("SELECT id FROM wallets WHERE user_id=?", (message.from_user.id,))
                if not cur.fetchone():
                    return await message.answer(f"<b>⚠️ {'Добавьте кошелёк!' if R(lang) else 'Add wallet!'}</b>",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👛", callback_data="add_wallet")],[InlineKeyboardButton(text=mb(lang), callback_data="menu")]]))
                cur.execute("UPDATE deals SET buyer_id=?, status='waiting_payment', buyer_joined_at=? WHERE id=?", (message.from_user.id, now_str(), did))
                conn.commit()
                sid = d["seller_id"]
                sn = gun(sid)
                bn = message.from_user.username or "None"
                ta = round(d["amount"] * (1 + CONFIG["COMMISSION"]), 2)
                wa = d["wallet_address"]
                sdc = gdc(sid)
                bdc = gdc(message.from_user.id)
                dtr = {"gifts": "🎁 Подарки", "channel": "📢 Канал", "accounts": "👤 Аккаунты"}
                dte = {"gifts": "🎁 Gifts", "channel": "📢 Channel", "accounts": "👤 Accounts"}
                dt = dtr.get(d["deal_type"], d["deal_type"]) if R(lang) else dte.get(d["deal_type"], d["deal_type"])
                if R(lang):
                    t = (f"<b>💼 Сделка: <code>{did}</code></b>\n<b>📌 Тип: {dt}</b>\n\n<b>⏰ 15 минут на оплату!</b>\n\n"
                         f"<b>👤 Продавец: @{sn} ({sid})</b>\n<b>🤝 Сделок: {sdc}</b>\n\n"
                         f"<b>🛒 Покупаете: <code>{d['description']}</code></b>\n<b>💰 К оплате: <code>{ta} {d['currency']}</code></b>\n\n"
                         f"<b>👛 Кошелёк:</b>\n<b><code>{wa}</code></b>\n\n<b>💎 <code>{ta} {d['currency']}</code></b>\n\n"
                         f"<b>🚨 Комментарий: <code>{did}</code> 🚨</b>\n\n<b>‼️ Укажите комментарий и точную сумму!</b>\n\n"
                         f"<blockquote><b>🔒 Через {CONFIG['SUPPORT']} — безопасно!</b></blockquote>")
                    kb = InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="💎 Tonkeeper", url=f"https://app.tonkeeper.com/transfer/{wa}?amount={int(ta * 1e9)}&text={did}")],
                        [InlineKeyboardButton(text="💰 Я оплатил", callback_data=f"buyer_paid_{did}")],
                        [InlineKeyboardButton(text="🆘 Саппорт", url=support_url())],
                        [InlineKeyboardButton(text="❌ Выйти", callback_data=f"ld_{did}")]])
                else:
                    t = (f"<b>💼 Deal: <code>{did}</code></b>\n<b>📌 Type: {dt}</b>\n\n<b>⏰ 15 min to pay!</b>\n\n"
                         f"<b>👤 Seller: @{sn} ({sid})</b>\n<b>🤝 Deals: {sdc}</b>\n\n"
                         f"<b>🛒 Buying: <code>{d['description']}</code></b>\n<b>💰 Pay: <code>{ta} {d['currency']}</code></b>\n\n"
                         f"<b>👛 Wallet:</b>\n<b><code>{wa}</code></b>\n\n<b>💎 <code>{ta} {d['currency']}</code></b>\n\n"
                         f"<b>🚨 Comment: <code>{did}</code> 🚨</b>\n\n<b>‼️ Include comment and exact amount!</b>\n\n"
                         f"<blockquote><b>🔒 Through {CONFIG['SUPPORT']} — safe!</b></blockquote>")
                    kb = InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="💎 Tonkeeper", url=f"https://app.tonkeeper.com/transfer/{wa}?amount={int(ta * 1e9)}&text={did}")],
                        [InlineKeyboardButton(text="💰 I paid", callback_data=f"buyer_paid_{did}")],
                        [InlineKeyboardButton(text="🆘 Support", url=support_url())],
                        [InlineKeyboardButton(text="❌ Leave", callback_data=f"ld_{did}")]])
                await message.answer(t, reply_markup=kb)
                sl = gl(sid) or "en"
                try:
                    txt = f"<b>🔔 @{bn} ({message.from_user.id}) → <code>{did}</code>!</b>\n<b>🤝 {bdc}</b>\n\n<blockquote><b>‼️ Только через {CONFIG['SUPPORT']}!</b></blockquote>" if R(sl) else f"<b>🔔 @{bn} ({message.from_user.id}) → <code>{did}</code>!</b>\n<b>🤝 {bdc}</b>\n\n<blockquote><b>‼️ Only through {CONFIG['SUPPORT']}!</b></blockquote>"
                    await bot.send_message(sid, txt, reply_markup=mkb(sl))
                except:
                    pass
                try:
                    await bot.send_message(CONFIG["ADMIN_ID"], f"<b>🔔 Покупатель!</b>\n<b><code>{did}</code></b>\n<b>🛒{message.from_user.id} @{bn}</b>\n<b>👤{sid} @{sn}</b>\n<b>💰{d['amount']}{d['currency']}</b>",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💼", callback_data=f"add_{did}")]]))
                except:
                    pass
                task = asyncio.create_task(cancel_deal_timeout(did))
                payment_timers[did] = task
                return
            elif d and d["seller_id"] == message.from_user.id:
                lang = gl(message.from_user.id) or "en"
                return await message.answer(f"<b>⚠️ {'Своя!' if R(lang) else 'Own!'}</b>", reply_markup=mkb(lang))
            elif d and d["status"] != "active":
                lang = gl(message.from_user.id) or "en"
                return await message.answer(f"<b>⚠️ <code>{did}</code> {status_ru(d['status']) if R(lang) else status_en(d['status'])}</b>", reply_markup=mkb(lang))
    lang = gl(message.from_user.id)
    if lang:
        await message.answer_sticker("CAACAgIAAxkBAAEQiJlpk0FOR4fyOonXrj5QYjoBhObecQACpgADUomRI2u5KhCNt8e8OgQ")
        await asyncio.sleep(1)
        await smenu(message, lang)
    else:
        await message.answer_sticker("CAACAgIAAxkBAAEQiJlpk0FOR4fyOonXrj5QYjoBhObecQACpgADUomRI2u5KhCNt8e8OgQ")
        await asyncio.sleep(1)
        await message.answer("<blockquote><b>🇷🇺 Выберите язык.\n\n🇺🇸 Choose language.</b></blockquote>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🇺🇸 English", callback_data="lang_en"), InlineKeyboardButton(text="🇷🇺 Russian", callback_data="lang_ru")]]))


@router.callback_query(F.data.startswith("lang_"))
async def slang(callback: CallbackQuery):
    p = callback.data.split("_")
    lang = p[1]
    su(callback.from_user.id, callback.from_user.username)
    cur.execute("UPDATE users SET language=? WHERE user_id=?", (lang, callback.from_user.id))
    conn.commit()
    if len(p) > 3 and p[2] == "deal":
        did = p[3]
        await callback.message.edit_text(f"<blockquote><b>{'🇷🇺 OK!' if R(lang) else '🇺🇸 OK!'} → https://t.me/{BOT_USERNAME}?start={did}</b></blockquote>", reply_markup=mkb(lang))
    else:
        await callback.message.edit_text(f"<blockquote><b>{'🇷🇺 OK!' if R(lang) else '🇺🇸 OK!'}</b></blockquote>", reply_markup=mkb(lang))
    await callback.answer()


@router.callback_query(F.data == "menu")
async def menu_cb(callback: CallbackQuery, state: FSMContext):
    if await check_ban(callback):
        return
    await state.clear()
    await smenu(callback, gl(callback.from_user.id) or "en", True)
    await callback.answer()


@router.callback_query(F.data == "settings")
async def set_cb(callback: CallbackQuery):
    lang = gl(callback.from_user.id) or "en"
    await callback.message.edit_text(f"<b>⚙️ {'Настройки' if R(lang) else 'Settings'}</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👥 " + ("Рефералы" if R(lang) else "Referrals"), callback_data="referrals"), InlineKeyboardButton(text="🌐 " + ("Язык" if R(lang) else "Lang"), callback_data="chlang")],[InlineKeyboardButton(text=mb(lang), callback_data="menu")]]))
    await callback.answer()


@router.callback_query(F.data == "chlang")
async def chlang(callback: CallbackQuery):
    await callback.message.edit_text("<b>🇷🇺/🇺🇸</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🇺🇸", callback_data="sl_en"), InlineKeyboardButton(text="🇷🇺", callback_data="sl_ru")],[InlineKeyboardButton(text="🔙", callback_data="settings")]]))
    await callback.answer()


@router.callback_query(F.data.startswith("sl_"))
async def sl_cb(callback: CallbackQuery):
    lang = callback.data[3:]
    cur.execute("UPDATE users SET language=? WHERE user_id=?", (lang, callback.from_user.id))
    conn.commit()
    await callback.message.edit_text(f"<blockquote><b>{'🇷🇺!' if R(lang) else '🇺🇸!'}</b></blockquote>", reply_markup=mkb(lang))
    await callback.answer()


@router.callback_query(F.data == "referrals")
async def ref_cb(callback: CallbackQuery):
    lang = gl(callback.from_user.id) or "en"
    rc = gref(callback.from_user.id)
    cnt = grefcount(callback.from_user.id)
    link = f"https://t.me/{BOT_USERNAME}?start=ref_{rc}"
    t = f"<b>👥 {'Рефералы' if R(lang) else 'Referrals'}</b>\n\n<b>🔗</b> <code>{link}</code>\n\n<b>📊 {cnt}</b>"
    await callback.message.edit_text(t, reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙", callback_data="settings")]]))
    await callback.answer()


@router.callback_query(F.data == "create_deal")
async def cd_cb(callback: CallbackQuery):
    if await check_ban(callback):
        return
    lang = gl(callback.from_user.id) or "en"
    cur.execute("SELECT id FROM wallets WHERE user_id=?", (callback.from_user.id,))
    if not cur.fetchone():
        return await callback.message.edit_text(f"<b>⚠️ {'Кошелёк!' if R(lang) else 'Wallet!'}</b>",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👛", callback_data="wallet")],[InlineKeyboardButton(text=mb(lang), callback_data="menu")]]))
    if R(lang):
        await callback.message.edit_text("<b>❔ Тип:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🎁 Подарки", callback_data="dt_gifts"), InlineKeyboardButton(text="📢 Канал", callback_data="dt_channel")],[InlineKeyboardButton(text="👤 Аккаунты", callback_data="dt_accounts")],[InlineKeyboardButton(text=mb(lang), callback_data="menu")]]))
    else:
        await callback.message.edit_text("<b>❔ Type:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🎁 Gifts", callback_data="dt_gifts"), InlineKeyboardButton(text="📢 Channel", callback_data="dt_channel")],[InlineKeyboardButton(text="👤 Accounts", callback_data="dt_accounts")],[InlineKeyboardButton(text=mb(lang), callback_data="menu")]]))
    await callback.answer()


@router.callback_query(F.data.startswith("dt_"))
async def dt_cb(callback: CallbackQuery, state: FSMContext):
    await state.update_data(deal_type=callback.data[3:])
    lang = gl(callback.from_user.id) or "en"
    await callback.message.edit_text(f"<b>💼 {'Описание (5-100 слов):' if R(lang) else 'Description (5-100 words):'}</b>", reply_markup=mkb(lang))
    await state.set_state(DS.desc)
    await callback.answer()


@router.message(DS.desc)
async def dd(message: Message, state: FSMContext):
    if await check_ban(message):
        return await state.clear()
    lang = gl(message.from_user.id) or "en"
    t = message.text.strip()
    if len(t.split()) < 5 or len(t.split()) > 100:
        return await message.answer(f"<b>⚠️ 5-100!</b>")
    await state.update_data(description=t)
    await message.answer(f"<b>💼 {'Валюта:' if R(lang) else 'Currency:'}</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="💎 TON", callback_data="cu_TON"), InlineKeyboardButton(text="💵 USDT", callback_data="cu_USDT")],[InlineKeyboardButton(text="🪙 RUB", callback_data="cu_RUB")],[InlineKeyboardButton(text=mb(lang), callback_data="menu")]]))
    await state.set_state(DS.curr)


@router.callback_query(DS.curr, F.data.startswith("cu_"))
async def dc(callback: CallbackQuery, state: FSMContext):
    c = callback.data[3:]
    await state.update_data(currency=c)
    lang = gl(callback.from_user.id) or "en"
    await callback.message.edit_text(f"<b>💼 {'Сумма' if R(lang) else 'Amount'} {c}:</b>", reply_markup=mkb(lang))
    await state.set_state(DS.amt)
    await callback.answer()


@router.message(DS.amt)
async def da(message: Message, state: FSMContext):
    if await check_ban(message):
        return await state.clear()
    lang = gl(message.from_user.id) or "en"
    try:
        a = float(message.text.strip())
        assert a > 0
    except:
        return await message.answer("<b>⚠️ >0!</b>")
    d = await state.get_data()
    did = gid()
    cur.execute("SELECT address FROM wallets WHERE user_id=? LIMIT 1", (message.from_user.id,))
    w = cur.fetchone()
    cur.execute("INSERT INTO deals (id,seller_id,deal_type,description,currency,amount,status,wallet_address,created_at) VALUES (?,?,?,?,?,?,'active',?,?)",
        (did, message.from_user.id, d["deal_type"], d["description"], d["currency"], a, w["address"] if w else "", now_str()))
    conn.commit()
    await state.clear()
    dtr = {"gifts": "🎁 Подарки", "channel": "📢 Канал", "accounts": "👤 Аккаунты"}
    dte = {"gifts": "🎁 Gifts", "channel": "📢 Channel", "accounts": "👤 Accounts"}
    dt = dtr.get(d["deal_type"], d["deal_type"]) if R(lang) else dte.get(d["deal_type"], d["deal_type"])
    link = f"https://t.me/{BOT_USERNAME}?start={did}"
    ta = round(a * (1 + CONFIG["COMMISSION"]), 2)
    if R(lang):
        await message.answer(f"<b>💥 Создана!</b>\n\n<b>{dt}</b>\n<b>📦 <code>{d['description']}</code></b>\n<b>💰 {a} {d['currency']} (покупатель: {ta})</b>\n\n<b>⛓️</b> <code>{link}</code>\n\n<blockquote><b>🔒 Через {CONFIG['SUPPORT']}.</b></blockquote>", reply_markup=mkb(lang))
    else:
        await message.answer(f"<b>💥 Created!</b>\n\n<b>{dt}</b>\n<b>📦 <code>{d['description']}</code></b>\n<b>💰 {a} {d['currency']} (buyer: {ta})</b>\n\n<b>⛓️</b> <code>{link}</code>\n\n<blockquote><b>🔒 Through {CONFIG['SUPPORT']}.</b></blockquote>", reply_markup=mkb(lang))
    await lg(f"+ {did}", message.from_user.id)


@router.callback_query(F.data == "wallet")
async def w_cb(callback: CallbackQuery):
    if await check_ban(callback):
        return
    lang = gl(callback.from_user.id) or "en"
    cur.execute("SELECT id,address,name FROM wallets WHERE user_id=?", (callback.from_user.id,))
    ws = cur.fetchall()
    btns = [[InlineKeyboardButton(text=f"👛 {w['name'] or w['address'][:20]}", callback_data=f"vw_{w['id']}")] for w in ws]
    if not ws:
        btns.append([InlineKeyboardButton(text="🚫", callback_data="nothing")])
    btns.append([InlineKeyboardButton(text="➕ " + ("Добавить" if R(lang) else "Add"), callback_data="aw")])
    btns.append([InlineKeyboardButton(text=mb(lang), callback_data="menu")])
    await callback.message.edit_text(f"<b>💰 {'Кошельки' if R(lang) else 'Wallets'}:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))
    await callback.answer()


@router.callback_query(F.data == "aw")
async def aw_cb(callback: CallbackQuery, state: FSMContext):
    lang = gl(callback.from_user.id) or "en"
    await callback.message.edit_text(f"<b>👛 {'Адрес:' if R(lang) else 'Address:'}</b>", reply_markup=mkb(lang))
    await state.set_state(WS.addr)
    await callback.answer()


@router.callback_query(F.data == "add_wallet")
async def aw2_cb(callback: CallbackQuery, state: FSMContext):
    await aw_cb(callback, state)


@router.message(WS.addr)
async def wa(message: Message, state: FSMContext):
    await state.update_data(address=message.text.strip())
    lang = gl(message.from_user.id) or "en"
    await message.answer(f"<b>👛 {'Название:' if R(lang) else 'Name:'}</b>")
    await state.set_state(WS.name)


@router.message(WS.name)
async def wn(message: Message, state: FSMContext):
    n = message.text.strip()
    d = await state.get_data()
    cur.execute("INSERT INTO wallets (user_id,address,name) VALUES (?,?,?)", (message.from_user.id, d["address"], n))
    conn.commit()
    await state.clear()
    lang = gl(message.from_user.id) or "en"
    await message.answer(f"<b>✅ {n}\n<code>{d['address']}</code></b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👛", callback_data="wallet")],[InlineKeyboardButton(text=mb(lang), callback_data="menu")]]))


@router.callback_query(F.data.startswith("vw_"))
async def vw(callback: CallbackQuery):
    wid = int(callback.data[3:])
    cur.execute("SELECT * FROM wallets WHERE id=?", (wid,))
    w = cur.fetchone()
    if not w:
        return await callback.answer()
    lang = gl(callback.from_user.id) or "en"
    await callback.message.edit_text(f"<b>👛 {w['name'] or '—'}\n<code>{w['address']}</code></b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="✏️", callback_data=f"ew_{wid}"), InlineKeyboardButton(text="🗑", callback_data=f"dw_{wid}")],[InlineKeyboardButton(text="🔙", callback_data="wallet")]]))
    await callback.answer()


@router.callback_query(F.data.startswith("dw_"))
async def dw(callback: CallbackQuery):
    cur.execute("DELETE FROM wallets WHERE id=? AND user_id=?", (int(callback.data[3:]), callback.from_user.id))
    conn.commit()
    await callback.answer("🗑")
    lang = gl(callback.from_user.id) or "en"
    cur.execute("SELECT id,address,name FROM wallets WHERE user_id=?", (callback.from_user.id,))
    ws = cur.fetchall()
    btns = [[InlineKeyboardButton(text=f"👛 {w['name'] or w['address'][:20]}", callback_data=f"vw_{w['id']}")] for w in ws]
    if not ws:
        btns.append([InlineKeyboardButton(text="🚫", callback_data="nothing")])
    btns.append([InlineKeyboardButton(text="➕ " + ("Добавить" if R(lang) else "Add"), callback_data="aw")])
    btns.append([InlineKeyboardButton(text=mb(lang), callback_data="menu")])
    await callback.message.edit_text(f"<b>💰 {'Кошельки' if R(lang) else 'Wallets'}:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))


@router.callback_query(F.data.startswith("ew_"))
async def ew(callback: CallbackQuery, state: FSMContext):
    await state.set_state(WS.edit)
    await state.update_data(wallet_id=int(callback.data[3:]))
    await callback.message.edit_text("<b>✏️ Адрес:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="🔙", callback_data="wallet")]]))
    await callback.answer()


@router.message(WS.edit)
async def we(message: Message, state: FSMContext):
    d = await state.get_data()
    cur.execute("UPDATE wallets SET address=? WHERE id=? AND user_id=?", (message.text.strip(), d["wallet_id"], message.from_user.id))
    conn.commit()
    await state.clear()
    await message.answer(f"<b>✅ <code>{message.text.strip()}</code></b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="👛", callback_data="wallet")]]))


@router.callback_query(F.data.startswith("ld_"))
async def ld(callback: CallbackQuery):
    did = callback.data[3:]
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d or d["buyer_id"] != callback.from_user.id:
        return await callback.answer("❌")
    if d["paid"]:
        return await callback.answer("⚠️ Спор!", show_alert=True)
    cur.execute("UPDATE deals SET buyer_id=NULL, status='active' WHERE id=? AND buyer_id=?", (did, callback.from_user.id))
    conn.commit()
    if did in payment_timers:
        payment_timers[did].cancel()
        del payment_timers[did]
    lang = gl(callback.from_user.id) or "en"
    await callback.message.edit_text(f"<b>❌ {'Вышли' if R(lang) else 'Left'} <code>{did}</code></b>", reply_markup=mkb(lang))
    if d["seller_id"]:
        sl = gl(d["seller_id"]) or "en"
        try:
            await bot.send_message(d["seller_id"], f"<b>🔔 {'Покупатель вышел' if R(sl) else 'Buyer left'} <code>{did}</code></b>", reply_markup=mkb(sl))
        except:
            pass
    await callback.answer()


@router.callback_query(F.data == "my_deals")
async def md(callback: CallbackQuery):
    if await check_ban(callback):
        return
    lang = gl(callback.from_user.id) or "en"
    cur.execute("SELECT id,deal_type,amount,currency,status FROM deals WHERE seller_id=? OR buyer_id=? ORDER BY rowid DESC", (callback.from_user.id, callback.from_user.id))
    ds = cur.fetchall()
    btns = []
    for d in ds:
        ic = {"gifts": "🎁", "channel": "📢", "accounts": "👤"}.get(d["deal_type"], "💼")
        st = status_ru(d["status"]) if R(lang) else status_en(d["status"])
        btns.append([InlineKeyboardButton(text=f"{ic} {d['id']} | {d['amount']}{d['currency']} | {st}", callback_data=f"di_{d['id']}")])
    if not ds:
        btns.append([InlineKeyboardButton(text="🚫", callback_data="nothing")])
    btns.append([InlineKeyboardButton(text=mb(lang), callback_data="menu")])
    await callback.message.edit_text(f"<b>📂 {'Сделки' if R(lang) else 'Deals'}:</b>", reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))
    await callback.answer()


@router.callback_query(F.data.startswith("di_"))
async def di(callback: CallbackQuery):
    if await check_ban(callback):
        return
    did = callback.data[3:]
    cur.execute("SELECT * FROM deals WHERE id=?", (did,))
    d = cur.fetchone()
    if not d:
        return await callback.answer()
    lang = gl(callback.from_user.id) or "en"
    uid = callback.from_user.id
    dtr = {"gifts": "🎁 Подарки", "channel": "📢 Канал", "accounts": "👤 Аккаунты"}
    dte = {"gifts": "🎁 Gifts", "channel": "📢 Channel", "accounts": "👤 Accounts"}
    dt = dtr.get(d["deal_type"], d["deal_type"]) if R(lang) else dte.get(d["deal_type"], d["deal_type"])
    st = status_ru(d["status"]) if R(lang) else status_en(d["status"])
    pr = deal_progress(d) if R(lang) else deal_progress_en(d)
    ta = round(d["amount"] * (1 + CONFIG["COMMISSION"]), 2)
    is_s = d["seller_id"] == uid
    is_b = d["buyer_id"] == uid
    role = ("👤 Продавец" if is_s else "🛒 Покупатель") if R(lang) else ("👤 Seller" if is_s else "🛒 Buyer")
    t = f"<b>💼 <code>{did}</code> | {dt}</b>\n<b>{role}</b>\n\n<b>📦 <code>{d['description']}</code></b>\n<b>💰 {d['amount']} {d['currency']} ({ta})</b>\n<b>📊 {st}</b>\n\n{pr}"
    btns = []
    if is_s and d["status"] == "paid" and not d["seller_sent_to_support"]:
        btns.append([InlineKeyboardButton(text="📦 " + ("Передан" if R(lang) else "Sent"), callback_data=f"ss_{did}")])
    if is_b and d["status"] == "waiting_payment" and not d["paid"]:
        btns.append([InlineKeyboardButton(text="💰 " + ("Оплатил" if R(lang) else "Paid"), callback_data=f"buyer_paid_{did}")])
    if is_s and d["status"] == "active":
        btns.append([InlineKeyboardButton(text="🔗", url=f"https://t.me/{BOT_USERNAME}?start={did}")])
    if d["status"] in ("active", "waiting_payment") and not d["paid"]:
        btns.append([InlineKeyboardButton(text="❌ " + ("Отменить" if R(lang) else "Cancel"), callback_data=f"confirm_cancel_{did}")])
    if d["status"] in ("paid", "support_checking", "support_delivering", "buyer_confirming") and is_b:
        btns.append([InlineKeyboardButton(text="❌ " + ("Спор" if R(lang) else "Dispute"), callback_data=f"od_{did}")])
    btns.append([InlineKeyboardButton(text="🆘", url=support_url())])
    btns.append([InlineKeyboardButton(text="📂", callback_data="my_deals"), InlineKeyboardButton(text=mb(lang), callback_data="menu")])
    await callback.message.edit_text(t, reply_markup=InlineKeyboardMarkup(inline_keyboard=btns))
    await callback.answer()


async def main():
    global BOT_USERNAME
    me = await bot.get_me()
    BOT_USERNAME = me.username
    print(f"[BOT] @{BOT_USERNAME}")
    try:
        ch = await bot.get_chat(CONFIG["LOG_GROUP_ID"])
        if ch.is_forum and not CONFIG["LOG_THREAD_ID"]:
            try:
                r = await bot.create_forum_topic(CONFIG["LOG_GROUP_ID"], name="garant")
                CONFIG["LOG_THREAD_ID"] = r.message_thread_id
            except:
                pass
    except Exception as e:
        print(f"[ERR] {e}")
    await lg("🟢 Запущен")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
