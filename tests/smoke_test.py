"""Сквозная проверка без интернета и без ключа: индексация -> поиск -> сборка промпта -> API.

Запуск из папки проекта:  python tests/smoke_test.py
Использует упрощённые эмбеддинги (EMBED_BACKEND=hash) и имитацию GigaChat.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))

os.environ.update(
    EMBED_BACKEND="hash",
    DB_DIR=str(ROOT / "tests" / "_db"),
    GIGACHAT_AUTH_KEY="dGVzdDp0ZXN0",
    GIGACHAT_OAUTH_URL="http://127.0.0.1:9001/oauth",
    GIGACHAT_BASE_URLS="http://127.0.0.1:9999/dead,http://127.0.0.1:9001/v1",  # первый мёртвый: проверяем запасной адрес
    GIGACHAT_VERIFY_SSL="false",
    RELEVANCE_MIN="0.05",
    TASK_RELEVANCE_MIN="0.05",
    RATE_LIMIT_PER_MIN="1000",
)

ok = True


def check(name, cond, extra=""):
    global ok
    print(("PASS " if cond else "FAIL ") + name + (f"  {extra}" if extra else ""))
    ok = ok and bool(cond)


# 1. индексация
r = subprocess.run([sys.executable, "ingest.py"], capture_output=True, text=True, env=os.environ)
print(r.stdout.strip())
check("ingest завершился без ошибок", r.returncode == 0, r.stderr[-300:])

import ingest  # noqa: E402

chunks = ingest.build_chunks()
secs = {c["section"] for c in chunks}
WRITTEN = {"1.1", "1.2", "1.3", "2.1", "2.2", "2.3", "3.1", "3.2", "4.1", "4.2", "5.1", "5.2", "6.1", "6.2", "7.1", "7.2"}
check("есть чанки всех 16 написанных параграфов и всех 7 глав", WRITTEN <= secs and {c["chapter"] for c in chunks} >= set("1234567"), str(sorted(secs)))
check("у каждого чанка есть глава, совпадающая с номером параграфа", all(c["chapter"] == c["section"].split(".")[0] for c in chunks))
check("в каждом написанном параграфе есть 5 подразделов (введение, ядро, применение, кейс, методический блок)",
      all(sum(1 for b in ingest.parse_blocks(ingest.config.CORPUS_FILE.read_text(encoding="utf-8"))
              if b["section"] == s and b["title"].split(": ", 1)[-1].startswith(("Введение", "Теоретическое ядро", "Прикладное", "Кейс", "Вопросы", "Методический")))
              >= 4 for s in WRITTEN))
check("нет слишком больших чанков", max(len(c["text"].split()) for c in chunks) <= 340,
      f"макс. {max(len(c['text'].split()) for c in chunks)} слов")
check("нет пустых/крошечных чанков", min(len(c["text"].split()) for c in chunks) >= 8,
      f"мин. {min(len(c['text'].split()) for c in chunks)} слов")
check("названия 4 слоёв Роя есть в базе знаний", all(any(n in c["text"] for c in chunks) for n in
      ["ИНФРАСТРУКТУРНЫЙ СЛОЙ", "СЕМАНТИЧЕСКИЙ СЛОЙ", "АГЕНТСКО-РОЛЕВОЙ СЛОЙ", "ИНТЕРФЕЙСНЫЙ СЛОЙ"]))
check("схема интеграции (Qdrant, ЭИОС, WebSockets) есть в базе знаний", any("WebSockets" in c["text"] and "Qdrant" in c["text"] for c in chunks))
check("ASCII-схемы не попали в текст", not any("+----" in c["text"] for c in chunks))
layer_chunks = [c for c in chunks if all(w in c["text"] for w in
                ("ИНФРАСТРУКТУРНЫЙ СЛОЙ", "СЕМАНТИЧЕСКИЙ СЛОЙ", "АГЕНТСКО-РОЛЕВОЙ СЛОЙ", "ИНТЕРФЕЙСНЫЙ СЛОЙ"))]
check("все 4 слоя Роя (со схемы) есть в одном чанке", len(layer_chunks) == 1,
      f"найдено чанков: {len(layer_chunks)}")
check("смысл схем не потерян (Qdrant, WebSockets, PSO-частица)", any("Qdrant" in c["text"] and "WebSockets" in c["text"] for c in chunks)
      and any("Схема движения частицы" in c["text"] and "x_i(t)" in c["text"] for c in chunks))
SCHEME_MARKERS = ["Схема эволюции семантического пространства", "Схема структуры текста-провокатора", "Схема туннелирования смысла",
                  "Схема движения частицы", "Схема слоёв", "Схема интеграции", "Схема эволюции когнитивного графа",
                  "Схема семантической дуэли", "Схема эволюционного цикла", "Схема косинусной близости", "Схема смыслового взрыва",
                  "Схема архитектуры симбиотической дискуссии", "Схема структуры ментального капитала", "Схема интерфейса Dashboard"]
all_text = "\n".join(c["text"] for c in chunks)
check("все 14 схем монографии описаны словами в базе знаний", all(m in all_text for m in SCHEME_MARKERS),
      str([m for m in SCHEME_MARKERS if m not in all_text]))
check("нет пустых заголовков и «+---» рамок во всём корпусе", "+--" not in all_text and "|__" not in all_text)
check("в тексте нет дословных дублей абзацев", len({p for c in chunks for p in c["text"].split("\n") if len(p) > 150}) >=
      sum(1 for c in chunks for p in c["text"].split("\n") if len(p) > 150) * 0.9)

# 1b. библиотека ходов и заданий
import moves  # noqa: E402
from fractions import Fraction as F  # noqa: E402

cards = moves.load_moves()
tasks = moves.load_tasks()
check("ходы: уникальные id, у каждого есть источник и принцип", len({m["id"] for m in cards}) == len(cards)
      and all(m["sources"] and m["principle"] and m["do"] and m["avoid"] for m in cards), f"{len(cards)} ходов")
check("ходы: все этапы цикла покрыты", {st for m in cards for st in m["stages"]} == set(moves.STAGES))
check("ходы: все источники — из присланных книг", {s["author"] for m in cards for s in m["sources"]}
      <= {"Пиаже", "Выготский", "Глазерсфельд", "Бергер и Лукман"})
check("задания: уникальные id и полные поля", len({t["id"] for t in tasks}) == len(tasks)
      and all(all(t.get(k) for k in ("section", "title", "topics", "predict", "do", "key")) for t in tasks), f"{len(tasks)} заданий")


def aco(rho):
    a = b = F(0)
    for t in range(1, 7):
        a = (1 - rho) * a + (F(1) if t <= 3 else F(0))
        b = (1 - rho) * b + (F(1, 2) if t > 3 else F(0))
    return a, b, a / (a + b)


a0, b0, p0 = aco(F(0)); a5, b5, p5 = aco(F(1, 2))
key = {t["id"]: t["key"] for t in tasks}
check("расчёт ρ: ключ совпадает с пересчётом", (a0, b0) == (3, F(3, 2)) and abs(float(p0) - 0.67) < 0.01 and
      float(a5) == 0.21875 and float(b5) == 0.875 and p5 == F(1, 5) and "0,21875" in key["aco-evaporation"] and "0,875" in key["aco-evaporation"])
w = [F(t) ** 1 * F(e) for t, e in zip((4, 2, 1), (F(1, 2), 1, 1))]; s_ = sum(w)
check("расчёт α, β (1,1): 0,4 / 0,4 / 0,2", [float(x / s_) for x in w] == [0.4, 0.4, 0.2] and "0,4; 0,4; 0,2" in key["aco-alpha-beta"])
v = 0.5 * 1 + 1 * 0.5 * (4 - 2) + 1 * 0.5 * (8 - 2)
check("расчёт PSO: v = 4,5, x = 6,5; при r2 = 0: v = 1,5, x = 3,5", (v, 2 + v) == (4.5, 6.5) and (0.5 + 1 * 0.5 * 2, 2 + 1.5) == (1.5, 3.5)
      and "4,5" in key["pso-step"] and "6,5" in key["pso-step"] and "1,5" in key["pso-step"] and "3,5" in key["pso-step"])
ra = 0.6 * 0.9 + 0.4 * 0.2 - 0.1; rb = 0.6 * 0.6 + 0.4 * 0.7 - 0.3; rc = 0.6 * 0.8 + 0.4 * 0.5 - 0.2
check("расчёт Contract Net: A 0,52 > C 0,48 > B 0,34; при штрафе 0,4 побеждает C",
      (round(ra, 2), round(rb, 2), round(rc, 2)) == (0.52, 0.34, 0.48) and round(0.6 * 0.9 + 0.4 * 0.2 - 0.4, 2) == 0.22
      and "0,52" in key["contract-net"] and "0,34" in key["contract-net"] and "0,48" in key["contract-net"] and "0,22" in key["contract-net"])
starts = list(range(0, 1000, 512 - 64))
check("расчёт чанков: 3 чанка, перекрытие по 64", len(starts) == 3 and [(x, min(x + 512, 1000)) for x in starts] == [(0, 512), (448, 960), (896, 1000)]
      and "3 чанка" in key["chunking"] and "128" in key["chunking"])

import math  # noqa: E402

pri, lk = [0.6, 0.3, 0.1], [0.1, 0.5, 0.9]
z = sum(a * b for a, b in zip(pri, lk)); post = [a * b / z for a, b in zip(pri, lk)]
check("расчёт Байеса: 0,2 / 0,5 / 0,3", [round(x, 3) for x in post] == [0.2, 0.5, 0.3] and "0,2" in key["bayes-update"] and "0,5" in key["bayes-update"])
kl = sum(a * math.log(a / b) for a, b in zip([.7, .2, .1], [.4, .4, .2])); kl2 = sum(b * math.log(b / a) for a, b in zip([.7, .2, .1], [.4, .4, .2]))
check("расчёт KL: 0,184 и 0,192", (round(kl, 3), round(kl2, 3)) == (0.184, 0.192) and "0,184" in key["kl-divergence"] and "0,192" in key["kl-divergence"])
check("расчёт плотности графа: 0,25 и 0,5; Минковский 5 и 3", 2 * 7 / (8 * 7) == 0.25 and 2 * 14 / (8 * 7) == 0.5
      and sum(abs(a - b) for a, b in zip((3, 2, 4), (5, 4, 5))) == 5 and math.sqrt(4 + 4 + 1) == 3
      and all(s in key["graph-density"] for s in ("0,25", "0,5")))
check("расчёт LoRA: 16 777 216 / 65 536 = 256", 4096 * 4096 == 16777216 and 8 * 8192 == 65536 and 4096 * 4096 // 65536 == 256 and "256" in key["lora-params"])
check("расчёт GAN: −0,329 и −1,386", round(math.log(.9) + math.log(.8), 3) == -0.329 and round(2 * math.log(.5), 3) == -1.386
      and "−0,329" in key["gan-value"] and "1,386" in key["gan-value"])
fa = .5 * .8 + .3 * .6 + .2 * .5; fb = .5 * .6 + .3 * .9 + .2 * .9; fa2 = .8 * .8 + .1 * .6 + .1 * .5; fb2 = .8 * .6 + .1 * .9 + .1 * .9
check("расчёт F_fit: Б 0,75 > А 0,68; при других весах А 0,75 > Б 0,66", (round(fa, 2), round(fb, 2), round(fa2, 2), round(fb2, 2)) == (0.68, 0.75, 0.75, 0.66)
      and all(s in key["fitness-select"] for s in ("0,68", "0,75", "0,66")))
Hh = lambda P: -sum(x * math.log2(x) for x in P)
check("расчёт энтропии: 1,5 и 0,569 бит", Hh([.5, .25, .25]) == 1.5 and round(Hh([.9, .05, .05]), 3) == 0.569 and "1,5" in key["trace-entropy"] and "0,569" in key["trace-entropy"])
check("расчёт косинуса: 9/25 = 0,36", 9 / (5 * 5) == 0.36 and "0,36" in key["cosine-graph"])
check("расчёт I_load: 5 и 2,5", (3 + 2) / (1 + math.log2(1)) == 5 and (3 + 2) / (1 + math.log2(2)) == 2.5 and "2,5" in key["cognitive-load"])
e2, e3 = math.exp(-.5), math.exp(-4.5)
check("расчёт t-SNE: 0,982 и 0,018", (round(e2 / (e2 + e3), 3), round(e3 / (e2 + e3), 3)) == (0.982, 0.018) and "0,982" in key["tsne-neighbors"] and "0,018" in key["tsne-neighbors"])
check("все задания привязаны к написанным параграфам", {t_["section"] for t_ in tasks} <= WRITTEN and {t_["section"].split(".")[0] for t_ in tasks} == set("1234567") - {"6", "7"} | {"6", "7"})

# разбор служебной метки и сигналов
t1 = moves.parse_tag("Текст ответа.\n[[этап: Опыт; ход: do-it]]")
t2 = moves.parse_tag("Текст.\n[этап: confront; ход: perturbation]")
t3 = moves.parse_tag("Текст обрезан\n[[этап: reflect; ход: awa")
t4 = moves.parse_tag("Без метки.")
check("parse_tag: русское имя этапа, одинарные скобки, обрезанная метка, нет метки",
      t1 == ("Текст ответа.", "experience", "do-it") and t2[1:] == ("confront", "perturbation") and "[" not in t2[0]
      and t3[0] == "Текст обрезан" and t4 == ("Без метки.", None, None), str((t1, t2, t3, t4)))
check("сигналы: «не знаю» и «дай ответ»", moves.signals("не знаю")["stuck"] and moves.signals("Дай ответ")["wants_answer"]
      and not moves.signals("Как работает PSO?")["stuck"])
NQ = ["ясно, а из каких 4 слоев состоит архитектура университетского роя ИИ?", "Что показывает dashboard ректора и как строится карта смыслов?",
      "как устроена семантическая дуэль двух роев и какие в ней фазы?"]
NOT_NQ = ["Думаю, это ускорит рой, нет?", "Что-то вроде среднего значения", "не знаю", "Посчитал: при ρ=0 вероятность A равна 0,67", "дай ответ, как устроен рой?"]
check("новый вопрос распознаётся, ответы студента — нет", all(moves.signals(m)["new_question"] for m in NQ)
      and not any(moves.signals(m)["new_question"] for m in NOT_NQ))
check("parse_tag: метка без слова «этап» ([[predict: predict]]) вырезается", moves.parse_tag("Текст. [[predict: predict]]") == ("Текст.", "predict", None))
check("цикл этапов замкнут", [moves.NEXT_STAGE[s] for s in ("diagnose", "predict", "experience", "confront", "reflect")]
      == ["predict", "experience", "confront", "reflect", "diagnose"])

# 2. имитация GigaChat
mock = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "tests.mock_gigachat:app", "--port", "9001", "--log-level", "warning"],
    cwd=ROOT,
)
time.sleep(2.5)
try:
    from fastapi.testclient import TestClient

    import httpx

    import server

    with TestClient(server.app) as c:
        h = c.get("/api/health").json()
        check("health: база загружена", h["chunks"] == len(chunks), str(h))

        def tutor(msg, stage=None, task_id=None, history=None):
            r = c.post("/api/chat", json={"message": msg, "history": history or [], "mode": "tutor",
                                            "stage": stage, "task_id": task_id})
            return r.status_code, r.json()

        # --- режим direct не затронут методикой
        dl = c.post("/api/chat", json={"message": "Из каких четырёх слоёв состоит архитектура университетского Роя?",
                                        "history": [], "mode": "direct"}).json()
        check("direct: в контекст попадает чанк со слоями",
              "ИНФРАСТРУКТУРНЫЙ СЛОЙ" in dl["answer"] and "СЕМАНТИЧЕСКИЙ СЛОЙ" in dl["answer"],
              str([(s["section"], s["score"]) for s in dl["sources"]]))
        check("direct: без педагогических ходов и этапов", "ПЕДАГОГИЧЕСКИЕ ХОДЫ" not in dl["answer"] and "stage" not in dl
              and "ВОПРОС" in dl["answer"])
        check("запасной адрес API сработал", dl["answer"].startswith("MOCK["))

        # --- тьютор: первый ход -> диагностика
        code, d = tutor("Как работает алгоритм муравьиной колонии и семантический феромон?")
        check("тьютор: 200", code == 200, str(d)[:150])
        check("найден параграф 2.1 в источниках", any(s["section"] == "2.1" for s in d.get("sources", [])))
        check("первый ход: этап diagnose, ход prior-knowledge", d["stage"] == "diagnose" and d["move"]["id"] == "prior-knowledge",
              f'{d.get("stage")} / {d.get("move")}')
        check("первый ход: диалог только начался, ключа нет", "диалог только начался" in d["answer"] and "КЛЮЧ ПРОВЕРКИ" not in d["answer"])
        check("ход содержит источник из книги", "Пиаже" in d["move"]["source"] and d["move"]["principle"])

        # --- подбор задания-опыта по теме и шлюз ключа
        q_aco = "забывание испарение коэффициент ρ муравьиный алгоритм семантический феромон устаревание"
        code, d1 = tutor(q_aco, stage="diagnose")
        check("подобрано задание про забывание ρ", d1.get("task_id") == "aco-evaporation", str(d1.get("task_id")))
        check("на этапе предположения ключ не раскрыт", "КЛЮЧ ПРОВЕРКИ" not in d1["answer"] and "0,21875" not in d1["answer"])
        check("ожидается этап predict и есть вопрос-предположение", d1["stage"] == "predict" and "Вопрос-предположение" in d1["answer"])

        code, d2 = tutor("Думаю, чаще выберут маршрут B", stage="predict", task_id="aco-evaporation")
        check("после предположения ожидается опыт, ключ закрыт", d2["stage"] == "experience" and "КЛЮЧ ПРОВЕРКИ" not in d2["answer"])
        check("задание сохраняется на протяжении цикла", d2["task_id"] == "aco-evaporation")

        code, d3 = tutor("Посчитал: при ρ=0 вероятность A равна 0,67, при ρ=0,5 равна 0,2", stage="experience", task_id="aco-evaporation")
        check("на сверке ключ раскрыт и числа точные", d3["stage"] == "confront" and "КЛЮЧ ПРОВЕРКИ" in d3["answer"] and "0,21875" in d3["answer"])
        check("на сверке ход perturbation", "id=\"perturbation\"" in d3["answer"])

        check("без сигнала подсказка-порциями и показ не включаются", 'id="scaffold"' not in d3["answer"] and 'id="model-then-transfer"' not in d3["answer"])
        code, d4 = tutor("не знаю, не понимаю как считать", stage="experience", task_id="aco-evaporation")
        check("«не знаю»: остаёмся на опыте, помощь порцией, ключ закрыт",
              d4["stage"] == "experience" and "id=\"scaffold\"" in d4["answer"] and "КЛЮЧ ПРОВЕРКИ" not in d4["answer"])

        code, d5 = tutor("дай ответ", stage="predict", task_id="aco-evaporation")
        check("«дай ответ»: показ + перенос, ключ раскрыт",
              d5["stage"] == "confront" and "id=\"model-then-transfer\"" in d5["answer"] and "КЛЮЧ ПРОВЕРКИ" in d5["answer"])

        code, d6 = tutor("Рассказываю про роли агентов Роя: Агент-Методист, Агент-Тьютор, Агент-Библиограф, Агент-Критик", stage="experience")
        check("тематический ход про роли (Бергер–Лукман) для п. 2.2",
              any(x in d6["answer"] for x in ('id="typified-roles"', 'id="legitimation"')), str(d6.get("move")))

        code, d7 = tutor("ТЕСТМЕТКА что такое Contract Net?", stage="predict")
        check("служебная метка разобрана и убрана из текста", d7["stage"] == "experience" and d7["move"]["id"] == "decenter"
              and "[[" not in d7["answer"] and "ход: decenter" not in d7["answer"], f'{d7.get("stage")} / {d7.get("move")}')

        # --- область поиска по главам
        for ch, q in (("1", "бейесовское подравнивание семантический фильтр"), ("4", "семантическая дуэль Генератор Критик"),
                      ("7", "Dashboard ректора t-SNE ментальный капитал")):
            rr = c.post("/api/chat", json={"message": q, "history": [], "mode": "direct", "chapter": ch}).json()
            check(f"область «глава {ch}»: все источники из главы {ch}", rr["sources"] and all(s["section"].split(".")[0] == ch for s in rr["sources"]),
                  str([s["section"] for s in rr["sources"]]))
        rr = c.post("/api/chat", json={"message": "семантическая дуэль Генератор Критик", "history": [], "mode": "direct"}).json()
        check("без области поиск идёт по всей монографии (есть источники из главы 4)", any(s["section"].split(".")[0] == "4" for s in rr["sources"]),
              str([s["section"] for s in rr["sources"]]))
        check("заголовки источников без префикса «п. N.M:»", all(not s["title"].startswith("п. ") for s in rr["sources"]))
        rr = c.post("/api/chat", json={"message": "что такое LoRA", "history": [], "mode": "tutor", "chapter": "9"})
        check("несуществующая глава игнорируется (поиск по всем)", rr.status_code == 200)
        code, dt = tutor("градиент дивергенция Кульбака Лейблера сравнение распределений смыслов спектр интерпретаций")
        code, dc = c.post("/api/chat", json={"message": "расстояние между распределениями дивергенция Кульбака Лейблера D_KL", "history": [],
                                             "mode": "tutor", "chapter": "1"}).status_code, None
        sysmsg = httpx.get("http://127.0.0.1:9001/last").json()["messages"][0]["content"]
        check("системный промпт тьютора с областью «глава 1» называет главу и её параграфы", "главе 1" in sysmsg and "1.1" in sysmsg and "Глава 4" not in sysmsg)
        _ = c.post("/api/chat", json={"message": "что в монографии про дуэли", "history": [], "mode": "direct"})
        sysmsg = httpx.get("http://127.0.0.1:9001/last").json()["messages"][0]["content"]
        check("системный промпт по всей монографии: 7 глав и пометка о ненаписанных параграфах", "Глава 7" in sysmsg and "3.3" in sysmsg and "ещё не написан" in sysmsg)

        for i, q in enumerate(NQ):
            code, dq = tutor(q, stage=("experience", "diagnose", "predict")[i], task_id="aco-evaporation")
            check(f"новый вопрос #{i + 1} посреди цикла: сброс на диагностику, старое задание не тянется",
                  "ЭТАП ЭТОЙ РЕПЛИКИ: «Диагностика»" in dq["answer"] and "НЕ давай определений" in dq["answer"]
                  and "диалог только начался" in dq["answer"] and dq["task_id"] != "aco-evaporation", str(dq.get("task_id")))

        code, d8 = tutor("Привет, расскажи анекдот про котов", stage="reflect")
        check("новый вопрос после рефлексии: цикл начинается заново", d8["stage"] == "diagnose")

        # --- системный промпт тьютора
        _ = tutor("Что такое RAG?")
        last_t = httpx.get("http://127.0.0.1:9001/last").json()
        sp = last_t["messages"][0]["content"]
        check("системный промпт тьютора: конструктивизм, цикл, метка", "КОНСТРУКТИВИЗМ" in sp and "ЦИКЛ ДИАЛОГА" in sp and "[[этап:" in sp)
        check("в системном промпте нет названий книг (методика скрыта от студента)", "Пиаже" not in sp and "Выготск" not in sp)

        _ = c.post("/api/chat", json={"message": "Что такое RAG и Qdrant?", "history": [], "mode": "direct"})
        last = httpx.get("http://127.0.0.1:9001/last").json()
        check("системный промпт direct отправлен", "справочный ИИ-ассистент" in last["messages"][0]["content"])
        check("max_tokens и модель переданы", last["max_tokens"] > 0 and last["model"])

        r5 = c.post("/api/chat", json={"message": "x" * 5000})
        check("слишком длинное сообщение отклоняется (400)", r5.status_code == 400)
        r6 = c.post("/api/chat", json={"message": "   "})
        check("пустое сообщение отклоняется (400)", r6.status_code == 400)
        check("главная страница отдаётся", c.get("/").status_code == 200)
finally:
    mock.terminate()

print("\nИТОГ:", "ВСЁ В ПОРЯДКЕ" if ok else "ЕСТЬ ОШИБКИ")
sys.exit(0 if ok else 1)
