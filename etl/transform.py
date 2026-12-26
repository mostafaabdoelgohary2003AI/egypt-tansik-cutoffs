"""Transform step: clean the raw pages into warehouse-shaped records.

Rules applied here (all documented in data/reports/data_quality.md):
  * Arabic normalisation (tatweel, diacritics, alef/ya/ta-marbuta, spacing)
  * programme / university split with a curated alias table
  * governorate from the university location
  * university_type: حكومي / تكنولوجي / معهد / أهلي / خاص
  * stream assignment for the general secondary pages, using the rules approved
    for this project (explicit label -> rule for single-stream faculties ->
    complement of a labelled رياضة row -> published single minimum -> unspecified)
  * score -> percentage of the year's total marks
Nothing is inferred where the source is silent: unlabelled pairs stay
"غير محدد" and rows that cannot be split keep their raw name with a quality flag.
"""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import reference as R  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"

SCIENCE_ONLY = {k for k, v in R.FAMILY_STREAMS.items() if v == ("biology",)}
MATH_ONLY = {k for k, v in R.FAMILY_STREAMS.items() if v == ("math",)}
SPLIT_STREAMS = {k for k, v in R.FAMILY_STREAMS.items() if v in (("both",), ("all",))}


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def norm(text: str) -> str:
    text = text.replace("\u0640", "")
    text = re.sub(r"[\u064B-\u0652\u0670]", "", text)
    text = re.sub(r"[إأآا]", "ا", text)
    text = text.replace("ة", "ه").replace("ى", "ي").replace("ئ", "ي").replace("ؤ", "و")
    return re.sub(r"\s+", " ", text).strip()


def compact(text: str) -> str:
    return text.replace(" ", "")


def find_longest(cn: str, table):
    best = None
    for row in table:
        alias = row[0]
        pos = cn.rfind(alias)
        if pos < 0:
            continue
        if best is None or len(alias) > len(best[0]):
            best = (alias, pos, row)
    return best


def alias_regex(alias: str) -> re.Pattern:
    return re.compile(r"\s*".join(re.escape(ch) for ch in alias))


FAMILY_RULES = [
    (r"^طب اسنان", "dentistry"), (r"^اسنان", "dentistry"),
    (r"^طب بيطري", "veterinary"), (r"^بيطري", "veterinary"),
    (r"^طب", "medicine"),
    (r"^صيدل", "pharmacy"),
    (r"^علاج طبيعي", "physical_therapy"),
    (r"^تمريض", "nursing"),
    (r"^هندس", "engineering"),
    (r"^(حاسبات|معلومات|ذكاء|الحاسبات)", "computing"),
    (r"^(علوم صحيه|العلوم الصحيه)", "health_sciences"),
    (r"^(علوم|العلوم)", "science"),
    (r"^(زراع|الزراع)", "agriculture"),
    (r"^(تجار|اقتصاد|ادار|محاسب|التجار|الاقتصاد|الادار)", "business"),
    (r"^(حقوق|الحقوق)", "law"),
    (r"^(اداب|الاداب)", "arts"),
    (r"^(السن|الالسنه)", "languages"),
    (r"^(اعلام|الاعلام)", "media"),
    (r"^(سياس|السياس)", "politics"),
    (r"^(تربي|التربي)", "education"),
    (r"^(رياض|الرياض)", "physical_education"),
    (r"^(فنون|الفنون)", "arts_design"),
    (r"^(سياح|السياح)", "tourism"),
    (r"^(اثار|الاثار)", "archaeology"),
    (r"^(خدمه اجتماعيه|الخدمه الاجتماعيه)", "social_work"),
    (r"^(اعاقه|الاعاقه|علوم الاعاقه)", "rehab"),
    (r"^(الدراسات)", "studies"),
    (r"^(تكنولوجيا|التكنولوجيا)", "technology"),
]


def family_of(programme: str) -> str:
    p = programme.strip()
    for pattern, family in FAMILY_RULES:
        if re.match(pattern, p):
            return family
    return "other"


INSTITUTE_HINTS = re.compile(r"معهد|العالي|اكاديمي|الاكاديميه|اكاديميه|كليهتكنولوجي|ك\.ت")
INSTITUTE_MARKERS = re.compile(
    r"عالي|ع\.|ج\.|ش\.|الفني|المتوسط|نوعيه|موسيقيه|فنيه|عموميه|عماليه|الاداره|المطاعم|دراسات|نظم معلومات|نظممعلومات|قطاميه")


def parse_rows(text: str):
    """Yield (row_no, raw_name, raw_value) from a raw page body."""
    row_no = 0
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 2:
            continue
        name, value = cells[0], cells[1]
        if not name or re.fullmatch(r"-+", name) or name in ("الكلية", "اسم المعهد", "الكلية / المعهد"):
            continue
        row_no += 1
        yield row_no, name, value


def read_raw(name: str) -> str:
    path = RAW / f"{name}.md"
    text = path.read_text("utf-8")
    # strip the two header lines written by extract
    parts = text.split("\n\n", 1)
    return parts[1] if len(parts) == 2 else text


# --------------------------------------------------------------------------- #
# general secondary
# --------------------------------------------------------------------------- #
def general_records(jobs):
    """jobs: list of dicts with name/year/stream from the extract step."""
    parsed = {}
    rejects = []
    for job in jobs:
        name, year, stream = job["name"], job["year"], job["stream"]
        system = "old" if "o" in stream else "new"
        total = (R.TOTAL_MARKS_OLD_SYSTEM if system == "old" else R.TOTAL_MARKS).get(year, 410)
        rows = []
        for row_no, raw_name, raw_value in parse_rows(read_raw(name)):
            try:
                value = float(raw_value)
            except ValueError:
                rejects.append({"source": name, "row_no": row_no, "raw_name": raw_name,
                                "raw_score": raw_value, "reason": "value_not_numeric"})
                continue
            if value <= 0 or value > total + 0.001:
                rejects.append({"source": name, "row_no": row_no, "raw_name": raw_name,
                                "raw_score": raw_value, "reason": "score_out_of_range"})
                continue
            rows.append({"row_no": row_no, "raw_name": raw_name, "score": value})
        parsed[name] = {"job": job, "rows": rows, "total": total, "system": system}

    # group rows that describe the same programme/university to resolve streams
    groups = defaultdict(list)
    enriched = {}
    for name, page in parsed.items():
        page_stream = page["job"]["stream"]
        for row in page["rows"]:
            n = norm(row["raw_name"])
            cn = compact(n)
            is_tech = "تكنولوجي" in cn
            is_inst = bool(INSTITUTE_HINTS.search(cn)) or is_tech
            uni_name, gov, uni_type = "", "", "غير محدد"
            programme = n
            if not is_inst:
                hit = find_longest(cn, R.UNIVERSITIES)
                if hit:
                    alias, pos, (_, uni_display, governorate) = hit
                    uni_name, gov, uni_type = uni_display, governorate, "حكومي"
                    m = alias_regex(alias).search(n)
                    programme = (n[:m.start()] + " " + n[m.end():]) if m else cn.replace(alias, " ")
            if not uni_name:
                city = find_longest(cn, R.CITY_TO_GOVERNORATE)
                gov = city[2][1] if city else ""
                clean = re.sub(r"بمصروفات", " ", n)
                clean = re.sub(r"\s+", " ", clean).strip()
                uni_name = clean
                if is_tech:
                    uni_type = "تكنولوجي"
                elif is_inst or INSTITUTE_MARKERS.search(cn):
                    uni_type = "معهد"
                else:
                    uni_type = "غير محدد"
            programme = re.sub(r"^\s*(كليه|كلية)\s+", "", programme)
            programme = re.sub(r"\s+(جامعه|جامعة)$", "", programme)
            programme = re.sub(r"\b(انتساب|موجه)\b", " ", programme)
            programme = re.sub(r"\s+(ب|ج|بال)$", "", programme)
            programme = re.sub(r"\s+", " ", programme).strip(" -/")
            # the stream label sits at the end of the programme once the
            # university token is removed, e.g. "علوم رياضة" / "حاسبات علوم"
            sub = ""
            if page_stream.startswith("E"):
                tokens = programme.replace("/", " ").split()
                if len(tokens) > 1 and tokens[-1] in ("رياضه", "رياضة"):
                    sub = "math"
                    programme = " ".join(tokens[:-1]).strip()
                elif len(tokens) > 1 and tokens[-1] == "علوم":
                    sub = "biology"
                    programme = " ".join(tokens[:-1]).strip()
            row.update({
                "programme": programme or n, "family": family_of(programme or n),
                "university": uni_name, "governorate": gov, "university_type": uni_type,
                "explicit_stream": sub,
                "mode": "directed" if "انتساب" in cn else "regular",
                "fee": 1 if "بمصروفات" in cn else 0,
            })
            enriched[(name, row["row_no"])] = row
            if page_stream.startswith("E"):
                groups[(page["job"]["year"], page["system"], row["programme"],
                        row["university"], row["mode"])].append((name, row["row_no"]))

    out = []
    for name, page in parsed.items():
        job = page["job"]
        stream_letter = job["stream"]
        for row in page["rows"]:
            rec = enriched[(name, row["row_no"])]
            base = {
                "source": name, "row_no": rec["row_no"], "year": job["year"],
                "system": page["system"], "certificate": "general",
                "faculty": rec["programme"], "family": rec["family"],
                "university": rec["university"], "governorate": rec["governorate"],
                "university_type": rec["university_type"], "min_score": rec["score"],
                "min_pct": round(100 * rec["score"] / page["total"], 2),
                "admission_mode": rec["mode"], "fee_based": rec["fee"],
                "quality_flag": None if rec["university_type"] != "غير محدد" else "unmatched_institution",
            }
            if stream_letter.startswith("A"):
                out.append({**base, "stream": "arts", "stream_evidence": "arts_page"})
                continue

            siblings = groups[(job["year"], page["system"], rec["programme"],
                               rec["university"], rec["mode"])]
            sibling_subs = [enriched[s]["explicit_stream"] for s in siblings]
            if rec["explicit_stream"] == "math":
                out.append({**base, "stream": "math", "stream_evidence": "explicit_label"})
            elif rec["explicit_stream"] == "biology":
                out.append({**base, "stream": "biology", "stream_evidence": "explicit_label"})
            elif rec["family"] in SCIENCE_ONLY:
                out.append({**base, "stream": "biology", "stream_evidence": "rule_single_stream"})
            elif rec["family"] in MATH_ONLY:
                out.append({**base, "stream": "math", "stream_evidence": "rule_single_stream"})
            elif rec["family"] in SPLIT_STREAMS:
                if "math" in sibling_subs:
                    out.append({**base, "stream": "biology", "stream_evidence": "complement_of_math_row"})
                elif len(siblings) == 1:
                    for st in ("biology", "math"):
                        out.append({**base, "stream": st, "stream_evidence": "published_single_minimum"})
                else:
                    out.append({**base, "stream": "unspecified", "stream_evidence": "two_unlabelled_rows"})
            else:  # unknown family: treat like a split faculty, never guess a stream
                if "math" in sibling_subs:
                    out.append({**base, "stream": "biology", "stream_evidence": "complement_of_math_row"})
                elif len(siblings) == 1:
                    for st in ("biology", "math"):
                        out.append({**base, "stream": st, "stream_evidence": "published_single_minimum"})
                else:
                    out.append({**base, "stream": "unspecified", "stream_evidence": "two_unlabelled_rows"})
    general_records.last_groups = groups
    return out, rejects


# --------------------------------------------------------------------------- #
# technical secondary
# --------------------------------------------------------------------------- #
def technical_records(jobs):
    out, rejects = [], []
    for job in jobs:
        name = job["name"]
        cert = job["certificate"]
        for row_no, raw_name, raw_value in parse_rows(read_raw(name)):
            try:
                pct = float(raw_value)
            except ValueError:
                rejects.append({"source": name, "row_no": row_no, "raw_name": raw_name,
                                "raw_score": raw_value, "reason": "value_not_numeric"})
                continue
            if not (0 < pct <= 100):
                rejects.append({"source": name, "row_no": row_no, "raw_name": raw_name,
                                "raw_score": raw_value, "reason": "percentage_out_of_range"})
                continue
            n = norm(raw_name)
            cn = compact(n)
            is_tech = "تكنولوجي" in cn
            is_inst = bool(INSTITUTE_HINTS.search(cn)) or is_tech
            uni_name, gov, uni_type = "", "", "غير محدد"
            if not is_inst:
                hit = find_longest(cn, R.UNIVERSITIES)
                if hit:
                    _, _, (_, uni_display, governorate) = hit
                    uni_name, gov, uni_type = uni_display, governorate, "حكومي"
            if not uni_name:
                city = find_longest(cn, R.CITY_TO_GOVERNORATE)
                gov = city[2][1] if city else ""
                uni_name = re.sub(r"\s+", " ", re.sub(r"بمصروفات", " ", n)).strip()
                uni_type = "تكنولوجي" if is_tech else "معهد"
            out.append({
                "source": name, "row_no": row_no, "year": job["year"], "system": "new",
                "certificate": cert, "faculty": n, "family": family_of(n),
                "university": uni_name, "governorate": gov, "university_type": uni_type,
                "min_score": None, "min_pct": pct, "admission_mode": "regular",
                "fee_based": 1 if "بمصروفات" in cn else 0,
                "stream": "technical", "stream_evidence": "technical_certificate",
                "quality_flag": None if uni_type != "غير محدد" else "unmatched_institution",
            })
    return out, rejects


# --------------------------------------------------------------------------- #
# private / national universities
# --------------------------------------------------------------------------- #
def private_records():
    path = ROOT / "data" / "private_admission.json"
    payload = json.loads(path.read_text("utf-8"))
    out = []
    for table in payload["tables"]:
        year = table["year"]
        for r_idx, row in enumerate(table["rows"], start=1):
            for c_idx, value in enumerate(row["values"]):
                if value is None:
                    continue
                column = table["columns"][c_idx]
                for stream in ("biology", "math", "arts"):
                    out.append({
                        "source": f"private_{year}", "row_no": r_idx * 10 + c_idx,
                        "year": year, "system": "new", "certificate": "general",
                        "faculty": row["faculty"], "family": row["family"],
                        "university": column["university"], "governorate": "",
                        "university_type": column["type"],
                        "min_score": None, "min_pct": float(value),
                        "admission_mode": "regular", "fee_based": 1,
                        "stream": stream, "stream_evidence": "published_for_all_streams",
                        "quality_flag": "group_level_source",
                        "source_url": table["source"],
                    })
    return out, []


def build(general_jobs, technical_jobs):
    g, g_rej = general_records(general_jobs)
    t, t_rej = technical_records(technical_jobs)
    p, p_rej = private_records()
    return g + t + p, g_rej + t_rej + p_rej
