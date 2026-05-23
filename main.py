import asyncio
import logging
import sys
import re
from io import BytesIO
from datetime import datetime, timedelta, timezone

# Configure matplotlib to run headless (no UI window)
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode, ChatAction
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    Message, 
    CallbackQuery, 
    InlineKeyboardMarkup, 
    InlineKeyboardButton, 
    BufferedInputFile
)

import config
import db_manager
import ai_parser

# Logger setup
logger = logging.getLogger("LifeLoger.Main")

# Initialize Bot and Dispatcher
bot = Bot(
    token=config.TELEGRAM_TOKEN or "",
    default=DefaultBotProperties(parse_mode=ParseMode.MARKDOWN)
)
dp = Dispatcher()

# Temporary in-memory storage for parsed logs awaiting user confirmation
# Maps status_message_id (int) -> parsed_data (dict)
pending_logs = {}

def format_log_metrics(log: dict) -> str:
    """Formats a database row/dict into a visually clean markdown list with emoticons."""
    lines = []
    
    # 1. Body Composition (⚖️)
    weight_str = f"**{log['weight']}kg**" if log['weight'] is not None else "기록 없음"
    fat_str = f"**{log['body_fat']}%**" if log['body_fat'] is not None else "기록 없음"
    if log['weight'] is not None or log['body_fat'] is not None:
        lines.append(f"⚖️ **체성분**: 체중 {weight_str} | 체지방률 {fat_str}")
    else:
        lines.append("⚖️ **체성분**: 기록 없음")

    # 2. Sleep (🛌)
    if log['sleep_hours'] is not None:
        bedtime = log['sleep_bedtime'] or "?"
        waketime = log['sleep_waketime'] or "?"
        lines.append(f"🛌 **수면**: {bedtime} ~ {waketime} (총 **{log['sleep_hours']}시간**)")
    else:
        lines.append("🛌 **수면**: 기록 없음")
        
    # 3. Diet (🍽️)
    first_meal = log['first_meal_time'] or "?"
    last_meal = log['last_meal_time'] or "?"
    if log['diet_memo']:
        indented_diet = "\n".join(f"  • {line}" for line in log['diet_memo'].strip().split("\n"))
        lines.append(f"🍽️ **식단** (식사창: {first_meal} ~ {last_meal}):\n{indented_diet}")
    else:
        lines.append("🍽️ **식단**: 기록 없음")
        
    # 4. Exercise (🏋️)
    item = log['exercise_item'] or "기록 없음"
    start_time = f" (시작: {log['exercise_start_time']})" if log['exercise_start_time'] else ""
    if log['exercise_memo']:
        indented_exercise = "\n".join(f"  • {line}" for line in log['exercise_memo'].strip().split("\n"))
        lines.append(f"🏋️ **운동** - {item}{start_time}:\n{indented_exercise}")
    else:
        lines.append(f"🏋️ **운동**: {item}{start_time}")
        
    # 5. Remarks (📝)
    if log['remarks']:
        indented_remarks = "\n".join(f"  • {line}" for line in log['remarks'].strip().split("\n"))
        lines.append(f"📝 **비고**:\n{indented_remarks}")
        
    return "\n".join(lines)

def get_confirmation_keyboard() -> InlineKeyboardMarkup:
    """Returns an inline keyboard with Save and Cancel buttons."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ 저장", callback_data="log_confirm"),
            InlineKeyboardButton(text="❌ 취소", callback_data="log_cancel")
        ]
    ])

# 1. Start Command Handler
@dp.message(CommandStart())
async def command_start_handler(message: Message) -> None:
    """Welcomes the user and explains the bot's architecture and commands."""
    user_id = message.from_user.id
    if not config.is_user_allowed(user_id):
        await handle_unauthorized(message)
        return

    welcome_text = (
        f"👋 안녕하세요, **{message.from_user.first_name}**님!\n"
        "**건강 데이터 전략 분석가 및 관리자** (LifeLoger V3) 입니다.\n\n"
        "이 시스템은 불필요한 감성적 응원을 배제하고 오직 **정량화된 데이터 팩트**를 기반으로 수면, 식단, 운동, 체성분을 관리합니다.\n\n"
        "### 🏃 사용 방법\n"
        "평소 대화하듯 자유롭게 기록해 보세요!\n"
        "📝 *예시*: \"오늘 74.8kg. 수면 2시-10시. 첫끼 그릭요거트 12시, 마지막 식사 6시 돼지국밥. 6.7km 러닝 뛰었고 페이스 6분 20초 나왔어.\"\n\n"
        "### 📊 명령어 목록\n"
        "/today - 오늘 기록 확인 (Gemini 호출 없음, 실시간 DB 조회)\n"
        "/summary - 최근 7일 건강 통계 및 AI 전략 분석 보고서 조회\n"
        "/edit [수정내용] - 과거 기록 NLP 수정 (예: `/edit 어제 몸무게 74kg으로 수정`)\n"
        "/delete [YYYY-MM-DD] - 특정 날짜 기록 완벽 삭제 (예: `/delete 2026-05-20`)\n"
        "/graph [항목] [기간] - 건강 지표 트렌드 시각화 차트 전송 (예: `/graph weight 30`, `/graph sleep 14`)\n"
        "  • *지원 항목*: `weight` (체중), `body_fat` (체지방), `sleep` (수면)\n"
        "/start - 도움말 조회"
    )
    await message.answer(welcome_text)

# 2. Today Command Handler
@dp.message(Command("today"))
async def command_today_handler(message: Message) -> None:
    """Fetches today's KST health record from SQLite and displays it immediately (No Gemini API call)."""
    user_id = message.from_user.id
    if not config.is_user_allowed(user_id):
        await handle_unauthorized(message)
        return

    today_str = db_manager.get_today_kst()
    try:
        # Fetch today's log by pulling a 1-day summary
        history = await db_manager.get_summary_data(1)
        
        today_log = None
        for log in history:
            if log["date"] == today_str:
                today_log = log
                break
                
        if not today_log:
            await message.answer("오늘 아직 기록이 없습니다. 📝\n새로운 대화를 입력해 오늘의 첫 건강 일지를 기록해 보세요!")
            return
            
        formatted_metrics = format_log_metrics(today_log)
        await message.answer(
            f"📅 **오늘의 건강 기록 ({today_str} KST)**\n\n"
            f"{formatted_metrics}"
        )
    except Exception as e:
        logger.error(f"Error in today command handler: {e}", exc_info=True)
        await message.answer(f"❌ 오늘 기록 조회 중 오류가 발생했습니다: `{str(e)}`")

# 3. Delete Command Handler
@dp.message(Command("delete"))
async def command_delete_handler(message: Message) -> None:
    """Deletes a health record by its YYYY-MM-DD KST date."""
    user_id = message.from_user.id
    if not config.is_user_allowed(user_id):
        await handle_unauthorized(message)
        return

    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer(
            "⚠️ 삭제할 날짜를 입력해 주세요.\n"
            "사용법: `/delete [YYYY-MM-DD]` (예: `/delete 2026-05-20`)"
        )
        return

    date_str = args[1].strip()
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", date_str):
        await message.answer("⚠️ 올바른 날짜 형식으로 입력해 주세요. (예: `2026-05-20`)")
        return

    try:
        deleted = await db_manager.delete_log(date_str)
        if deleted:
            await message.answer(f"✅ **{date_str}**의 건강 기록이 성공적으로 삭제되었습니다.")
        else:
            await message.answer(f"❌ **{date_str}**의 기록이 존재하지 않아 삭제할 수 없습니다.")
    except Exception as e:
        logger.error(f"Error in delete command: {e}", exc_info=True)
        await message.answer(f"❌ 기록 삭제 중 오류가 발생했습니다: `{str(e)}`")

# 4. Edit Command Handler
@dp.message(Command("edit"))
async def command_edit_handler(message: Message) -> None:
    """Parses relative or absolute natural language instructions using Gemini, then edits the past log."""
    user_id = message.from_user.id
    if not config.is_user_allowed(user_id):
        await handle_unauthorized(message)
        return

    args = message.text.split(maxsplit=1)
    if len(args) < 2:
        await message.answer(
            "⚠️ 수정할 날짜와 내용을 입력해 주세요.\n"
            "사용법: `/edit [내용]` (예: `/edit 어제 몸무게 74kg으로 수정`, `/edit 2026-05-20 수면 8시간으로 수정`)"
        )
        return

    instruction = args[1].strip()
    await bot.send_chat_action(chat_id=message.chat.id, action=ChatAction.TYPING)
    status_msg = await message.answer("🔄 **기록 수정 구문 분석 중...**\nGemini AI가 수정 대상 날짜와 항목을 식별하고 있습니다.")

    try:
        # Call Gemini Edit parser
        parsed = ai_parser.parse_edit_message(instruction)
        
        target_date = parsed.get("target_date")
        if not target_date:
            await status_msg.edit_text(
                "❌ **수정 실패: 날짜 파악 불가**\n\n"
                "수정 요청에서 명확한 수정 대상 날짜(예: 어제, 오늘, 23일, 2026-05-20)를 식별할 수 없습니다. "
                "날짜 표현을 정확하게 포함하여 다시 입력해 주세요."
            )
            return

        # Perform merge-upsert
        saved_log = await db_manager.upsert_log(
            date_str=target_date,
            weight=parsed.get("weight"),
            body_fat=parsed.get("body_fat"),
            sleep_bedtime=parsed.get("sleep_bedtime"),
            sleep_waketime=parsed.get("sleep_waketime"),
            sleep_hours=parsed.get("sleep_hours"),
            first_meal_time=parsed.get("first_meal_time"),
            last_meal_time=parsed.get("last_meal_time"),
            diet_memo=parsed.get("diet_memo"),
            exercise_start_time=parsed.get("exercise_start_time"),
            exercise_item=parsed.get("exercise_item"),
            exercise_memo=parsed.get("exercise_memo"),
            remarks=parsed.get("remarks")
        )

        await status_msg.edit_text(
            f"✅ **기록 수정 완료 ({saved_log['date']} KST)**\n\n"
            f"{format_log_metrics(saved_log)}"
        )

    except Exception as e:
        logger.error(f"Error in edit command: {e}", exc_info=True)
        await status_msg.edit_text(f"❌ **수정 처리 실패**: `{str(e)}`")

# 5. Graph Command Handler
@dp.message(Command("graph"))
async def command_graph_handler(message: Message) -> None:
    """Generates a line chart for the specified item and duration using matplotlib and sends it to the user."""
    user_id = message.from_user.id
    if not config.is_user_allowed(user_id):
        await handle_unauthorized(message)
        return

    # Parse args
    args = message.text.split()
    item = "weight"
    days = 30

    if len(args) >= 2:
        item = args[1].lower().strip()
    if len(args) >= 3:
        try:
            days = int(args[2].strip())
        except ValueError:
            await message.answer("⚠️ 기간(일수)은 양의 정수로 입력해 주세요. 예: `/graph weight 30`")
            return

    # Validate item
    if item not in ["weight", "body_fat", "sleep"]:
        await message.answer(
            "⚠️ 지원하지 않는 시각화 지표입니다.\n"
            "지원되는 항목: `weight` (체중), `body_fat` (체지방률), `sleep` (수면시간)"
        )
        return

    await bot.send_chat_action(chat_id=message.chat.id, action=ChatAction.UPLOAD_PHOTO)
    status_msg = await message.answer(f"📊 최근 {days}일 건강 기록 트렌드 그래프를 생성하고 있습니다...")

    try:
        # Fetch N days of data from the database
        history = await db_manager.get_summary_data(days)
        
        # Map item to DB keys, labels, and units
        field_map = {
            "weight": ("weight", "체중", "kg"),
            "body_fat": ("body_fat", "체지방률", "%"),
            "sleep": ("sleep_hours", "수면시간", "h")
        }
        db_field, item_korean, item_unit = field_map[item]

        # Extract values
        dates = []
        values = []
        
        for log in history:
            val = log[db_field]
            if val is not None:
                # Use MM-DD format for x-axis readability
                dates.append(log["date"][5:])
                values.append(val)

        if not values:
            await status_msg.edit_text(
                f"❌ **시각화 데이터 부족**\n\n"
                f"최근 {days}일 동안 기록된 **{item_korean}** 수치 데이터가 존재하지 않습니다. "
                "먼저 건강 지표를 기록해 주시기 바랍니다."
            )
            return

        # Plot the chart
        plt.figure(figsize=(10, 5))
        plt.rcParams['font.family'] = 'Malgun Gothic'
        plt.rcParams['axes.unicode_minus'] = False

        # Visual styling
        plt.plot(dates, values, marker='o', linestyle='-', color='#0078FF', linewidth=2.5, markersize=6)
        plt.title(f"📈 {item_korean} 트렌드 요약 (최근 {days}일)", fontsize=14, fontweight='bold', pad=15)
        plt.xlabel("날짜 (MM-DD)", fontsize=11, labelpad=10)
        plt.ylabel(f"{item_korean} ({item_unit})", fontsize=11, labelpad=10)
        plt.grid(True, linestyle='--', alpha=0.5)
        plt.xticks(rotation=45)
        plt.tight_layout()

        # Save chart in-memory as bytes
        buffer = BytesIO()
        plt.savefig(buffer, format='png', dpi=150)
        buffer.seek(0)
        plt.close()

        # Send photo to Telegram
        photo = BufferedInputFile(buffer.getvalue(), filename="health_trend.png")
        await status_msg.delete()
        await message.answer_photo(
            photo=photo, 
            caption=f"📊 최근 {days}일간의 **{item_korean}** 변동 트렌드 시각화 리포트입니다."
        )

    except Exception as e:
        logger.error(f"Error generating graph: {e}", exc_info=True)
        await status_msg.edit_text(f"❌ **그래프 생성 실패**: `{str(e)}`")

# 6. Summary/Feedback Command Handler
@dp.message(Command("summary", "feedback"))
async def command_summary_handler(message: Message) -> None:
    """Fetches the past 7 days of logs and generates feedback without creating a new log entry."""
    user_id = message.from_user.id
    if not config.is_user_allowed(user_id):
        await handle_unauthorized(message)
        return

    # Indicate activity
    await bot.send_chat_action(chat_id=message.chat.id, action=ChatAction.TYPING)
    status_msg = await message.answer("📊 데이터베이스에서 최근 7일 건강 데이터를 불러와 AI 분석 중입니다...")

    try:
        # Fetch last 7 days of logs (including today)
        history = await db_manager.get_summary_data(7)
        
        if not history:
            await status_msg.edit_text(
                "❌ **분석할 데이터가 없습니다**\n\n"
                "최근 7일간 저장된 건강 기록이 없습니다. 자유롭게 첫 건강 기록 메시지를 보내 기록을 시작해 보세요!"
            )
            return

        # Generate Context Injected Feedback
        feedback = ai_parser.generate_feedback(history)
        
        # Calculate summary statistics for the user
        valid_sleeps = [h["sleep_hours"] for h in history if h["sleep_hours"] is not None]
        valid_weights = [h["weight"] for h in history if h["weight"] is not None]
        valid_fats = [h["body_fat"] for h in history if h["body_fat"] is not None]
        
        # Fasting calculation helper
        fasting_windows = []
        for h in history:
            if h["first_meal_time"] and h["last_meal_time"]:
                try:
                    fmt = "%H:%M"
                    t1 = datetime.strptime(h["first_meal_time"], fmt)
                    t2 = datetime.strptime(h["last_meal_time"], fmt)
                    delta = (t2 - t1).total_seconds() / 3600.0
                    if delta < 0:
                        delta += 24.0
                    fasting_windows.append(delta)
                except Exception:
                    pass

        stats_text = (
            f"📅 **점검 대상**: 최근 {len(history)}일간의 기록\n"
            f"💤 **평균 수면 시간**: {round(sum(valid_sleeps)/len(valid_sleeps), 1) if valid_sleeps else '기록 없음'}시간\n"
            f"⚖️ **평균 몸무게**: {round(sum(valid_weights)/len(valid_weights), 2) if valid_weights else '기록 없음'}kg\n"
            f"📉 **평균 체지방률**: {round(sum(valid_fats)/len(valid_fats), 1) if valid_fats else '기록 없음'}%\n"
            f"🍽️ **평균 식사 창**: {round(sum(fasting_windows)/len(fasting_windows), 1) if fasting_windows else '기록 없음'}시간 (16:8 기준 8시간 이하 권장)\n\n"
            f"---\n\n"
        )
        
        response_text = (
            f"📊 **정기 대시보드 점검 리포트 (KST)**\n\n"
            f"{stats_text}"
            f"{feedback}"
        )
        await status_msg.edit_text(response_text)
        
    except Exception as e:
        logger.error(f"Error in summary generation handler: {e}", exc_info=True)
        await status_msg.edit_text(
            f"❌ **건강 분석 실패**\n"
            f"요약을 로드하는 중 오류가 발생했습니다: {str(e)}"
        )

# 7. Inline Confirmation Callback Handlers
@dp.callback_query(F.data == "log_confirm")
async def process_confirm(callback: CallbackQuery):
    """Callback when the user confirms the parsed metrics. Saves to SQLite and produces feedback."""
    status_msg_id = callback.message.message_id
    parsed_data = pending_logs.get(status_msg_id)
    
    if not parsed_data:
        await callback.answer("⏳ 만료되었거나 임시 데이터가 존재하지 않는 세션입니다.", show_alert=True)
        await callback.message.edit_text("❌ 저장 대기 시간이 만료되어 저장이 취소되었습니다. 다시 작성해 주세요.")
        return
        
    # Indicate loading state
    await callback.message.edit_text("💾 **기록 데이터베이스 머지 및 저장 중...**")
    
    # Perform database upsert (calculated on today's KST date)
    today_kst = db_manager.get_today_kst()
    try:
        saved_log = await db_manager.upsert_log(
            date_str=today_kst,
            weight=parsed_data.get("weight"),
            body_fat=parsed_data.get("body_fat"),
            sleep_bedtime=parsed_data.get("sleep_bedtime"),
            sleep_waketime=parsed_data.get("sleep_waketime"),
            sleep_hours=parsed_data.get("sleep_hours"),
            first_meal_time=parsed_data.get("first_meal_time"),
            last_meal_time=parsed_data.get("last_meal_time"),
            diet_memo=parsed_data.get("diet_memo"),
            exercise_start_time=parsed_data.get("exercise_start_time"),
            exercise_item=parsed_data.get("exercise_item"),
            exercise_memo=parsed_data.get("exercise_memo"),
            remarks=parsed_data.get("remarks")
        )
    except Exception as e:
        logger.error(f"Failed to save log in SQLite callback: {e}", exc_info=True)
        await callback.message.edit_text(
            f"❌ **데이터베이스 저장 실패**\n"
            f"기록을 로컬 SQLite 데이터베이스에 쓰는 동안 오류가 발생했습니다:\n`{str(e)}`"
        )
        if status_msg_id in pending_logs:
            del pending_logs[status_msg_id]
        return

    await callback.message.edit_text("💾 **저장 완료! 최근 7일 코칭 분석 주입 중...**")

    # Fetch last 7 days from SQLite (including today's updated log)
    try:
        history = await db_manager.get_summary_data(7)
    except Exception as e:
        logger.error(f"Failed to query DB summary in callback: {e}", exc_info=True)
        await callback.message.edit_text(
            f"✅ **오늘의 기록 완료 (분석 조회 오류)**\n\n"
            f"{format_log_metrics(saved_log)}\n\n"
            f"---\n"
            f"⚠️ 최근 7일 내역 조회 중 오류가 발생하여 피드백을 표시할 수 없습니다: `{str(e)}`"
        )
        if status_msg_id in pending_logs:
            del pending_logs[status_msg_id]
        return

    # Generate feedback (Context Injection)
    feedback_text = ai_parser.generate_feedback(history)
    
    # Formulate and send consolidated response
    consolidated_response = (
        f"✅ **기록 완료 ({saved_log['date']} KST)**\n\n"
        f"{format_log_metrics(saved_log)}\n\n"
        f"---\n\n"
        f"{feedback_text}"
    )

    try:
        await callback.message.edit_text(consolidated_response)
    except Exception as e:
        logger.error(f"Failed to edit consolidated message: {e}", exc_info=True)
        await bot.send_message(chat_id=callback.message.chat.id, text=consolidated_response)

    # Clean up pending cache
    if status_msg_id in pending_logs:
        del pending_logs[status_msg_id]
        
    await callback.answer("저장되었습니다!")

@dp.callback_query(F.data == "log_cancel")
async def process_cancel(callback: CallbackQuery):
    """Callback when the user cancels the save."""
    status_msg_id = callback.message.message_id
    if status_msg_id in pending_logs:
        del pending_logs[status_msg_id]
        
    await callback.message.edit_text("❌ 기록이 취소되었습니다.")
    await callback.answer("기록이 취소되었습니다.")

# 8. Handle Natural Language Logging
@dp.message(F.text)
async def message_logging_handler(message: Message) -> None:
    """
    Unified text message handler:
    1. Check authorization
    2. Show typing indicator
    3. Run Gemini 2.5 Flash parsing
    4. Format parsed data and show Inline Confirm/Cancel buttons (NO AUTO-SAVE)
    """
    user_id = message.from_user.id
    if not config.is_user_allowed(user_id):
        await handle_unauthorized(message)
        return

    # 1. Start action indicator
    await bot.send_chat_action(chat_id=message.chat.id, action=ChatAction.TYPING)
    status_msg = await message.answer("🔄 **기록 분석 중...**\nGemini 2.5가 수면/식단/운동/체성분 데이터를 정밀 파싱하고 있습니다.")

    # 2. Parsing text via Gemini (with exception handling)
    try:
        parsed_data = ai_parser.parse_health_message(message.text)
    except ai_parser.GeminiAPIError as e:
        logger.error(f"Failed to parse text: {e}")
        await status_msg.edit_text(
            f"❌ **Gemini AI 분석 실패**\n"
            f"대화 분석 중 API 에러가 발생했습니다:\n`{str(e)}`\n\n"
            f"💡 **팁**: 인터넷 연결 혹은 API 키 설정을 확인하신 후, 다시 시도해 주세요."
        )
        return

    # 3. Format and display confirmation inline keyboard
    formatted_metrics = format_log_metrics(parsed_data)
    response_text = (
        f"🔍 **AI 건강 파싱 결과 확인**\n\n"
        f"{formatted_metrics}\n\n"
        f"위 내용으로 데이터베이스에 저장하시겠습니까?"
    )

    await status_msg.edit_text(response_text, reply_markup=get_confirmation_keyboard())
    
    # Store parsed dict in the temporary pending cache mapped by the message id
    pending_logs[status_msg.message_id] = parsed_data

async def handle_unauthorized(message: Message) -> None:
    """Answers with a polite unauthorized message telling the user their ID."""
    user_id = message.from_user.id
    logger.warning(f"Blocking unauthorized message from ID={user_id}")
    unauthorized_text = (
        f"🔒 **접근 거부됨 (Unauthorized)**\n\n"
        f"이 봇은 개인용 건강 비동기 기록 시스템입니다.\n"
        f"보안상 사전 등록된 사용자만 사용할 수 있습니다.\n\n"
        f"관리자이시라면, 봇 폴더 안의 `.env` 파일에 아래 줄을 복사해 추가해 주세요:\n"
        f"`ALLOWED_USER_ID={user_id}`\n\n"
        f"설정 저장 후 봇을 재구동하시면 정상 작동합니다."
    )
    await message.answer(unauthorized_text)

# 9. Daily Reminder loop scheduler
async def reminder_loop():
    """Background task running KST-aware scheduler checks to alert users if today's log is missing."""
    logger.info("Daily reminder scheduler loop started.")
    last_reminder_date = None

    while True:
        try:
            today_kst = db_manager.get_today_kst()
            kst = timezone(timedelta(hours=9))
            now_kst = datetime.now(kst)

            # Fire reminder at REMINDER_HOUR, once per day
            if now_kst.hour == config.REMINDER_HOUR and last_reminder_date != today_kst:
                has_log = await db_manager.check_log_exists(today_kst)
                
                if not has_log:
                    logger.info(f"Firing daily reminders for date={today_kst}")
                    for user_id in config.ALLOWED_USER_IDS:
                        try:
                            await bot.send_message(
                                chat_id=user_id,
                                text="🔔 **오늘의 건강 기록 리마인더**\n\n오늘 건강 기록을 아직 안 하셨어요! 📝\n평소 대화하듯 편하게 오늘 식단, 수면, 운동 기록을 남겨보세요!"
                            )
                        except Exception as ue:
                            logger.error(f"Failed to send reminder to user {user_id}: {ue}")
                            
                # Lock alert to once per date
                last_reminder_date = today_kst

        except Exception as e:
            logger.error(f"Error in daily reminder loop: {e}", exc_info=True)

        # Poll every 60 seconds
        await asyncio.sleep(60)

# 10. Main Event Loop Execution
async def main() -> None:
    # Set up tables
    await db_manager.init_db()
    
    # Start the background reminder scheduler task
    asyncio.create_task(reminder_loop())
    
    logger.info("Starting aiogram polling bot with rich V3 extensions...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        logger.info("Bot stopped.")
