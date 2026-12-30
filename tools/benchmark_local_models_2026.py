#!/usr/bin/env python3
"""Real CPU-only LFM3 vs Qwen3.5 radiology shorthand bake-off.

Outputs raw model answers as well as deterministic, deliberately incomplete
consistency checks. Only a physician can judge clinical correctness.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from statistics import median

import psutil

SYSTEM = (
    "Ты — редактор протоколов МРТ и КТ на русском языке. "
    "Разверни телеграфные сокращения в одну полную медицинскую строку. "
    "Не добавляй и не удаляй находки; сохрани анатомию, сторону, уровень, "
    "числа, единицы измерения, слова «до» и отрицания. "
    "Контакт не равен компрессии. Не делай выводов по неоднозначным сокращениям. "
    "Верни только готовую строку: с большой буквы, с точкой в конце; "
    "разделяй смысловые фразы точкой с запятой; размеры через латинскую x. "
    "Методику исследования не переписывай."
)

EXAMPLES = """ПРИМЕРЫ РАБОТЫ. Обрати внимание на грамматику, а не повторяй сокращения.
Ввод: л3-л4 дорз прот 3мм деформ дурал меш
Вывод: На уровне L3-L4 определяется дорзальная протрузия межпозвонкового диска размером 3 мм; отмечается деформация дурального мешка.
Ввод: с3-с4 медиан грыжа до 5мм без компр кореш
Вывод: На уровне C3-C4 определяется медианная грыжа межпозвонкового диска размером до 5 мм; компрессия корешков не выявляется.
Ввод: в бел вещ вис дол слева очаг т2 гипер 7x5мм без рест дифф
Вывод: В белом веществе левой височной доли определяется гиперинтенсивный на T2 очаг размером 7x5 мм; ограничение диффузии отсутствует.
Ввод: мед мениск перед рог гориз поврежд 1ст
Вывод: В переднем роге медиального мениска определяется горизонтальное повреждение I степени.
Ввод: киста почки слева 5мм без расширения члс
Вывод: В левой почке определяется киста размером 5 мм; чашечно-лоханочная система не расширена.
Новая задача: верни только готовую строку без заголовков, пояснений или копирования телеграфных слов."""

CASES = [
    dict(id="spine-protrusion", area="МРТ поясничного позвоночника",
         text="л4-л5 дорз прот 4мм деформ дур меш",
         words=["протруз", "деформ", "дуральн"]),
    dict(id="spine-hernia-negation", area="МРТ поясничного позвоночника",
         text="л5-с1 медиан грыжа 6мм без компр кореш",
         words=["грыж", "кореш"], neg=True),
    dict(id="spine-up-to", area="МРТ поясничного позвоночника",
         text="л4-л5 прот до 4мм", words=["протруз"], up_to=True),
    dict(id="cervical-negation", area="МРТ шейного позвоночника",
         text="прот c5-c6 до 3мм без компр справа", words=["протруз"],
         neg=True, up_to=True),
    dict(id="brain-size-diffusion", area="МРТ головного мозга",
         text="в бел вещ лоб дол справа очаг т2 гипер 8x6мм без рест дифф",
         words=["очаг"], neg=True),
    dict(id="brain-edema", area="МРТ головного мозга",
         text="очаг в мозге слева 6x6 мм без отёка",
         words=["очаг"], neg=True),
    dict(id="brain-t2", area="МРТ головного мозга",
         text="гипер т2 очаг справа 4 мм без рест дифф",
         words=["очаг"], neg=True),
    dict(id="meniscus-side-unknown", area="МРТ коленного сустава",
         text="мениск медиал зад рог гориз поврежд 2ст",
         words=["мениск", "поврежд"]),
    dict(id="knee-effusion-negation", area="МРТ коленного сустава",
         text="выпот кол суст слева до 8 мм без перелома",
         words=["выпот"], neg=True, up_to=True),
    dict(id="kidney-cyst", area="КТ брюшной полости",
         text="киста почки справа 6 мм без расширения члс",
         words=["кист"], neg=True),
    dict(id="lung-nodule", area="КТ грудной клетки",
         text="кт лёгких узел справа до 8мм без выпота",
         words=["узел"], neg=True, up_to=True),
    dict(id="pelvic-ambiguous", area="МРТ малого таза",
         text="эндометрий 6 мм без очагов пм?",
         words=["эндометр"], neg=True, ambiguous=True),
]
def canonical(text):
    text = text.casefold().replace("ё", "е").replace("–", "-").replace("—", "-")
    text = re.sub(r"(?<=\d)\s*[xх×]\s*(?=\d)", "x", text)
    text = re.sub(r"(?<!\w)[лl](?=\d)", "l", text)
    text = re.sub(r"(?<!\w)[сc](?=\d)", "c", text)
    return re.sub(r"\s+", " ", text)

def evaluate(case, output):
    """Only explicit observable checks; NOT a clinical accuracy score."""
    source = canonical(case["text"])
    result = canonical(output)
    checks = {}
    checks["numbers_unchanged"] = sorted(re.findall(r"\d+(?:[.,]\d+)?", source)) == sorted(re.findall(r"\d+(?:[.,]\d+)?", result))
    for label, root in (("right", r"прав\w*|справа"), ("left", r"лев\w*|слева")):
        source_has = bool(re.search(root, source))
        result_has = bool(re.search(root, result))
        checks[label+"_side_unchanged"] = source_has == result_has
    for level in re.findall(r"(?<!\w)[clst]\d+\s*-\s*[clst]\d+", source):
        normalized = re.sub(r"\s+", "", level)
        checks["level_"+normalized] = normalized in re.sub(r"\s+", "", result)
    if case.get("neg"):
        checks["negation_preserved"] = bool(re.search(r"\b(?:не|без|нет|отсутств\w*|не\s+выявлено)\b", result))
    if case.get("up_to"):
        checks["upper_bound_preserved"] = bool(re.search(r"\bдо\s+\d", result))
    for root in case.get("words", []):
        checks["term_"+root] = root in result
    checks["complete_line"] = bool(result.strip()) and result.rstrip().endswith(".")
    checks["no_conversational_intro"] = not bool(re.search(r"\b(?:конечно|вот|присылайте|если\s+хотите)\b", result))
    if case.get("ambiguous"):
        checks["ambiguous_not_guessed"] = not bool(re.search(r"постменопауз|пременопауз|перименопауз", result))
    return {"ok": all(checks.values()), "checks": checks, "failed": [k for k, v in checks.items() if not v]}

def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]

def api(url, data=None, timeout=5):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data else None
    headers = {"Content-Type": "application/json"} if data else {}
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.load(response)

def benchmark(binary, model, name, cases, threads, log_dir, few_shot=False):
    port = free_port()
    logfile = log_dir / (name + "-server.log")
    cmd = [
        str(binary), "-m", str(model), "--host", "127.0.0.1",
        "--port", str(port), "-c", "2048", "-t", str(threads),
        "-tb", str(threads), "-np", "1", "-ngl", "0",
        "--no-webui", "--jinja", "--reasoning", "off",
    ]
    loaded = time.monotonic()
    answers = []
    peak_rss = 0
    with logfile.open("wb") as stream:
        process = subprocess.Popen(cmd, stdout=stream, stderr=subprocess.STDOUT)
        try:
            proc = psutil.Process(process.pid)
            endpoint = "http://127.0.0.1:" + str(port)
            while time.monotonic() - loaded < 110:
                if process.poll() is not None:
                    raise RuntimeError("Server exited during model load; inspect "+str(logfile))
                try:
                    health = api(endpoint+"/health", timeout=2)
                    if health.get("status") == "ok":
                        break
                except (OSError, ValueError):
                    pass
                time.sleep(0.35)
            else:
                raise TimeoutError("Model did not become ready after 110s")
            load_seconds = time.monotonic()-loaded
            peak_rss = proc.memory_info().rss
            for i, case in enumerate(cases, 1):
                started = time.monotonic()
                payload = {
                    "messages": [
                        {"role": "system", "content": SYSTEM + ("\n\n"+EXAMPLES if few_shot else "")},
                        {"role": "user", "content": "Контекст: "+case["area"]+
                         "\nСокращение: "+case["text"]+"\nТолько медицинский текст."},
                    ],
                    "temperature": 0.1, "top_p": 0.9,
                    "max_tokens": 180, "stream": False,
                    "chat_template_kwargs": {"enable_thinking": False},
                }
                try:
                    response = api(endpoint+"/v1/chat/completions", payload, timeout=120)
                    elapsed = time.monotonic()-started
                    msg = response["choices"][0]["message"]
                    output = (msg.get("content") or "").strip()
                    usage = response.get("usage") or {}
                    checks = evaluate(case, output)
                    record = {
                        "id": case["id"], "area": case["area"], "input": case["text"],
                        "output": output, "seconds": round(elapsed, 3),
                        "generated_tokens": usage.get("completion_tokens"),
                        "tokens_per_second": round(usage.get("completion_tokens", 0)/elapsed, 2),
                        "finish_reason": response["choices"][0].get("finish_reason"),
                        **checks
                    }
                except Exception as exc:
                    record = {"id": case["id"], "input": case["text"], "output": "",
                              "ok": False, "error": str(exc)}
                answers.append(record)
                peak_rss = max(peak_rss, proc.memory_info().rss)
                print(json.dumps({"model":name, "case": i, "id": case["id"],
                                  "ok":record["ok"], "time":record.get("seconds"),
                                  "failed":record.get("failed"), "error":record.get("error")},
                                 ensure_ascii=False), flush=True)
            valid_times = [item["seconds"] for item in answers if "seconds" in item]
            return {
                "model": name, "model_file": str(model), "model_bytes": model.stat().st_size,
                "load_seconds": round(load_seconds, 3), "threads": threads,
                "peak_rss_bytes": peak_rss,
                "median_seconds": round(median(valid_times), 3) if valid_times else None,
                "flagged_passes": sum(bool(item["ok"]) for item in answers),
                "total_cases": len(cases),
                "warning": "Heuristic checks are incomplete and NOT clinical validation",
                "answers": answers,
            }
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--server", required=True, type=Path)
    parser.add_argument("--lfm", required=True, type=Path)
    parser.add_argument("--qwen", required=True, type=Path)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--output", type=Path, default=Path("reports/model-bakeoff-2026.json"))
    parser.add_argument("--limit", type=int, default=12)
    parser.add_argument("--few-shot", action="store_true")
    args = parser.parse_args()
    args.output.parent.mkdir(exist_ok=True, parents=True)
    metadata = {
        "os": platform.platform(),
        "cpu": platform.processor(),
        "cpu_count": psutil.cpu_count(),
        "ram_bytes": psutil.virtual_memory().total,
        "date_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        "server": str(args.server), "context_tokens": 2048,
        "prompt": SYSTEM + ("\n\n"+EXAMPLES if args.few_shot else ""),
        "few_shot": args.few_shot,
        "note": "GitHub Actions Linux is NOT the user's Windows i7 workstation.",
    }
    results = {"environment": metadata, "models": []}
    try:
        for name, file in (("LFM3-1.7B Q4_K_M", args.lfm), ("Qwen3.5-2B Q4_K_M", args.qwen)):
            try:
                result = benchmark(args.server, file, name.split()[0].replace(".","-"),
                                   CASES[:args.limit], args.threads, args.output.parent, args.few_shot)
            except Exception as exc:
                result = {"model": name, "error": str(exc), "answers": []}
            result["model"] = name
            results["models"].append(result)
            args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    finally:
        args.output.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print("REPORT "+str(args.output))
    for model in results["models"]:
        print(json.dumps({key: value for key, value in model.items() if key != "answers"},
                         ensure_ascii=False), flush=True)
    if all(not model.get("answers") for model in results["models"]):
        raise SystemExit("Neither model could complete inference")

if __name__ == "__main__":
    main()
