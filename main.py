from fastapi import FastAPI, UploadFile, File, Body
from fastapi.responses import JSONResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
import json, re
from typing import List, Dict, Any
from base64 import b64encode
from datetime import datetime
from fastapi import Body


app = FastAPI(title="Terraform LogViewer")
app.mount("/static", StaticFiles(directory="static"), name="static")

# Хранилище прочитанных логов
read_logs = set()
@app.post("/filter_logs_with_http")
async def filter_logs_with_http(from_date: str = Body(...), to_date: str = Body(...)):
    dt_from = datetime.fromisoformat(from_date)
    dt_to = datetime.fromisoformat(to_date)

    all_logs = [...]  

    filtered_logs = []
    for log in all_logs:
        timestamp = datetime.fromisoformat(extract_timestamp(log))
        if dt_from <= timestamp <= dt_to:
            # Проверяем наличие HTTP тел
            http_bodies = extract_http_bodies(log)
            if http_bodies:  # если есть хотя бы одно тело
                filtered_logs.append(log)  # добавляем весь лог целиком

    return {"logs": filtered_logs}


@app.get("/", response_class=HTMLResponse)
async def index():
    with open("templates/index.html", "r", encoding="utf-8") as f:
        html = f.read()
    return HTMLResponse(content=html)

@app.post("/filter_logs")
async def filter_logs(from_date: str = Body(...), to_date: str = Body(...)):
    dt_from=datetime.fromisoformat(from_date)
    dt_to=datetime.fromisoformat(to_date)

    all_logs = [...]

    filtered_logs=[
        log for log in all_logs
        if dt_from<=datetime.fromisoformat(log['timestamp'])<=dt_to
    ]
    return{"logs":filter_logs}


# ==== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ====
def extract_timestamp(log: Dict) -> str:
    if "@timestamp" in log:
        return log["@timestamp"]
    match = re.search(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}', log.get("@message", ""))
    return match.group(0) if match else "unknown"

def extract_level(log: Dict[str, Any]) -> str:
    level = log.get("@level", "")
    if isinstance(level, int): level = str(level)
    elif level is None: level = ""
    msg = log.get("@message", "").lower()
    if "error" in msg: return "ERROR"
    elif "warn" in msg: return "WARNING"
    elif "apply" in msg: return "APPLY"
    elif "plan" in msg: return "PLAN"
    return str(level).upper() if level else "INFO"

def extract_http_bodies(log: dict) -> dict:
    bodies = {}
    for field in ["tf_http_req_body", "tf_http_res_body"]:
        if field in log:
            try:
                bodies[field] = json.loads(log[field])
            except (json.JSONDecodeError, TypeError):
                bodies[field] = log[field]
    return bodies

def detect_sections(logs: List[Dict]) -> List[Dict]:
    sections = []
    current_section = None
    for log in logs:
        msg = log.get("@message", "").lower()
        if "starting plan operation" in msg or ("cli args" in msg and "plan" in msg):
            if current_section: current_section["end"] = extract_timestamp(log); sections.append(current_section)
            current_section = {"type": "plan", "start": extract_timestamp(log), "end": None}
        elif current_section and current_section["type"] == "plan" and ("plan:" in msg or "plan complete" in msg):
            current_section["end"] = extract_timestamp(log); sections.append(current_section); current_section = None
        elif "starting apply operation" in msg:
            if current_section: current_section["end"] = extract_timestamp(log); sections.append(current_section)
            current_section = {"type": "apply", "start": extract_timestamp(log), "end": None}
        elif current_section and current_section["type"] == "apply" and "apply complete" in msg:
            current_section["end"] = extract_timestamp(log); sections.append(current_section); current_section = None
    if current_section: current_section["end"] = extract_timestamp(logs[-1]); sections.append(current_section)
    return sections

def parse_logs(logs: List[Dict[str, Any]]) -> Dict[str, Any]:
    sections = detect_sections(logs)
    parsed = []
    for log in logs:
        parsed.append({
            "timestamp": extract_timestamp(log),
            "level": extract_level(log),
            "message": log.get("@message", ""),
            "http_bodies": extract_http_bodies(log)
        })
    return {"logs": parsed, "sections": sections}

def encode_key(timestamp: str, message: str) -> str:
    return b64encode(f"{timestamp}||{message}".encode()).decode()

def filter_unread_logs(parsed_logs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    result = []
    for log in parsed_logs:
        key = encode_key(log['timestamp'], log['message'])
        if key not in read_logs:
            result.append(log)
    return result


# ==== API ====
@app.post("/parse")
async def parse_log_file(file: UploadFile = File(...)):
    try:
        contents = await file.read()
        text = contents.decode("utf-8-sig")
        try:
            logs = json.loads(text)
            if not isinstance(logs, list): raise json.JSONDecodeError("Не массив объектов", text, 0)
        except json.JSONDecodeError:
            logs = [json.loads(line) for line in text.splitlines() if line.strip()]

        parsed = parse_logs(logs)
        parsed["logs"] = filter_unread_logs(parsed["logs"])
        return JSONResponse(content=parsed)
    except Exception as e:
        return JSONResponse(content={"error": str(e)}, status_code=400)

@app.post("/mark_read")
async def mark_log_as_read(log_key: str = Body(..., embed=True)):
    read_logs.add(log_key)
    return {"status": "ok", "marked": log_key}
