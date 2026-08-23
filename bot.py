"""
بوت تليجرام لتحليل شارتات الشموع اليابانية (Screenshots)
=========================================================
الفكرة:
1) المستخدم يختار الفريم الزمني للشارت (15 ثانية / 15 دقيقة / 4 ساعات / يوم / شهر / سنة)
2) المستخدم يبعت صورة (سكرين شوت) لشارت الشموع
3) البوت يبعت الصورة لموديل Claude (Vision) مع طلب تحليل فني
4) البوت يرد بـ:
   - منطقة الدخول (Entry Zone)
   - منطقة وقف الخسارة (Stop Loss)
   - منطقة الخروج / جني الأرباح (Take Profit / Exit)
   - شرح مختصر لسبب التحليل

⚠️ ملاحظة مهمة:
هذا التحليل نتاج ذكاء اصطناعي بيقرا صورة الشارت بس، مش نصيحة استثمارية،
والدقة محدودة بجودة الصورة ووضوح الشموع. لازم يتراجع دايمًا مع تحليلك
الشخصي أو مستشار مالي مرخص قبل اتخاذ أي قرار تداول حقيقي.
"""

import os
import base64
import logging
from io import BytesIO

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

import anthropic

# ------------------------------------------------------------------
# الإعدادات - لازم تحطها كمتغيرات بيئة (Environment Variables)
# ------------------------------------------------------------------
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

# الفريمات الزمنية المتاحة
TIMEFRAMES = {
    "tf_15s": "15 ثانية",
    "tf_15m": "15 دقيقة",
    "tf_4h": "4 ساعات",
    "tf_1d": "يوم",
    "tf_1mo": "شهر",
    "tf_1y": "سنة",
}


def build_timeframe_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        [InlineKeyboardButton(label, callback_data=key)]
        for key, label in TIMEFRAMES.items()
    ]
    return InlineKeyboardMarkup(buttons)


# ------------------------------------------------------------------
# أوامر البوت
# ------------------------------------------------------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "أهلاً بيك 👋\n\n"
        "ابعتلي *سكرين شوت* لشارت الشموع اليابانية لأي سهم، "
        "وهحدد لك منطقة الدخول، وقف الخسارة، ومنطقة الخروج.\n\n"
        "قبل ما تبعت الصورة، اختار الفريم الزمني للشارت:"
    )
    await update.message.reply_text(
        text, reply_markup=build_timeframe_keyboard(), parse_mode="Markdown"
    )


async def timeframe_chosen(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    tf_label = TIMEFRAMES.get(query.data, "غير محدد")
    context.user_data["timeframe"] = tf_label
    await query.edit_message_text(
        f"تمام ✅ الفريم المختار: *{tf_label}*\n\n"
        "دلوقتي ابعتلي صورة الشارت (سكرين شوت) عشان أبدأ التحليل.",
        parse_mode="Markdown",
    )


async def change_timeframe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "اختار الفريم الزمني للشارت اللي هتبعته:",
        reply_markup=build_timeframe_keyboard(),
    )


# ------------------------------------------------------------------
# استقبال الصورة وتحليلها
# ------------------------------------------------------------------
async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    timeframe = context.user_data.get("timeframe")
    if not timeframe:
        await update.message.reply_text(
            "من فضلك اختار الفريم الزمني أولاً بالأمر /timeframe ثم ابعت الصورة."
        )
        return

    processing_msg = await update.message.reply_text("⏳ بحلل الشارت دلوقتي...")

    try:
        # تنزيل الصورة بأعلى دقة متاحة
        photo = update.message.photo[-1]
        tg_file = await photo.get_file()
        file_bytes = BytesIO()
        await tg_file.download_to_memory(out=file_bytes)
        image_b64 = base64.standard_b64encode(file_bytes.getvalue()).decode("utf-8")

        analysis_text = analyze_chart(image_b64, timeframe)

        await processing_msg.edit_text(analysis_text, parse_mode="Markdown")

    except Exception as exc:  # noqa: BLE001
        logger.exception("فشل تحليل الصورة")
        await processing_msg.edit_text(
            "❌ حصل خطأ أثناء تحليل الصورة. جرّب تاني أو ابعت صورة أوضح.\n"
            f"تفاصيل تقنية: {exc}"
        )


def analyze_chart(image_b64: str, timeframe: str) -> str:
    """يبعت الصورة لموديل Claude Vision ويرجع تحليل منسق."""

    system_prompt = (
        "أنت محلل فني لأسواق الأسهم متخصص في قراءة شارتات الشموع اليابانية "
        "(Candlestick Charts) من الصور. مهمتك تحليل الصورة المرسلة فقط، "
        "وتحديد ثلاث مناطق سعرية بناءً على الشموع والدعوم والمقاومات الظاهرة "
        "في الصورة:\n"
        "1) منطقة الدخول (Entry Zone)\n"
        "2) منطقة وقف الخسارة (Stop Loss)\n"
        "3) منطقة الخروج / جني الأرباح (Take Profit)\n\n"
        "لو الأرقام مش واضحة في الصورة (محورش أسعار مكتوبة)، اعتمد على "
        "النسب التقريبية للشموع الظاهرة ووضّح إن الأرقام تقريبية. "
        "لو الصورة مش واضحة كفاية للتحليل، قول كده صراحة بدل ما تخمن. "
        "رد دايمًا بالعربية، بصيغة منظمة وواضحة، وابدأ الرد بتنويه قصير إن "
        "ده مش نصيحة استثمارية."
    )

    user_prompt = (
        f"الفريم الزمني لهذا الشارت هو: {timeframe}.\n"
        "حلل الشموع اليابانية في الصورة وحدد:\n"
        "- منطقة الدخول المقترحة\n"
        "- منطقة وقف الخسارة\n"
        "- منطقة الخروج / جني الأرباح\n"
        "- سبب مختصر (نموذج شمعة، دعم/مقاومة، اتجاه عام) لكل منطقة\n"
        "رتب الإجابة في نقاط واضحة."
    )

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1000,
        system=system_prompt,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/jpeg",
                            "data": image_b64,
                        },
                    },
                    {"type": "text", "text": user_prompt},
                ],
            }
        ],
    )

    parts = [block.text for block in response.content if block.type == "text"]
    return "\n".join(parts) if parts else "تعذر الحصول على تحليل من الموديل."


# ------------------------------------------------------------------
# تشغيل البوت
# ------------------------------------------------------------------
def main():
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError("لازم تحدد TELEGRAM_BOT_TOKEN كمتغير بيئة.")
    if not ANTHROPIC_API_KEY:
        raise RuntimeError("لازم تحدد ANTHROPIC_API_KEY كمتغير بيئة.")

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("timeframe", change_timeframe))
    app.add_handler(CallbackQueryHandler(timeframe_chosen, pattern="^tf_"))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))

    logger.info("البوت شغال...")
    app.run_polling()


if __name__ == "__main__":
    main()
