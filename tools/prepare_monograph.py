"""Готовит текст монографии для индексации: .docx -> data/monografiya.txt.

Запуск (нужен пакет python-docx:  pip install python-docx):
    python tools/prepare_monograph.py путь/к/монографии.docx

Что делает:
  1. Читает абзацы документа построчно.
  2. Находит ASCII-схемы (рамки из + - | ^ v) и заменяет каждую словесным описанием (см. SCHEMES).
     Схемы несут содержание (названия слоёв, этапы, формулы), поэтому их нельзя просто выбросить.
     Если в монографию добавят новую схему, скрипт не потеряет её молча: он оставит слова из схемы
     и напечатает предупреждение.
  3. Отделяет аннотацию и план (до первой настоящей главы) от основного текста.
  4. Отрезает библиографический список в конце (он не нужен для ответов по содержанию).

Текст получается в том же формате, что и раньше (заголовки «ГЛАВА N.» и «N.M.»), поэтому ingest.py читает его без правок разметки.
"""
import re
import sys
from pathlib import Path

try:
    from docx import Document
except ImportError:  # pragma: no cover
    sys.exit("Нужен пакет python-docx: pip install python-docx")

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "data" / "monografiya.txt"

# --- Словесные описания схем -------------------------------------------------
# after: регулярка строки, после которой начинается поиск (чтобы найти нужную из похожих схем);
# start: первая строка схемы; last: последняя содержательная строка схемы
#        (рамки сразу после неё удаляются автоматически); text: чем заменить.
SCHEMES = [
    {
        "name": "1.1 байесовский переход p(x) -> p(x|y)",
        "after": r"Графически и концептуально эволюцию семантического пространства",
        "start": r"Плотность вероятности p\(x\)",
        "last": r"__>\s*Семантическая ось X\s*$",
        "text": (
            "Схема эволюции семантического пространства (график плотности вероятности p(x) по семантической оси X, "
            "ось смыслов): исходное априорное распределение p(x) показывает хаотичные знания (широкая кривая с несколькими "
            "пиками). Под воздействием семантического фильтра μ(y|x) (учебный текст, лекция, диалог с Роем ИИ) оно переходит в "
            "апостериорное распределение p(x|y), в узкий выраженный пик, то есть в сформированный смысл."
        ),
    },
    {
        "name": "1.2 структура текста-провокатора",
        "after": r"СТРУКТУРА ТЕКСТА-ПРОВОКАТОРА",
        "start": r"^\s*\+[-=]+\+",
        "last": r"4\. Разомкнутый финал",
        "text": (
            "Схема структуры текста-провокатора (шаги идут по порядку, каждый ведёт к следующему): "
            "1. Исторический или технологический базис (точка входа). "
            "2. Внедрение концептуального парадокса (когнитивный разрыв). "
            "3. Метафорический перенос (ортогональный смысловой вектор). "
            "4. Разомкнутый финал (семантическая воронка для студента)."
        ),
    },
    {
        "name": "1.3 туннелирование смысла через семантический барьер",
        "after": r"кинетическая энергия интеллектуального поиска студента",
        "start": r"Потенциальная энергия канона",
        "last": r"^\s*x1\s+x2\s*$",
        "text": (
            "Схема туннелирования смысла: по вертикали потенциальная энергия канона V(x), по горизонтали ось смыслов X "
            "(от точки x1 до точки x2). Жёсткий академический канон образует семантический барьер. Энергия поиска E "
            "студента меньше высоты барьера, но смысл туннелирует через него и приводит к смысловому взрыву (инсайту) "
            "и апостериорному сдвигу p(x|y)."
        ),
    },
    {
        "name": "2.1 движение частицы в PSO",
        "after": r"стохастические переменные, моделирующие налимовские",
        "start": r"Семантическая ось X2",
        "last": r"\+-+>\s*Семантическая ось X1",
        "text": (
            "Схема движения частицы на плоскости семантических осей X1 и X2: из текущей точки x_i(t) новая скорость "
            "v_i(t+1) складывается из трёх составляющих. Первая: инерция w*v_i(t), сохраняющая прежнее направление. "
            "Вторая: притяжение к личному инсайту студента p_best,i с весом c_1*r_1*(p_best,i - x_i). "
            "Третья: притяжение к глобальному прорыву Роя g_best с весом c_2*r_2*(g_best - x_i)."
        ),
    },
    {
        "name": "2.2 четыре слоя Роя",
        "after": r"состоит из четырех взаимосвязанных слоев",
        "start": r"^\s*\+[-=]+\+",
        "last": r"4\. ИНТЕРФЕЙСНЫЙ СЛОЙ",
        "text": (
            "Схема слоёв (сверху вниз):\n"
            "1. ИНФРАСТРУКТУРНЫЙ СЛОЙ (Хранение, Векторные БД, Локальные LLM). Связь со вторым слоем: оркестрация ресурсов / gRPC.\n"
            "2. СЕМАНТИЧЕСКИЙ СЛОЙ (Онтологии, Базы знаний, Метаданные). Связь с третьим слоем: семантические графы / OWL.\n"
            "3. АГЕНТСКО-РОЛЕВОЙ СЛОЙ (Оркестраторы, Тьюторы, Методисты, Критики). Связь с четвёртым слоем: межагентные протоколы / FIPA ACL.\n"
            "4. ИНТЕРФЕЙСНЫЙ СЛОЙ (Human-in-the-Loop, Кабинеты ППС и Студентов)."
        ),
    },
    {
        "name": "2.3 интеграция Роя в инфраструктуру вуза",
        "after": r"Найденный контекст подставляется в системное окно",
        "start": r"^\s*\+[-=]+\+",
        "last": r"\(Индивидуальный трек\)",
        "text": (
            "Схема интеграции (АКАДЕМИЧЕСКАЯ ИНФРАСТРУКТУРА ВУЗа -> КОГНИТИВНЫЙ КОНТУР РОЯ -> СЛОЙ ВЗАИМОДЕЙСТВИЯ):\n"
            "- Академическая инфраструктура вуза: База ЭИОС (SQL), Репозиторий УМК (PDF), Цифровой след (Moodle). "
            "Данные передаются в когнитивный контур через ETL / gRPC-стримы.\n"
            "- Когнитивный контур Роя: Векторная БД (Qdrant) с семантическими индексами и Локальный пул LLM-моделей "
            "(Llama-3 / Qwen / Mistral); между ними идёт поиск контекста через RAG.\n"
            "- Слой взаимодействия (Human-in-the-Loop): Рабочее место ППС (вето и модерация) и Кабинет студента "
            "(индивидуальный трек). Связь с контуром Роя через интерфейсы / WebSockets."
        ),
    },
    {
        "name": "3.1 эволюция когнитивного графа студента",
        "after": r"ЭВОЛЮЦИЯ КОГНИТИВНОГО ГРАФА СТУДЕНТА",
        "start": r"\[Аналитический стиль",
        "last": r"\[Эмерджентная связь\]",
        "text": (
            "Схема эволюции когнитивного графа студента с узлами А, Б, В и Г. Слева аналитический стиль (низкая плотность "
            "графа): связей мало, узлы соединены поодиночке. Справа холистический стиль (высокая плотность графа): от "
            "верхних узлов вниз идёт по нескольку связей, а между узлами В и Г возникает двусторонняя эмерджентная связь."
        ),
    },
    {
        "name": "4.1 семантическая дуэль Роев",
        "after": r"p_\{gen\}\(z\)",
        "start": r"^\s*\+-+\+\s+\+-+\+",
        "last": r"Расчет минимаксной функции потерь V\(D,G\)",
        "text": (
            "Схема семантической дуэли: Рой кафедры А (Генератор) формирует тезис T(X) под задачу X и передаёт его Рою "
            "кафедры Б (Критик), который ищет уязвимости и генерирует антитезис A(T). Результат идёт в блок «СИНТЕЗ / "
            "ОБНОВЛЕНИЕ ВЕСОВ» и возвращается к Рою А. На этом контуре рассчитывается минимаксная функция потерь V(D,G)."
        ),
    },
    {
        "name": "4.2 эволюционный цикл образовательных сущностей",
        "after": r"ЭВОЛЮЦИОННЫЙ ЦИКЛ ОБРАЗОВАТЕЛЬНЫХ СУЩНОСТЕЙ",
        "start": r"^\s*\+[-=]+\+",
        "last": r"Внедрение стохастического шума",
        "text": (
            "Схема эволюционного цикла образовательных сущностей (шаги идут по порядку):\n"
            "1. Оценка фитнес-функции (F_fit): расчёт вовлечённости, успеваемости, рыночного спроса.\n"
            "2. Семантическое скрещивание (Crossover): обмен удачными блоками между хромосомой А и Б.\n"
            "3. Направленная мутация (Mutation): внедрение стохастического шума (по Налимову)."
        ),
    },
    {
        "name": "5.2 косинусная близость v_st и v_sw",
        "after": r"\\text\{Sim\}\(\\mathbf\{v\}_\{sw\}",
        "start": r"Семантический векторный базис",
        "last": r"\+-+>\s*Семантическая ось",
        "text": (
            "Схема косинусной близости в семантическом векторном базисе: вектор графа знаний студента v_st и эталонный "
            "вектор Роя ИИ v_sw. Угол θ между ними определяет многомерную косинусную близость Sim = cos θ."
        ),
    },
    {
        "name": "6.1 градиент когнитивного напряжения",
        "after": r"\\nabla_\{x\} \\mathcal\{K\}",
        "start": r"Градиент когнитивного напряжения",
        "last": r"B_bounds \(Граничные условия\)",
        "text": (
            "Схема смыслового взрыва: по вертикали градиент когнитивного напряжения ∇K, по горизонтали ось смыслов X, "
            "граница задана граничными условиями B_bounds. Студент движется по априорному ландшафту p(x), упирается в "
            "семантическую ловушку профессора, совершает смысловой взрыв (туннелирование) и выходит на новый уровень синтеза."
        ),
    },
    {
        "name": "6.2 симбиотический семинар",
        "after": r"АРХИТЕКТУРА СИМБИОТИЧЕСКОЙ ДИСКУССИИ",
        "start": r"\[ ГЛОБАЛЬНЫЙ РОЙ ИИ ВУЗА \]",
        "last": r"\[ Личный ИИ-Агент А \]",
        "text": (
            "Схема архитектуры симбиотической дискуссии на семинаре (сверху вниз): глобальный Рой ИИ вуза (генератор "
            "макро-контекста и верификатор) связан протоколами FIPA ACL / gRPC-стримами с преподавателем (оркестратор и "
            "модератор когнитивной нагрузки I_load). Преподаватель управляет студентами А и Б через WebSocket-интерфейсы. "
            "Студенты А и Б ведут дискуссию друг с другом (биологический контур дискуссии). У каждого есть личный ИИ-агент "
            "(интерфейс экзокортекса, Prompt-Chaining); агенты А и Б образуют агентский состязательный контур."
        ),
    },
    {
        "name": "7.1 структура ментального капитала",
        "after": r"СТРУКТУРА МЕНТАЛЬНОГО КАПИТАЛА УНИВЕРСИТЕТА",
        "start": r"\[ БИОЛОГИЧЕСКИЙ КОНТУР \]",
        "last": r"Управляется ректором через гашение энтропии",
        "text": (
            "Схема структуры ментального капитала: биологический контур (человеческий потенциал H_i(t): лабильность "
            "мышления, инсайты ППС) и цифровой контур (веса роевых баз знаний G_j(t): эмбеддинги RAG, онтологии OWL) "
            "вместе образуют интегральный ментальный капитал вуза M_cap(t), которым ректор управляет через гашение энтропии E."
        ),
    },
    {
        "name": "7.2 макет Dashboard ректора",
        "after": r"АРХИТЕКТУРА ИНТЕРФЕЙСА DASHBOARD",
        "start": r"^\s*\+[-=]+\+",
        "last": r"V_emerg = 12",
        "text": (
            "Схема интерфейса Dashboard ректора: макро-карта ментального капитала вуза (UMAP-проекция) с кластерами "
            "Кибернетики и Химии, между которыми лежит зона синтетического роста (НИОКР), и кластером Гуманитариев с "
            "зоной застоя (отмечена X). Внизу строка KPI: I_div = 0.74; K_conn = 0.45; V_emerg = 12 c/мес."
        ),
    },
]

BORDER_RE = re.compile(r"^[\s+\-=|^v\\/<>*_.]*$")  # строка состоит только из рамок и стрелок (или пустая)
ART_RE = re.compile(r"^\s*(\+[-=]{2,}|\|.*\||[-=]{3,}>|<[-=]{3,}|\^\s*$|v\s*$)|\+[-=]{3,}\+|<=+>|=+>|-{3,}>")


W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def _w(tag: str) -> str:
    return "{%s}%s" % (W_NS, tag)


def _numbering_info(doc):
    """num_id -> {ilvl: (формат, старт)} из служебной разметки списков."""
    try:
        root = doc.part.numbering_part.element
    except Exception:  # документ без списков
        return {}
    abstract = {}
    for a in root.findall(_w("abstractNum")):
        levels = {}
        for lvl in a.findall(_w("lvl")):
            fmt = lvl.find(_w("numFmt"))
            start = lvl.find(_w("start"))
            levels[int(lvl.get(_w("ilvl")))] = (
                fmt.get(_w("val")) if fmt is not None else "decimal",
                int(start.get(_w("val"))) if start is not None else 1,
            )
        abstract[a.get(_w("abstractNumId"))] = levels
    info = {}
    for n in root.findall(_w("num")):
        a = n.find(_w("abstractNumId"))
        if a is not None:
            info[n.get(_w("numId"))] = abstract.get(a.get(_w("val")), {})
    return info


def read_lines(path: Path) -> list[str]:
    """Строки документа с восстановленной нумерацией списков («1. », «- »)."""
    doc = Document(str(path))
    info = _numbering_info(doc)
    counters: dict[tuple[str, int], int] = {}
    lines: list[str] = []
    for p in doc.paragraphs:
        prefix = ""
        ppr = p._p.pPr
        num_pr = ppr.find(_w("numPr")) if ppr is not None else None
        if num_pr is not None and num_pr.find(_w("numId")) is not None:
            num_id = num_pr.find(_w("numId")).get(_w("val"))
            ilvl_el = num_pr.find(_w("ilvl"))
            ilvl = int(ilvl_el.get(_w("val"))) if ilvl_el is not None else 0
            fmt, start = info.get(num_id, {}).get(ilvl, ("decimal", 1))
            if fmt == "bullet":
                prefix = "- "
            elif fmt != "none":
                key = (num_id, ilvl)
                counters[key] = counters.get(key, start - 1) + 1
                for k in [k for k in counters if k[0] == num_id and k[1] > ilvl]:
                    del counters[k]  # вложенные уровни начинаются заново
                prefix = f"{counters[key]}. "
        parts = p.text.replace("\r", "").split("\n")
        for j, ln in enumerate(parts):
            lines.append((prefix if j == 0 and ln.strip() else "") + ln.rstrip())
    return lines


def replace_schemes(lines: list[str]) -> tuple[list[str], list[str]]:
    """Заменяет схемы описаниями. Возвращает (строки, предупреждения)."""
    warns, pos = [], 0
    for sc in SCHEMES:
        after = re.compile(sc["after"])
        start, last = re.compile(sc["start"]), re.compile(sc["last"])
        i = next((k for k in range(pos, len(lines)) if after.search(lines[k])), None)
        if i is None:
            warns.append(f"не найден якорь схемы: {sc['name']}")
            continue
        s = next((k for k in range(i, len(lines)) if start.search(lines[k])), None)
        e = next((k for k in range(s or 0, len(lines)) if s is not None and last.search(lines[k])), None)
        if s is None or e is None or e - s > 80:
            warns.append(f"не найдены границы схемы: {sc['name']}")
            continue
        while e + 1 < len(lines) and BORDER_RE.match(lines[e + 1]):  # хвостовые рамки
            e += 1
        # завершающие пустые строки не нужны в хвосте замены
        lines[s : e + 1] = sc["text"].split("\n") + [""]
        pos = s + 1
    return lines, warns


ARROW_ITEM_RE = re.compile(r"^\s*\[\s*(.+?)\s*\]\s*[=\-]+>\s*(.*)$")


def normalize_arrow_lists(lines: list[str]) -> list[str]:
    """«[ 1. RAG (Внешняя память) ] ===> Описание» + строка-продолжение  ->  «- 1. RAG (Внешняя память): Описание»."""
    out, k = [], 0
    while k < len(lines):
        m = ARROW_ITEM_RE.match(lines[k])
        if not m:
            out.append(lines[k])
            k += 1
            continue
        text = m.group(2).strip()
        k += 1
        while k < len(lines) and lines[k].strip() and re.match(r"^\s{6,}\S", lines[k]) and not ARROW_ITEM_RE.match(lines[k]):
            text += " " + lines[k].strip()
            k += 1
        out.append(f"- {m.group(1)}: {text}")
    return out


def residual_art(lines: list[str]) -> list[tuple[int, str]]:
    return [(k, ln) for k, ln in enumerate(lines) if ln.strip() and ART_RE.search(ln)]


def strip_art_fallback(lines: list[str]) -> tuple[list[str], int]:
    """Схемы без описания: оставляем слова, убираем рамки (лучше, чем потерять содержание)."""
    out, n = [], 0
    for ln in lines:
        if ln.strip() and ART_RE.search(ln):
            n += 1
            words = re.sub(r"[+|^\\/<>=*_]+|-{2,}|\bv\b", " ", ln)
            words = re.sub(r"\s{2,}", " ", words).strip()
            if len(re.findall(r"[A-Za-zА-Яа-яЁё]{2,}", words)) >= 2:
                out.append(words)
            continue
        out.append(ln)
    return out, n


def split_front(lines: list[str]) -> tuple[list[str], list[str]]:
    """Аннотация и план (до второго «ГЛАВА 1.») и основной текст."""
    idx = [k for k, ln in enumerate(lines) if re.match(r"^\s*ГЛАВА 1\.", ln)]
    if len(idx) < 2:
        return [], lines
    return lines[: idx[1]], lines[idx[1] :]


def front_to_overview(front: list[str]) -> list[str]:
    out = ["АННОТАЦИЯ И СТРУКТУРА МОНОГРАФИИ", ""]
    for ln in front:
        s = ln.strip()
        if not s or s.startswith("Стиль:"):
            continue
        s = re.sub(r"^ГЛАВА (\d)\.\s*", r"Обзор главы \1: ", s)
        s = re.sub(r"^(\d\.\d)\.\s+", r"Обзор параграфа \1: ", s)
        out += [s, ""]
    return out


def cut_bibliography(lines: list[str]) -> list[str]:
    for k, ln in enumerate(lines):
        if re.match(r"^\s*БИБЛИОГРАФИЧЕСКИЙ СПИСОК", ln):
            return lines[:k]
    return lines


def normalize(lines: list[str]) -> str:
    text = "\n".join(ln.strip() for ln in lines)
    text = text.replace("\u00a0", " ").replace("\u200b", "")
    text = re.sub(r"[ \t]+", " ", text)
    paragraphs = [p for p in re.split(r"\n+", text) if p.strip()]
    return "\n\n".join(paragraphs) + "\n"


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    lines = read_lines(Path(sys.argv[1]))
    lines, warns = replace_schemes(lines)
    lines = normalize_arrow_lists(lines)
    front, body = split_front(lines)
    body = cut_bibliography(body)
    body, n_fallback = strip_art_fallback(body)
    text = normalize(front_to_overview(front) + [""] + body)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    chapters = re.findall(r"(?m)^ГЛАВА (\d)\.", text)
    print(f"Схем описано: {len(SCHEMES) - len(warns)} из {len(SCHEMES)}; схем оставлено без описания (только слова): {n_fallback}")
    for w in warns:
        print("ПРЕДУПРЕЖДЕНИЕ:", w)
    print(f"Глав: {len(chapters)} ({', '.join(chapters)}); слов: {len(text.split())}; записано: {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
