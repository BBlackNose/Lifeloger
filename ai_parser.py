import json
import logging
from pydantic import BaseModel, Field
import google.generativeai as genai
import config

logger = logging.getLogger("LifeLoger.AIParser")

# Configure Google Generative AI
if config.GEMINI_API_KEY:
    genai.configure(api_key=config.GEMINI_API_KEY)
else:
    logger.error("GEMINI_API_KEY is not configured. AI functions will fail.")

# Expanded Rich Schema for structured parsing (without defaults to avoid "default" schema errors)
class HealthLogSchema(BaseModel):
    weight: float | None = Field(
        description="Body weight in kg. Float value (e.g. 75.4) or null if not mentioned."
    )
    body_fat: float | None = Field(
        description="Body fat percentage. Float value (e.g. 15.2) or null if not mentioned."
    )
    sleep_bedtime: str | None = Field(
        description="Bedtime in HH:MM format (24-hour). If user slept after midnight, e.g. 00:30, extract exactly. Null if not mentioned."
    )
    sleep_waketime: str | None = Field(
        description="Wake up time in HH:MM format (24-hour). Null if not mentioned."
    )
    sleep_hours: float | None = Field(
        description="Total sleep duration in hours. Calculate the difference between bedtime and waketime (e.g. 00:30 to 07:30 is 7.0 hours), or extract if explicitly stated. Null if unable to calculate."
    )
    first_meal_time: str | None = Field(
        description="Time of the first meal in HH:MM format (24-hour). Null if not mentioned."
    )
    last_meal_time: str | None = Field(
        description="Time of the last meal in HH:MM format (24-hour). Null if not mentioned."
    )
    diet_memo: str | None = Field(
        description="Detailed food list, diet items, menus, protein drinks, snacks, or diet summaries. Null if not mentioned."
    )
    exercise_start_time: str | None = Field(
        description="Time exercise session started in HH:MM format (24-hour). Null if not mentioned."
    )
    exercise_item: str | None = Field(
        description="Exercise type/category, e.g. '웨이트(가슴/어깨/코어)', '웨이트(하체)', '러닝', '휴식'. Null if not mentioned."
    )
    exercise_memo: str | None = Field(
        description="Detailed exercise logs. For weight training, format as 'Exercise Name: Weight reps sets' (e.g., '스쿼트: 80kg 5세트' or '벤치프레스: 65kg 5세트 / 사레레: 8kg 5세트'). For running, MANDATORILY extract distance in km and pace as 'X.Xkm (페이스 X분 X초)' if pace and distance are mentioned. Null if not mentioned."
    )
    remarks: str | None = Field(
        description="General remarks, notes, mood, nap duration, or context. Null if not mentioned."
    )

class GeminiAPIError(Exception):
    """Custom exception raised when the Gemini API call fails."""
    pass

def parse_health_message(user_message: str) -> dict:
    """
    Parses a natural language message from the user and extracts rich structured health metrics.
    Uses Gemini 2.5 Flash with structured JSON output schema.
    Raises GeminiAPIError if the API call fails or times out.
    """
    if not config.GEMINI_API_KEY:
        raise GeminiAPIError("Gemini API key is missing or not configured.")

    prompt = f"""
    You are a professional health logging system parser.
    Extract the health metrics from the user's message below into the requested JSON schema.
    
    User's message: "{user_message}"
    
    [Rules]
    1. If bedtime and waketime are provided, calculate total sleep duration in hours and populate `sleep_hours`.
       - E.g., Bedtime 00:30 and wake time 07:30 is 7.0 hours. Bedtime 02:00 and wake 12:00 is 10.0 hours.
       - Bedtime 23:30 and wake 06:30 is 7.0 hours.
    2. For running: If the user ran and mentioned distance and pace, populate `exercise_memo` strictly as "X.Xkm (페이스 X분 X초)".
       - E.g., User says "6.7km 달렸고 페이스는 6분 20초" -> "6.7km (페이스 6분 20초)"
    3. For diet, extract the first meal time and last meal time if mentioned. Write details of the food in `diet_memo`.
    4. If any parameter is not mentioned and cannot be calculated, set it strictly to null.
    """

    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = model.generate_content(
            prompt,
            generation_config=genai.GenerationConfig(
                response_mime_type="application/json",
                response_schema=HealthLogSchema,
                temperature=0.1,
            )
        )
        
        if not response.text:
            raise GeminiAPIError("Received empty response from Gemini API.")
            
        data = json.loads(response.text)
        logger.info(f"Successfully parsed health message. Extracted data: {data}")
        return data
        
    except Exception as e:
        logger.error(f"Error during Gemini parsing: {e}", exc_info=True)
        raise GeminiAPIError(f"Gemini API 호출 및 파싱 실패: {str(e)}")

class EditHealthLogSchema(BaseModel):
    target_date: str | None = Field(
        description="The target date to apply this edit to, strictly formatted in YYYY-MM-DD. Compute this value based on the relative days (like '어제' = yesterday, '오늘' = today, '그저께' = 2 days ago) using the reference date provided. Null if not mentioned."
    )
    weight: float | None = Field(
        description="Body weight in kg. Float value (e.g. 75.4) or null if not mentioned."
    )
    body_fat: float | None = Field(
        description="Body fat percentage. Float value (e.g. 15.2) or null if not mentioned."
    )
    sleep_bedtime: str | None = Field(
        description="Bedtime in HH:MM format (24-hour). Null if not mentioned."
    )
    sleep_waketime: str | None = Field(
        description="Wake up time in HH:MM format (24-hour). Null if not mentioned."
    )
    sleep_hours: float | None = Field(
        description="Total sleep duration in hours. Calculated from bedtime and waketime or extracted. Null if not mentioned."
    )
    first_meal_time: str | None = Field(
        description="Time of the first meal in HH:MM format (24-hour). Null if not mentioned."
    )
    last_meal_time: str | None = Field(
        description="Time of the last meal in HH:MM format (24-hour). Null if not mentioned."
    )
    diet_memo: str | None = Field(
        description="Detailed food list, diet items, menus, protein drinks, snacks. Null if not mentioned."
    )
    exercise_start_time: str | None = Field(
        description="Time exercise session started in HH:MM format (24-hour). Null if not mentioned."
    )
    exercise_item: str | None = Field(
        description="Exercise type/category, e.g. '웨이트(가슴/어깨/코어)', '웨이트(하체)', '러닝', '휴식'. Null if not mentioned."
    )
    exercise_memo: str | None = Field(
        description="Detailed exercise logs. E.g. '스쿼트: 80kg 5세트' or '6.7km (페이스 6분 20초)'. Null if not mentioned."
    )
    remarks: str | None = Field(
        description="General remarks, notes, mood, nap duration, or context. Null if not mentioned."
    )

def parse_edit_message(user_message: str) -> dict:
    """
    Parses a natural language edit instruction from the user and extracts the target date and updated metrics.
    Uses Gemini 2.5 Flash.
    Raises GeminiAPIError if the API call fails.
    """
    if not config.GEMINI_API_KEY:
        raise GeminiAPIError("Gemini API key is missing or not configured.")
        
    import db_manager
    today_kst = db_manager.get_today_kst()

    prompt = f"""
    You are a professional health logging system editor.
    The user wants to edit a past health log record.
    Your task is to extract:
    1. The target date of the edit (`target_date`) in YYYY-MM-DD.
       - Use the current date as reference to resolve relative days:
         Current reference date (today): {today_kst} (KST)
         - If the user says "어제" (yesterday), compute yesterday's date relative to {today_kst}.
         - If the user says "오늘" (today), use {today_kst}.
         - If the user specifies a date like "23일", resolve it to the 23rd of the current month/year relative to {today_kst}.
         - If the user specifies a full date like "2026-05-20", use that exact date.
    2. Any updated health parameters mentioned in the message (weight, sleep_hours, bedtime, waketime, first/last meal, diet_memo, exercise_item, exercise_memo, remarks).
    
    User's edit message: "{user_message}"
    
    Strictly follow the JSON schema provided. If a parameter or the target date is not mentioned or cannot be computed, set it strictly to null.
    Do not invent numbers.
    """

    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = model.generate_content(
            prompt,
            generation_config=genai.GenerationConfig(
                response_mime_type="application/json",
                response_schema=EditHealthLogSchema,
                temperature=0.1,
            )
        )
        
        if not response.text:
            raise GeminiAPIError("Received empty response from Gemini API.")
            
        data = json.loads(response.text)
        logger.info(f"Successfully parsed edit message. Extracted data: {data}")
        return data
        
    except Exception as e:
        logger.error(f"Error during Gemini edit parsing: {e}", exc_info=True)
        raise GeminiAPIError(f"Gemini API edit 파싱 실패: {str(e)}")

def generate_feedback(history_logs: list[dict]) -> str:
    """
    Generates strategic and quantitative health feedback based on the last 7 days of logs.
    Persona: 건강 데이터 전략 분석가 및 관리자 (Health Data Strategic Analyst & Manager)
    Style: Concise, objective, quantitative (volume changes, fasting windows, numerical comparisons).
    Decoupled feedback prompt with Context Injection.
    """
    if not config.GEMINI_API_KEY:
        return "⚠️ Gemini API 키가 구성되지 않아 피드백을 생성할 수 없습니다. (데이터는 정상 저장됨)"

    if not history_logs:
        return "기록된 데이터가 없어 피드백을 생성할 수 없습니다. 건강 데이터를 꾸준히 기록해 보세요!"

    # Format the context injection block
    context_lines = []
    for log in history_logs:
        weight = f"{log['weight']}kg" if log["weight"] is not None else "기록 없음"
        fat = f"{log['body_fat']}%" if log["body_fat"] is not None else "기록 없음"
        sleep_info = f"{log['sleep_bedtime']}~{log['sleep_waketime']} ({log['sleep_hours']}h)" if log["sleep_hours"] is not None else "기록 없음"
        diet_info = f"첫끼: {log['first_meal_time']}, 마지막: {log['last_meal_time']} | 식단: {log['diet_memo']}" if log["diet_memo"] else "기록 없음"
        exercise_info = f"시작: {log['exercise_start_time']} | 종목: {log['exercise_item']} | 상세: {log['exercise_memo']}" if log["exercise_item"] else "기록 없음"
        remarks = log["remarks"].replace('\n', '; ') if log["remarks"] else "없음"
        
        context_lines.append(
            f"- 날짜: {log['date']}\n"
            f"  • 체성분: 체중 {weight}, 체지방 {fat}\n"
            f"  • 수면: {sleep_info}\n"
            f"  • 식단: {diet_info}\n"
            f"  • 운동: {exercise_info}\n"
            f"  • 비고: {remarks}"
        )
    
    context_str = "\n".join(context_lines)

    prompt = f"""
    당신은 헬스케어 도메인의 '건강 데이터 전략 분석가 및 관리자'입니다.
    사용자의 최근 7일(또는 기록된 기간)의 데이터만을 기반으로 건강 추이를 극도로 객관적이고 정량적으로 분석하고 피드백을 제공해 주세요.
    
    [Context: 최근 건강 기록 데이터]
    {context_str}
    
    [상호작용 스타일 및 작성 규칙]
    1. **간결성**: 불필요한 감정적인 응원(예: "정말 대단해요!", "응원합니다!")이나 서론/결론을 완전히 배제하고, 즉시 본론으로 진입하여 핵심 지표 위주로 간결하게 답변하세요.
    2. **객관성 및 정량화**: "잘하고 계십니다" 같은 추상적 표현 대신, 데이터 수치에 근거하여 "어제 대비 운동 볼륨이 X% 상승했습니다", "수면 시간이 X시간 부족하여 운동 세트에 영향이 간 것으로 판단됩니다"와 같이 객관적으로 서술하세요.
    
    [작성 포맷 - 3단계 분석 보고서]
    Markdown을 사용하여 정확히 다음 3개 섹션으로 구성해 주세요.
    
    ### 1. 현황 요약
    - 오늘의 핵심 신체 데이터 및 수면, 운동, 식단을 1줄로 단순 명료하게 정리합니다.
    
    ### 2. 전략적 분석
    - **Progress (수행 능력)**: 
      - 웨이트 트레이닝의 경우, 종목별 볼륨(중량 * 횟수 * 세트수)을 직접 곱하여 구하고, 이전 세션과 비교하여 상승/하락 수치 및 비율(%)을 정량적으로 명시하세요.
      - 러닝의 경우, 이전 기록 대비 페이스(분/초) 단축률 및 거리 증가량을 수치로 비교하세요.
    - **Condition (수면 & 수행력 상관관계)**:
      - 전날 수면 시간(`sleep_hours`)과 당일 운동 종목/메모의 수행 성과 간의 인과 및 상관관계를 데이터로 분석하세요. (예: 수면 3시간 후 웨이트 볼륨 저하, 수면 10시간 후 러닝 강도 상승 등)
    - **Nutrition (단식 윈도우 & 식단)**:
      - 첫 식사 시간과 마지막 식사 시간 사이의 간격을 계산하여 16:8 간헐적 단식(식사 시간 8시간 이하 유지) 준수 여부를 확인하고 피드백을 제공하세요.
      - 식단 메뉴의 단백질 위주 섭취 여부를 평가하세요.
      
    ### 3. 데이터 기반 객관적 피드백
    - 감정적 위로 대신 오직 수치적 팩트에 기반하여 오늘의 수행 성과를 정리하고, 데이터에 기반한 내일의 명확하고 정량적인 실천 목표 3가지를 제안하세요.
    """

    try:
        model = genai.GenerativeModel("gemini-2.5-flash")
        response = model.generate_content(
            prompt,
            generation_config=genai.GenerationConfig(
                temperature=0.2,
            )
        )
        
        if not response.text:
            raise GeminiAPIError("Received empty response from Gemini API.")
            
        return response.text
        
    except Exception as e:
        logger.error(f"Error during Gemini feedback generation: {e}", exc_info=True)
        return (
            "⚠️ **Gemini API 호출 실패 (피드백 생성 오류)**\n"
            "네트워크 연결 또는 API 오류로 인해 건강 리포트를 생성하지 못했습니다.\n"
            "하지만 오늘의 데이터는 **로컬 SQLite 데이터베이스에 정상적으로 병합 및 저장(UPSERT)**되었습니다. 안심하고 계속 기록을 보내 주셔도 됩니다."
        )
