import asyncio
import logging
import os
import json
import wave
import sys
from aiogram import Bot, Dispatcher, Router, F
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton
from aiogram.filters import CommandStart
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from vosk import Model, KaldiRecognizer
from openai import OpenAI
from pydub import AudioSegment

# ================= НАСТРОЙКИ =================

TELEGRAM_TOKEN = "8177819655:AAHzvZaZENd2hNivSqlDKjeSk9Y4nLxDpxY"
OPENAI_API_KEY = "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"

VOSK_MODEL_PATH = "models/vosk-model-small-uk-v3-small"
STORIES_FILE = "stories.json"

ffmpeg_path = r"G:\ДЛЯ ТЕТЯНКИ\pythonProject1\ffmpeg-master-latest-win64-gpl-shared\bin"  # Путь где лежат ffmpeg.exe, ffprobe.exe
os.environ["PATH"] = ffmpeg_path + os.pathsep + os.environ["PATH"]
# =============================================

if not os.path.exists(VOSK_MODEL_PATH):
    print("❌ Не знайдено Vosk модель")
    exit()

vosk_model = Model(VOSK_MODEL_PATH)

openai_client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=OPENAI_API_KEY
)

# ---------- Завантаження казок ----------
try:
    with open(STORIES_FILE, "r", encoding="utf-8") as f:
        STORIES = json.load(f)
except:
    STORIES = []

# ---------- Дані користувачів ----------
USER_DATA = {}

# ---------- Клавіатура ----------
def get_keyboard():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📖 Нова казка")],
            [KeyboardButton(text="🎭 Додати героя"), KeyboardButton(text="🛑 Зупинити")]
        ],
        resize_keyboard=True
    )

# ---------- STT (Vosk) ----------
def speech_to_text(file_path: str) -> str:
    try:
        audio = AudioSegment.from_file(file_path)
        audio = audio.set_channels(1).set_frame_rate(16000).set_sample_width(2)

        wav_path = file_path + ".wav"
        audio.export(wav_path, format="wav")

        rec = KaldiRecognizer(vosk_model, 16000)

        with wave.open(wav_path, "rb") as wf:
            while True:
                data = wf.readframes(4000)
                if not data:
                    break
                rec.AcceptWaveform(data)

        result = json.loads(rec.FinalResult())
        os.remove(wav_path)
        return result.get("text", "")
    except:
        return ""

# ---------- AI-казкар ----------
async def ask_storyteller(text, history, characters):
    themes = [s["theme"] for s in STORIES]

    system_prompt = f"""
Ти — добрий голосовий казкар для дітей.

Доступні теми казок: {themes}

Твоя задача:
1. Якщо дитина називає тему — почни казку.
2. Якщо просить додати героя — додай його.
3. Якщо каже "зупини" — заверши казку.

Відповідай ТІЛЬКИ у форматі JSON:
{{
  "reply_text": "текст казки",
  "characters_update": ["герой"],
  "action": "continue | stop"
}}
"""

    response = await asyncio.to_thread(
        openai_client.chat.completions.create,
        model="openai/gpt-oss-20b",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": text}
        ],
        response_format={"type": "json_object"}
    )

    return json.loads(response.choices[0].message.content)

# ================= TELEGRAM =================

router = Router()

@router.message(CommandStart())
async def start(message: Message):
    USER_DATA[message.from_user.id] = {
        "history": [],
        "characters": []
    }

    await message.answer(
        "🧚‍♂️ <b>Привіт!</b>\nЯ голосовий бот-казкар.\nСкажи тему казки 🎙️",
        reply_markup=get_keyboard(),
        parse_mode=ParseMode.HTML
    )

@router.message(F.voice)
async def voice_handler(message: Message, bot: Bot):
    user_id = message.from_user.id
    data = USER_DATA.setdefault(user_id, {"history": [], "characters": []})

    wait = await message.answer("🎧 Слухаю...")

    file = await bot.get_file(message.voice.file_id)
    path = f"voice_{user_id}.ogg"
    await bot.download_file(file.file_path, path)

    try:
        text = await asyncio.to_thread(speech_to_text, path)

        if not text:
            await wait.edit_text("😕 Не зрозумів")
            return

        await wait.edit_text(f"🗣 <b>Ти сказав:</b> {text}", parse_mode=ParseMode.HTML)

        ai = await ask_storyteller(text, data["history"], data["characters"])

        if ai.get("characters_update"):
            data["characters"].extend(ai["characters_update"])

        if ai.get("action") == "stop":
            await message.answer("🌙 Казка закінчена. Добраніч!")
            USER_DATA[user_id] = {"history": [], "characters": []}
        else:
            await message.answer(ai.get("reply_text", "✨"))

    finally:
        if os.path.exists(path):
            os.remove(path)

# ================= ЗАПУСК =================

async def main():
    bot = Bot(token=TELEGRAM_TOKEN,
              default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_router(router)

    await bot.delete_webhook(drop_pending_updates=True)
    print("🚀 Голосовий бот-казкар запущено")
    await dp.start_polling(bot)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
