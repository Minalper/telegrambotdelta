#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import logging
import random
import string
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes

# Импорты из репозитория Delta-bypass
from auth_client import extract_ticket
from main import solve_chain

# ========== НАСТРОЙКИ ==========
TOKEN = "8129126026:AAFarSaY4yr7NZGji--4M9_81hGhrFPOzGM"          # Замените на реальный токен
ADMIN_ID = 1967343712            # Замените на ваш Telegram ID

KEYS_FILE = "keys_pool.txt"       # Файл с неиспользованными ключами
USED_KEYS_LOG = "used_keys.log"   # Лог выданных ключей (опционально)
ACTIVE_USERS_FILE = "active_users.txt"  # Файл с ID активированных пользователей

# ========== ЛОГИРОВАНИЕ ==========
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)


# ========== РАБОТА С ПУЛОМ КЛЮЧЕЙ ==========
def load_keys():
    if not os.path.exists(KEYS_FILE):
        return []
    with open(KEYS_FILE, "r", encoding="utf-8") as f:
        return [line.strip() for line in f if line.strip()]

def save_keys(keys):
    with open(KEYS_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(keys))

def generate_random_key():
    groups = []
    for _ in range(3):
        group = ''.join(random.choices(string.digits, k=4))
        groups.append(group)
    return '-'.join(groups)

def add_key_to_pool(key):
    keys = load_keys()
    if key not in keys:
        keys.append(key)
        save_keys(keys)
        return True
    return False


# ========== РАБОТА С АКТИВНЫМИ ПОЛЬЗОВАТЕЛЯМИ ==========
def load_active_users():
    if not os.path.exists(ACTIVE_USERS_FILE):
        return set()
    with open(ACTIVE_USERS_FILE, "r", encoding="utf-8") as f:
        return {int(line.strip()) for line in f if line.strip().isdigit()}

def save_active_users(users):
    with open(ACTIVE_USERS_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(str(uid) for uid in users))

def add_active_user(user_id):
    users = load_active_users()
    users.add(user_id)
    save_active_users(users)

def is_user_active(user_id):
    return user_id in load_active_users()


# ========== ОБРАБОТЧИКИ КОМАНД ==========
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "👋 Привет! Я бот для получения ключей Platoboost Delta.\n\n"
        "🔑 Сначала активируйте свой ключ командой:\n"
        "`/usekey XXXX-XXXX-XXXX`\n"
        "(ключ выдаёт администратор).\n\n"
        "📌 После активации отправьте мне ссылку вида:\n"
        "`https://auth.platorelay.com/a?d=<твой_тикет>`\n"
        "или просто тикет, и я получу ключ.",
        parse_mode='Markdown'
    )

async def use_key(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Активирует пользователя по ключу из пула."""
    user_id = update.effective_user.id

    if is_user_active(user_id):
        await update.message.reply_text("ℹ️ Вы уже активированы. Повторная активация не требуется.")
        return

    args = context.args
    if not args:
        await update.message.reply_text("❌ Укажите ключ: `/usekey XXXX-XXXX-XXXX`", parse_mode='Markdown')
        return

    key = args[0].upper()
    # Проверка формата XXXX-XXXX-XXXX
    if not (len(key) == 14 and key[4] == '-' and key[9] == '-' and key.replace('-', '').isdigit()):
        await update.message.reply_text("❌ Неверный формат. Используйте: XXXX-XXXX-XXXX (только цифры).")
        return

    keys = load_keys()
    if key not in keys:
        await update.message.reply_text("❌ Такой ключ не найден или уже использован.")
        return

    # Удаляем ключ из пула
    keys.remove(key)
    save_keys(keys)

    # Активируем пользователя
    add_active_user(user_id)

    # Логируем активацию
    with open(USED_KEYS_LOG, "a", encoding="utf-8") as log:
        log.write(f"Ключ {key} активирован пользователем {user_id} ({update.effective_user.username})\n")

    await update.message.reply_text(
        f"✅ Ключ `{key}` активирован! Теперь вы можете использовать бота для получения ключей Platoboost.",
        parse_mode='Markdown'
    )

async def handle_ticket(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обрабатывает ссылку или тикет Platoboost (только для активированных)."""
    user_id = update.effective_user.id
    if not is_user_active(user_id):
        await update.message.reply_text(
            "⚠️ У вас нет активного ключа. Сначала выполните команду:\n"
            "`/usekey XXXX-XXXX-XXXX`\n"
            "(где XXXX-XXXX-XXXX — ваш ключ, полученный от администратора)",
            parse_mode='Markdown'
        )
        return

    user_input = update.message.text.strip()
    await update.message.reply_text("⏳ Начинаю обработку... Это может занять до 10 секунд.")

    try:
        ticket = extract_ticket(user_input)
        logger.info(f"Извлечен тикет: {ticket[:20]}...")

        result = solve_chain(ticket)
        key = result[0] if result else None

        if key:
            await update.message.reply_text(
                f"✅ Ключ успешно получен!\n\n`{key}`",
                parse_mode='Markdown'
            )
            logger.info(f"Ключ отправлен пользователю {user_id}")
        else:
            await update.message.reply_text("❌ Не удалось получить ключ. Возможно, ссылка недействительна или истекла.")
    except Exception as e:
        logger.error(f"Ошибка при обработке: {e}")
        await update.message.reply_text(
            f"⚠️ Произошла ошибка: `{e}`. Проверьте правильность ссылки.",
            parse_mode='Markdown'
        )

# ========== КОМАНДЫ АДМИНИСТРАТОРА ==========
async def add_key(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ У вас нет прав для этой команды.")
        return

    args = context.args
    if args:
        new_key = args[0].upper()
        if not (len(new_key) == 14 and new_key[4] == '-' and new_key[9] == '-' and new_key.replace('-', '').isdigit()):
            await update.message.reply_text("❌ Неверный формат. Используйте: XXXX-XXXX-XXXX (только цифры).")
            return
    else:
        new_key = generate_random_key()

    if add_key_to_pool(new_key):
        await update.message.reply_text(f"✅ Ключ `{new_key}` добавлен в пул.", parse_mode='Markdown')
    else:
        await update.message.reply_text(f"⚠️ Ключ `{new_key}` уже существует в пуле.", parse_mode='Markdown')

async def list_keys(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ Доступ запрещён.")
        return

    keys = load_keys()
    if not keys:
        await update.message.reply_text("📭 Пул ключей пуст.")
        return

    keys_list = "\n".join([f"{i+1}. {k}" for i, k in enumerate(keys)])
    await update.message.reply_text(f"📋 Доступные ключи ({len(keys)} шт.):\n\n{keys_list}")

async def list_users(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("⛔ Доступ запрещён.")
        return

    users = load_active_users()
    if not users:
        await update.message.reply_text("📭 Нет активных пользователей.")
        return

    # Для удобства покажем количество и список ID
    await update.message.reply_text(f"👥 Активные пользователи ({len(users)}):\n" + "\n".join(str(uid) for uid in users))


# ========== ЗАПУСК БОТА ==========
def main() -> None:
    application = Application.builder().token(TOKEN).build()

    # Регистрируем обработчики
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("usekey", use_key))
    application.add_handler(CommandHandler("addkey", add_key))
    application.add_handler(CommandHandler("listkeys", list_keys))
    application.add_handler(CommandHandler("listusers", list_users))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_ticket))

    print("🤖 Бот запущен и готов к работе!")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()