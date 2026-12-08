# -*- coding: utf-8 -*-
"""
متتبع المذاكرة - Study Tracker
مكتوب لـ Flet 1.x  (pip install -U flet)

التشغيل على الكمبيوتر:   python study_tracker.py
بناء APK:               flet build apk

المميزات:
  - لوحة رئيسية: نسبة الإنجاز، أيام متتالية، هدف يومي، أقرب امتحان، رسم أسبوعي
  - مواد ووحدات ودروس: تعديل، حذف بتأكيد، نجمة للمهم، إضافة عدة دروس مرة واحدة، بحث وفلترة
  - امتحانات بعدّاد تنازلي
  - مؤقت مذاكرة (بومودورو) بيسجّل وقتك على كل مادة
  - وضع ليلي، أوسمة إنجاز، وحفظ آمن للبيانات (بيشتغل على الموبايل)
"""
import asyncio
import json
import math
import os
import random
import shutil
import time
import uuid
from datetime import date, datetime, timedelta

import flet as ft


# =====================================================================
#  التخزين  (على الموبايل لازم نكتب في FLET_APP_STORAGE_DATA)
# =====================================================================
def _storage_dir() -> str:
    d = os.environ.get("FLET_APP_STORAGE_DATA")
    if not d:
        try:
            d = os.path.dirname(os.path.abspath(__file__))
        except NameError:
            d = os.getcwd()
    try:
        os.makedirs(d, exist_ok=True)
    except OSError:
        pass
    return d


STORAGE_DIR = _storage_dir()
DATA_FILE = os.path.join(STORAGE_DIR, "study_tracker_data.json")

SUBJECT_COLORS = [
    "#2563EB", "#16A34A", "#F59E0B", "#DC2626",
    "#7C3AED", "#0891B2", "#DB2777", "#EA580C",
]

PRESETS = [(25, 5), (45, 10), (50, 10)]

AR_DAYS = ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
AR_DAYS_SHORT = ["إثنين", "ثلاثاء", "أربعاء", "خميس", "جمعة", "سبت", "أحد"]

QUOTES = [
    "خطوة صغيرة كل يوم أحسن من حماس كبير مرة واحدة.",
    "ابدأ بأسهل درس، والباقي هيمشي وراه.",
    "مش لازم تكون مثالي، لازم تكون مستمر.",
    "كل درس بتخلصه بيقرّبك من هدفك.",
    "ساعة تركيز حقيقية أحسن من تلات ساعات مشتتة.",
    "النهارده بتزرع، وعلى الامتحان هتحصد.",
    "قسّم المنهج لحتت صغيرة وهتلاقيه أسهل.",
    "راحة قصيرة بين الجلسات بتخلي دماغك تكمل أحسن.",
    "كمّل... إنت أقرب مما تتخيل.",
    "اللي بيذاكر شوية كل يوم مش بيتوتر قبل الامتحان.",
]


# =====================================================================
#  البيانات: تحميل / تطبيع / حفظ
# =====================================================================
def new_id() -> str:
    return uuid.uuid4().hex


def default_data() -> dict:
    return {
        "version": 2,
        "profile": {
            "name": "", "image_path": "", "phone": "",
            "birth_date": "", "academic_year": "", "term": "",
        },
        "settings": {"dark": False, "daily_goal_min": 120, "focus_min": 25, "break_min": 5},
        "subjects": [],
        "exams": [],
        "study_log": [],
    }


def _int_in(value, lo, hi, fallback):
    try:
        v = int(value)
    except (TypeError, ValueError):
        return fallback
    return v if lo <= v <= hi else fallback


def normalize_data(raw: dict) -> dict:
    """يضمن إن كل المفاتيح موجودة وبالشكل الصح، ويرقّي الملفات القديمة."""
    d = default_data()

    prof = raw.get("profile")
    if isinstance(prof, dict):
        for k in d["profile"]:
            if isinstance(prof.get(k), str):
                d["profile"][k] = prof[k]

    sett = raw.get("settings")
    if isinstance(sett, dict):
        d["settings"]["dark"] = bool(sett.get("dark", False))
        d["settings"]["daily_goal_min"] = _int_in(sett.get("daily_goal_min"), 5, 1440, 120)
        d["settings"]["focus_min"] = _int_in(sett.get("focus_min"), 1, 180, 25)
        d["settings"]["break_min"] = _int_in(sett.get("break_min"), 1, 60, 5)

    subjects = raw.get("subjects")
    if isinstance(subjects, list):
        for i, s in enumerate(subjects):
            if not isinstance(s, dict):
                continue
            color = s.get("color")
            subj = {
                "id": str(s.get("id") or new_id()),
                "name": str(s.get("name") or "").strip() or "مادة",
                "color": color if isinstance(color, str) and color.startswith("#") else SUBJECT_COLORS[i % len(SUBJECT_COLORS)],
                "units": [],
            }
            for u in s.get("units") or []:
                if not isinstance(u, dict):
                    continue
                unit = {
                    "id": str(u.get("id") or new_id()),
                    "name": str(u.get("name") or "").strip() or "وحدة",
                    "lessons": [],
                }
                for l in u.get("lessons") or []:
                    if not isinstance(l, dict):
                        continue
                    unit["lessons"].append({
                        "id": str(l.get("id") or new_id()),
                        "title": str(l.get("title") or "").strip() or "درس",
                        "completed": bool(l.get("completed", False)),
                        "starred": bool(l.get("starred", False)),
                        "done_on": str(l.get("done_on") or ""),
                    })
                subj["units"].append(unit)
            d["subjects"].append(subj)

    exams = raw.get("exams")
    if isinstance(exams, list):
        for x in exams:
            if isinstance(x, dict) and parse_date(str(x.get("date") or "")):
                d["exams"].append({
                    "id": str(x.get("id") or new_id()),
                    "title": str(x.get("title") or "").strip() or "امتحان",
                    "subject_id": x.get("subject_id") if isinstance(x.get("subject_id"), str) else None,
                    "date": parse_date(str(x["date"])).isoformat(),
                    "note": str(x.get("note") or ""),
                })

    log = raw.get("study_log")
    if isinstance(log, list):
        for e in log:
            if isinstance(e, dict) and parse_date(str(e.get("date") or "")):
                mins = _int_in(e.get("minutes"), 1, 1440, 0)
                if mins:
                    d["study_log"].append({
                        "date": parse_date(str(e["date"])).isoformat(),
                        "minutes": mins,
                        "subject_id": e.get("subject_id") if isinstance(e.get("subject_id"), str) else None,
                    })
    return d


def load_data() -> dict:
    for path in (DATA_FILE, DATA_FILE + ".bak"):
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    raw = json.load(f)
                if isinstance(raw, dict):
                    return normalize_data(raw)
            except Exception:
                continue
    return default_data()


def save_data(data: dict) -> bool:
    """حفظ آمن: بنكتب ملف مؤقت وبعدين نبدّله، ومعاه نسخة احتياطية."""
    try:
        tmp = DATA_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        if os.path.exists(DATA_FILE):
            try:
                shutil.copyfile(DATA_FILE, DATA_FILE + ".bak")
            except OSError:
                pass
        os.replace(tmp, DATA_FILE)
        return True
    except Exception:
        return False


# =====================================================================
#  منطق صافي (من غير واجهة)
# =====================================================================
_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def normalize_digits(s: str) -> str:
    return (s or "").translate(_AR_DIGITS)


def parse_date(s: str):
    s = normalize_digits(s).strip().replace("/", "-").replace(".", "-")
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        return None


def all_lessons(subject: dict):
    return [l for u in subject["units"] for l in u["lessons"]]


def lesson_counts(lessons) -> tuple:
    total = len(lessons)
    done = sum(1 for l in lessons if l["completed"])
    return done, total


def is_unit_completed(unit: dict) -> bool:
    ls = unit["lessons"]
    return len(ls) > 0 and all(l["completed"] for l in ls)


def overall_progress(data: dict) -> tuple:
    done = total = 0
    for s in data["subjects"]:
        d, t = lesson_counts(all_lessons(s))
        done += d
        total += t
    return done, total


def completed_units_count(data: dict) -> int:
    return sum(1 for s in data["subjects"] for u in s["units"] if is_unit_completed(u))


def total_units_count(data: dict) -> int:
    return sum(len(s["units"]) for s in data["subjects"])


def minutes_on(data: dict, iso: str) -> int:
    return sum(e["minutes"] for e in data["study_log"] if e["date"] == iso)


def total_minutes(data: dict) -> int:
    return sum(e["minutes"] for e in data["study_log"])


def activity_days(data: dict) -> set:
    days = {e["date"] for e in data["study_log"] if e["minutes"] > 0}
    for s in data["subjects"]:
        for u in s["units"]:
            for l in u["lessons"]:
                if l["completed"] and l["done_on"]:
                    days.add(l["done_on"])
    return days


def current_streak(data: dict, today: date) -> int:
    days = activity_days(data)
    cur = today if today.isoformat() in days else today - timedelta(days=1)
    n = 0
    while cur.isoformat() in days:
        n += 1
        cur -= timedelta(days=1)
    return n


def best_streak(data: dict) -> int:
    ds = sorted(d for d in (parse_date(x) for x in activity_days(data)) if d)
    best = run = 0
    prev = None
    for d in ds:
        run = run + 1 if prev is not None and (d - prev).days == 1 else 1
        best = max(best, run)
        prev = d
    return best


def next_lesson(data: dict):
    """أول درس لسه ما اتذاكرش (المهم بالنجمة الأول)."""
    first = None
    for s in data["subjects"]:
        for u in s["units"]:
            for l in u["lessons"]:
                if l["completed"]:
                    continue
                if l["starred"]:
                    return s, u, l
                if first is None:
                    first = (s, u, l)
    return first


def days_until(iso: str, today: date):
    d = parse_date(iso)
    return None if d is None else (d - today).days


def fmt_minutes(m: int) -> str:
    m = int(m)
    h, r = divmod(m, 60)
    if h and r:
        return f"{h} س {r} د"
    if h:
        return f"{h} س"
    return f"{r} د"


def mmss(sec: int) -> str:
    sec = max(0, int(sec))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def greeting(now: datetime) -> str:
    h = now.hour
    if 5 <= h < 12:
        return "صباح الخير"
    if 12 <= h < 18:
        return "نهارك سعيد"
    return "مساء الخير"


def compute_badges(data: dict) -> list:
    done, _ = overall_progress(data)
    units_done = completed_units_count(data)
    mins = total_minutes(data)
    best = best_streak(data)
    return [
        ("ROCKET_LAUNCH", "البداية", "أول درس", done >= 1),
        ("LOCAL_FIRE_DEPARTMENT", "ملتزم", "٣ أيام ورا بعض", best >= 3),
        ("WHATSHOT", "أسبوع نار", "٧ أيام ورا بعض", best >= 7),
        ("MENU_BOOK", "١٠ دروس", "خلّصت ١٠ دروس", done >= 10),
        ("TASK_ALT", "وحدة كاملة", "خلّصت وحدة", units_done >= 1),
        ("TIMER", "ساعة تركيز", "٦٠ دقيقة مذاكرة", mins >= 60),
        ("EMOJI_EVENTS", "١٠ ساعات", "١٠ ساعات مذاكرة", mins >= 600),
        ("STAR", "٥٠ درس", "خلّصت ٥٠ درس", done >= 50),
    ]


def split_lines(text: str) -> list:
    out = []
    for line in (text or "").splitlines():
        line = line.strip().lstrip("-•*").strip()
        if line:
            out.append(line)
    return out


# =====================================================================
#  الألوان (فاتح / ليلي)
# =====================================================================
THEMES = {
    "light": dict(
        bg="#F3F5FA", card="#FFFFFF", text="#0F172A", sub="#64748B", line="#E5E9F0",
        soft="#F1F4F9", primary="#2563EB", primary_soft="#DBEAFE", success="#16A34A",
        success_soft="#DCFCE7", danger="#DC2626", danger_soft="#FEE2E2", warn="#D97706",
        warn_soft="#FEF3C7", nav="#FFFFFF", hero1="#2563EB", hero2="#7C3AED",
    ),
    "dark": dict(
        bg="#0B1020", card="#131A2B", text="#E8ECF4", sub="#93A0B8", line="#243049",
        soft="#1A2338", primary="#3B82F6", primary_soft="#1E3A5F", success="#4ADE80",
        success_soft="#14352A", danger="#F87171", danger_soft="#3B1C22", warn="#FBBF24",
        warn_soft="#3A2F12", nav="#10172A", hero1="#1D4ED8", hero2="#6D28D9",
    ),
}
T: dict = {}


def set_theme(dark: bool):
    T.clear()
    T.update(THEMES["dark" if dark else "light"])


set_theme(False)


# =====================================================================
#  أدوات صغيرة للواجهة (مستقلة عن تغييرات نسخ Flet)
# =====================================================================
def ico(name: str):
    return getattr(ft.Icons, name, None) or ft.Icons.CIRCLE


def pad(l=0, t=0, r=0, b=0):
    return ft.Padding(left=l, top=t, right=r, bottom=b)


def padsym(h=0, v=0):
    return ft.Padding(left=h, top=v, right=h, bottom=v)


def border_all(width, color):
    side = ft.BorderSide(width=width, color=color)
    return ft.Border(top=side, right=side, bottom=side, left=side)


def center():
    return ft.Alignment(0, 0)


def box_fit_cover():
    fit = getattr(ft, "BoxFit", None) or getattr(ft, "ImageFit", None)
    return getattr(fit, "COVER", None)


def txt(value, size=14, weight=None, color=None, **kw):
    return ft.Text(str(value), size=size, weight=weight, color=color or T["text"], **kw)


def safe_update(ctrl):
    try:
        ctrl.update()
    except Exception:
        pass


def card(content, padding=16, bgcolor=None, gradient=None, border_color=None, on_click=None):
    shadow = None
    if T["bg"] == THEMES["light"]["bg"]:
        shadow = ft.BoxShadow(
            blur_radius=12, spread_radius=0,
            color=ft.Colors.with_opacity(0.06, "#000000"), offset=ft.Offset(0, 3),
        )
    return ft.Container(
        content=content, padding=padding, border_radius=18,
        bgcolor=None if gradient else (bgcolor or T["card"]),
        gradient=gradient,
        border=None if gradient else border_all(1, border_color or T["line"]),
        shadow=shadow, on_click=on_click,
    )


def pill(text, icon=None, on_click=None, kind="primary", small=False, expand=False):
    palette = {
        "primary": (T["primary"], "#FFFFFF"),
        "soft": (T["soft"], T["text"]),
        "success": (T["success"], "#FFFFFF"),
        "danger": (T["danger_soft"], T["danger"]),
        "tonal": (T["primary_soft"], T["primary"]),
        "light": ("#FFFFFF", "#1E293B"),
    }
    bg, fg = palette.get(kind, palette["primary"])
    items = []
    if icon:
        items.append(ft.Icon(ico(icon), size=16 if small else 18, color=fg))
    items.append(txt(text, size=12 if small else 14, weight=ft.FontWeight.W_600, color=fg))
    return ft.Container(
        content=ft.Row(items, spacing=6, tight=True, alignment=ft.MainAxisAlignment.CENTER),
        padding=padsym(12 if small else 16, 7 if small else 11),
        border_radius=20 if small else 14,
        bgcolor=bg, on_click=on_click, ink=True, expand=expand,
    )


def chip(text, selected, on_click, color=None, dot=None):
    c = color or T["primary"]
    items = []
    if dot:
        items.append(ft.Container(width=9, height=9, border_radius=5, bgcolor=dot))
    items.append(txt(text, size=13, weight=ft.FontWeight.W_600,
                     color="#FFFFFF" if selected else T["text"]))
    return ft.Container(
        content=ft.Row(items, spacing=6, tight=True),
        padding=padsym(12, 7), border_radius=18,
        bgcolor=c if selected else T["soft"],
        border=border_all(1, c if selected else T["line"]),
        on_click=on_click, ink=True,
    )


def ibtn(icon, on_click, color=None, size=22, tooltip=None):
    return ft.IconButton(
        icon=ico(icon), icon_color=color or T["sub"], icon_size=size,
        tooltip=tooltip, on_click=on_click,
    )


def progress_bar(fraction: float, color: str, height=8):
    """شريط تقدم مصنوع يدويًا (بيشتغل على أي نسخة Flet)."""
    pct = max(0, min(100, int(round(fraction * 100))))
    if pct <= 0:
        inner = []
    elif pct >= 100:
        inner = [ft.Container(expand=1, bgcolor=color, border_radius=height)]
    else:
        inner = [
            ft.Container(expand=pct, bgcolor=color, border_radius=height),
            ft.Container(expand=100 - pct),
        ]
    return ft.Container(
        height=height, border_radius=height, bgcolor=T["soft"],
        content=ft.Row(inner, spacing=0),
    )


def empty_state(icon, title, subtitle=""):
    kids = [
        ft.Icon(ico(icon), size=44, color=T["sub"]),
        txt(title, size=16, weight=ft.FontWeight.BOLD, text_align=ft.TextAlign.CENTER),
    ]
    if subtitle:
        kids.append(txt(subtitle, size=13, color=T["sub"], text_align=ft.TextAlign.CENTER))
    return card(
        ft.Column(kids, spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
        padding=28,
    )


# =====================================================================
#  التطبيق
# =====================================================================
def main(page: ft.Page):
    data = load_data()
    set_theme(data["settings"]["dark"])

    page.title = "متتبع المذاكرة"
    page.padding = 0
    page.spacing = 0
    try:
        page.rtl = True
    except Exception:
        pass
    try:
        if any(k in str(page.platform).lower() for k in ("windows", "linux", "macos")):
            page.window.width = 430
            page.window.height = 860
    except Exception:
        pass

    ui = {}          # مراجع لعناصر الواجهة
    views = []       # الشاشات الخمس
    TITLES = ["الرئيسية", "المواد", "الامتحانات", "مؤقت المذاكرة", "حسابي"]
    state = {
        "tab": 0, "query": "", "only_open": False,
        "collapsed": set(), "term": data["profile"]["term"],
    }
    timer = {
        "mode": "focus", "running": False, "total": 0, "remaining": 0,
        "end_at": 0.0, "gen": 0, "subject_id": None,
    }

    file_picker = ft.FilePicker()
    try:
        if hasattr(page, "services") and file_picker not in page.services:
            page.services.append(file_picker)
    except Exception:
        pass

    # ------------------------------------------------------------------
    # حوارات وإشعارات
    # ------------------------------------------------------------------
    def open_dialog(dlg):
        if hasattr(page, "show_dialog"):
            page.show_dialog(dlg)
        else:
            page.open(dlg)

    def close_dialog(dlg):
        if hasattr(page, "pop_dialog"):
            page.pop_dialog()
        else:
            page.close(dlg)

    def toast(message, kind="ok"):
        color = {"ok": T["success"], "err": T["danger"], "info": T["primary"]}.get(kind, T["primary"])
        sb = ft.SnackBar(content=txt(message, color="#FFFFFF"), bgcolor=color, duration=2500)
        open_dialog(sb)

    def form_dialog(title, controls, validate, commit, save_label="حفظ", extra_actions=None):
        err = txt("", size=12, color=T["danger"])
        err.visible = False

        def do_save(e):
            msg = validate()
            if msg:
                err.value = msg
                err.visible = True
                safe_update(err)
                return
            close_dialog(dlg)
            commit()

        def do_cancel(e):
            close_dialog(dlg)

        actions = [pill("إلغاء", kind="soft", on_click=do_cancel),
                   pill(save_label, kind="primary", on_click=do_save)]
        dlg = ft.AlertDialog(
            modal=True,
            title=txt(title, size=18, weight=ft.FontWeight.BOLD),
            content=ft.Container(
                width=330,
                content=ft.Column(list(controls) + [err] + list(extra_actions or []),
                                  tight=True, spacing=12, scroll=ft.ScrollMode.AUTO),
            ),
            actions=actions,
            actions_alignment=ft.MainAxisAlignment.END,
        )
        open_dialog(dlg)
        return dlg

    def confirm_dialog(title, message, commit, yes_label="حذف"):
        def do_yes(e):
            close_dialog(dlg)
            commit()

        def do_no(e):
            close_dialog(dlg)

        dlg = ft.AlertDialog(
            modal=True,
            title=txt(title, size=18, weight=ft.FontWeight.BOLD),
            content=txt(message, size=14, color=T["sub"]),
            actions=[pill("إلغاء", kind="soft", on_click=do_no),
                     pill(yes_label, icon="DELETE_OUTLINE", kind="danger", on_click=do_yes)],
            actions_alignment=ft.MainAxisAlignment.END,
        )
        open_dialog(dlg)

    def text_dialog(title, label, initial, commit, multiline=False, hint=None, save_label="حفظ", extra=None):
        field = ft.TextField(
            label=label, value=initial, hint_text=hint, autofocus=True,
            multiline=multiline, min_lines=4 if multiline else None,
            max_lines=8 if multiline else None,
        )

        def validate():
            return None if field.value and field.value.strip() else "الحقل ده مطلوب"

        form_dialog(title, [field], validate, lambda: commit(field.value),
                    save_label=save_label, extra_actions=extra)

    # ------------------------------------------------------------------
    # حفظ + تحديث
    # ------------------------------------------------------------------
    def commit_change(message=None, kind="ok"):
        if not save_data(data):
            toast("تعذّر حفظ البيانات على الجهاز", "err")
        refresh_all()
        if message:
            toast(message, kind)

    def find_subject(sid):
        return next((s for s in data["subjects"] if s["id"] == sid), None)

    def subject_name(sid):
        s = find_subject(sid)
        return s["name"] if s else ""

    # ------------------------------------------------------------------
    # عمليات البيانات
    # ------------------------------------------------------------------
    def pick_color_row(selected: dict):
        row = ft.Row(wrap=True, spacing=10, run_spacing=10)

        def render():
            row.controls.clear()
            for c in SUBJECT_COLORS:
                row.controls.append(ft.Container(
                    width=34, height=34, border_radius=17, bgcolor=c,
                    border=border_all(3, T["text"] if c == selected["c"] else "#00000000"),
                    on_click=lambda e, c=c: (selected.__setitem__("c", c), render(), safe_update(row)),
                ))

        render()
        return row

    def subject_dialog(subj=None):
        sel = {"c": subj["color"] if subj else SUBJECT_COLORS[len(data["subjects"]) % len(SUBJECT_COLORS)]}
        name = ft.TextField(label="اسم المادة", value=subj["name"] if subj else "",
                            hint_text="مثال: الفيزياء", autofocus=True)
        colors = pick_color_row(sel)

        def validate():
            return None if (name.value or "").strip() else "اكتب اسم المادة"

        def commit():
            nm = name.value.strip()
            if subj:
                subj["name"], subj["color"] = nm, sel["c"]
                commit_change("اتعدّلت المادة")
            else:
                data["subjects"].append({"id": new_id(), "name": nm, "color": sel["c"], "units": []})
                commit_change(f"اتضافت مادة: {nm}")

        form_dialog("تعديل المادة" if subj else "مادة جديدة",
                    [name, txt("اللون", size=13, color=T["sub"]), colors],
                    validate, commit, save_label="حفظ" if subj else "إضافة")

    def delete_subject(subj):
        def commit():
            data["subjects"].remove(subj)
            for ex in data["exams"]:
                if ex["subject_id"] == subj["id"]:
                    ex["subject_id"] = None
            if timer["subject_id"] == subj["id"]:
                timer["subject_id"] = None
            commit_change("اتحذفت المادة", "info")

        confirm_dialog("حذف المادة؟", f"هتتحذف «{subj['name']}» بكل وحداتها ودروسها.", commit)

    def add_unit(subj):
        def commit(v):
            subj["units"].append({"id": new_id(), "name": v.strip(), "lessons": []})
            commit_change(f"اتضافت وحدة: {v.strip()}")
        text_dialog("وحدة جديدة", "اسم الوحدة", "", commit, save_label="إضافة")

    def edit_unit(unit):
        def commit(v):
            unit["name"] = v.strip()
            commit_change("اتعدّلت الوحدة")
        text_dialog("تعديل الوحدة", "اسم الوحدة", unit["name"], commit)

    def delete_unit(subj, unit):
        def commit():
            subj["units"].remove(unit)
            commit_change("اتحذفت الوحدة", "info")
        confirm_dialog("حذف الوحدة؟", f"هتتحذف «{unit['name']}» بدروسها.", commit)

    def add_lesson(unit):
        def commit(v):
            unit["lessons"].append({"id": new_id(), "title": v.strip(), "completed": False,
                                    "starred": False, "done_on": ""})
            commit_change(f"اتضاف درس: {v.strip()}")
        text_dialog("درس جديد", "عنوان الدرس", "", commit, save_label="إضافة")

    def add_many_lessons(unit):
        def commit(v):
            titles = split_lines(v)
            for t in titles:
                unit["lessons"].append({"id": new_id(), "title": t, "completed": False,
                                        "starred": False, "done_on": ""})
            commit_change(f"اتضافت {len(titles)} دروس")
        text_dialog("إضافة عدة دروس", "كل درس في سطر", "", commit, multiline=True,
                    hint="الدرس الأول\nالدرس التاني\nالدرس التالت", save_label="إضافة")

    def edit_lesson(unit, lesson):
        def delete_it(e):
            nonlocal dlg_ref
            close_dialog(dlg_ref)

            def commit():
                unit["lessons"].remove(lesson)
                commit_change("اتحذف الدرس", "info")
            confirm_dialog("حذف الدرس؟", f"هيتحذف «{lesson['title']}».", commit)

        field = ft.TextField(label="عنوان الدرس", value=lesson["title"], autofocus=True)
        dlg_ref = None

        def validate():
            return None if (field.value or "").strip() else "الحقل ده مطلوب"

        def commit():
            lesson["title"] = field.value.strip()
            commit_change("اتعدّل الدرس")

        dlg_ref = form_dialog("تعديل الدرس", [field], validate, commit,
                              extra_actions=[pill("حذف الدرس", icon="DELETE_OUTLINE",
                                                  kind="danger", small=True, on_click=delete_it)])

    def toggle_lesson(subj, unit, lesson):
        was_unit = is_unit_completed(unit)
        was_subject = all(l["completed"] for l in all_lessons(subj)) and bool(all_lessons(subj))
        lesson["completed"] = not lesson["completed"]
        lesson["done_on"] = date.today().isoformat() if lesson["completed"] else ""
        msg = kind = None
        if lesson["completed"]:
            now_subject = all(l["completed"] for l in all_lessons(subj))
            if now_subject and not was_subject:
                msg, kind = f"🎉 خلّصت مادة {subj['name']} بالكامل!", "ok"
            elif is_unit_completed(unit) and not was_unit:
                msg, kind = f"✅ خلّصت وحدة «{unit['name']}»", "ok"
        commit_change(msg, kind or "ok")

    def toggle_star(lesson):
        lesson["starred"] = not lesson["starred"]
        commit_change()

    def set_all(unit, done):
        today = date.today().isoformat()
        for l in unit["lessons"]:
            l["completed"] = done
            l["done_on"] = today if done else ""
        commit_change("كل الدروس اتعلّمت مذاكرة" if done else "اتلغى تعليم الدروس", "ok" if done else "info")

    def toggle_collapsed(key):
        if key in state["collapsed"]:
            state["collapsed"].discard(key)
        else:
            state["collapsed"].add(key)
        render_subjects()
        safe_update(page)

    # ------------------------------------------------------------------
    # الامتحانات
    # ------------------------------------------------------------------
    def exam_dialog(exam=None):
        sel = {"sid": exam["subject_id"] if exam else None}
        title = ft.TextField(label="اسم الامتحان", value=exam["title"] if exam else "",
                             hint_text="مثال: امتحان نصف الترم", autofocus=True)
        date_f = ft.TextField(label="التاريخ (سنة-شهر-يوم)", value=exam["date"] if exam else "",
                              hint_text=(date.today() + timedelta(days=14)).isoformat())
        note = ft.TextField(label="ملاحظة (اختياري)", value=exam["note"] if exam else "")
        chips = ft.Row(wrap=True, spacing=8, run_spacing=8)

        def render_chips():
            chips.controls.clear()
            chips.controls.append(chip("بدون مادة", sel["sid"] is None, lambda e: pick(None)))
            for s in data["subjects"]:
                chips.controls.append(chip(s["name"], sel["sid"] == s["id"],
                                           lambda e, sid=s["id"]: pick(sid),
                                           color=s["color"], dot=s["color"]))

        def pick(sid):
            sel["sid"] = sid
            render_chips()
            safe_update(chips)

        def quick(days):
            date_f.value = (date.today() + timedelta(days=days)).isoformat()
            safe_update(date_f)

        render_chips()
        quick_row = ft.Row(
            [pill("بعد أسبوع", small=True, kind="soft", on_click=lambda e: quick(7)),
             pill("بعد أسبوعين", small=True, kind="soft", on_click=lambda e: quick(14)),
             pill("بعد شهر", small=True, kind="soft", on_click=lambda e: quick(30))],
            wrap=True, spacing=8, run_spacing=8,
        )

        def validate():
            if not (title.value or "").strip() and sel["sid"] is None:
                return "اكتب اسم الامتحان أو اختار مادة"
            if parse_date(date_f.value or "") is None:
                return "التاريخ غلط، اكتبه كده: 2026-12-20"
            return None

        def commit():
            nm = (title.value or "").strip() or ("امتحان " + subject_name(sel["sid"]))
            iso = parse_date(date_f.value).isoformat()
            if exam:
                exam.update(title=nm, subject_id=sel["sid"], date=iso, note=(note.value or "").strip())
                commit_change("اتعدّل الامتحان")
            else:
                data["exams"].append({"id": new_id(), "title": nm, "subject_id": sel["sid"],
                                      "date": iso, "note": (note.value or "").strip()})
                commit_change("اتضاف الامتحان")

        form_dialog("تعديل الامتحان" if exam else "امتحان جديد",
                    [title, txt("المادة", size=13, color=T["sub"]), chips, date_f, quick_row, note],
                    validate, commit, save_label="حفظ" if exam else "إضافة")

    def delete_exam(exam):
        def commit():
            data["exams"].remove(exam)
            commit_change("اتحذف الامتحان", "info")
        confirm_dialog("حذف الامتحان؟", f"هيتحذف «{exam['title']}».", commit)

    def exam_badge(n):
        if n < 0:
            big, small, col, bg = "✓", "خلص", T["sub"], T["soft"]
        elif n == 0:
            big, small, col, bg = "اليوم", "", T["danger"], T["danger_soft"]
        elif n == 1:
            big, small, col, bg = "بكرة", "", T["danger"], T["danger_soft"]
        else:
            col, bg = (T["danger"], T["danger_soft"]) if n <= 3 else \
                      (T["warn"], T["warn_soft"]) if n <= 7 else (T["primary"], T["primary_soft"])
            big, small = str(n), "يوم"
        kids = [txt(big, size=20 if len(big) < 4 else 16, weight=ft.FontWeight.BOLD, color=col)]
        if small:
            kids.append(txt(small, size=11, color=col))
        return ft.Container(
            width=66, height=66, border_radius=16, bgcolor=bg, alignment=center(),
            content=ft.Column(kids, spacing=0, tight=True,
                              horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                              alignment=ft.MainAxisAlignment.CENTER),
        )

    # ------------------------------------------------------------------
    # الملف الشخصي
    # ------------------------------------------------------------------
    def render_avatar():
        path = data["profile"]["image_path"]
        if path and os.path.exists(path):
            content = ft.Image(src=path, width=92, height=92, fit=box_fit_cover(), border_radius=46)
        else:
            content = ft.Container(width=92, height=92, border_radius=46, bgcolor=T["primary_soft"],
                                   alignment=center(),
                                   content=ft.Icon(ico("PERSON"), size=48, color=T["primary"]))
        ui["avatar_box"].content = content

    async def pick_avatar(e):
        try:
            files = await file_picker.pick_files(allow_multiple=False,
                                                 file_type=ft.FilePickerFileType.IMAGE)
        except Exception:
            toast("مقدرتش أفتح معرض الصور", "err")
            return
        if not files:
            return
        src = getattr(files[0], "path", None)
        if not src or not os.path.exists(src):
            toast("الصورة دي مش متاحة، جرّب صورة تانية", "err")
            return
        try:
            ext = os.path.splitext(src)[1].lower() or ".png"
            dest = os.path.join(STORAGE_DIR, f"avatar_{uuid.uuid4().hex[:8]}{ext}")
            shutil.copyfile(src, dest)
            old = data["profile"]["image_path"]
            if old and os.path.dirname(os.path.abspath(old)) == os.path.abspath(STORAGE_DIR) \
                    and os.path.basename(old).startswith("avatar_"):
                try:
                    os.remove(old)
                except OSError:
                    pass
            data["profile"]["image_path"] = dest
        except Exception:
            toast("حصلت مشكلة وأنا بحفظ الصورة", "err")
            return
        commit_change("اتغيّرت الصورة")

    def collect_profile(save=False):
        p = data["profile"]
        p["name"] = (ui["f_name"].value or "").strip()
        p["phone"] = (ui["f_phone"].value or "").strip()
        p["birth_date"] = (ui["f_birth"].value or "").strip()
        p["academic_year"] = (ui["f_year"].value or "").strip()
        p["term"] = state["term"] or ""
        goal = _int_in(normalize_digits(ui["f_goal"].value or ""), 5, 1440, None)
        if goal:
            data["settings"]["daily_goal_min"] = goal
        if save:
            commit_change("اتحفظت بياناتك")

    def save_profile(e):
        goal = _int_in(normalize_digits(ui["f_goal"].value or ""), 5, 1440, None)
        if goal is None:
            toast("الهدف اليومي لازم يكون رقم بالدقايق (٥ لحد ١٤٤٠)", "err")
            return
        collect_profile(save=True)

    def pick_term(t):
        state["term"] = None if state["term"] == t else t
        render_term_chips()
        safe_update(ui["term_row"])

    def render_term_chips():
        row = ui["term_row"]
        row.controls.clear()
        for t in ("الترم الأول", "الترم الثاني", "الترم الصيفي"):
            row.controls.append(chip(t, state["term"] == t, lambda e, t=t: pick_term(t)))

    def toggle_dark(e=None):
        collect_profile()
        data["settings"]["dark"] = not data["settings"]["dark"]
        save_data(data)
        rebuild_ui()

    # ------------------------------------------------------------------
    # المؤقت
    # ------------------------------------------------------------------
    def timer_seconds_for(mode):
        s = data["settings"]
        return (s["focus_min"] if mode == "focus" else s["break_min"]) * 60

    def timer_set_mode(mode):
        timer["mode"] = mode
        timer["total"] = timer["remaining"] = timer_seconds_for(mode)

    def log_study(minutes, completed=False):
        if minutes < 1:
            return
        today = date.today().isoformat()
        before = minutes_on(data, today)
        data["study_log"].append({"date": today, "minutes": int(minutes), "subject_id": timer["subject_id"]})
        goal = data["settings"]["daily_goal_min"]
        save_data(data)
        refresh_all()
        if before < goal <= before + minutes:
            toast("🎯 حققت هدف النهارده، برافو!", "ok")
        elif completed:
            toast(f"✅ خلّصت جلسة تركيز واتسجّل {fmt_minutes(minutes)}. خد استراحة", "ok")
        else:
            toast(f"اتسجّل {fmt_minutes(minutes)} مذاكرة", "ok")

    async def timer_loop(gen):
        while timer["running"] and timer["gen"] == gen:
            remaining = max(0, math.ceil(timer["end_at"] - time.monotonic()))
            if remaining != timer["remaining"]:
                timer["remaining"] = remaining
                tick_ui()
            if remaining <= 0:
                timer_finish()
                return
            await asyncio.sleep(0.4)

    def timer_start(e=None):
        if timer["running"]:
            return
        if timer["remaining"] <= 0:
            timer_set_mode(timer["mode"])
        timer["end_at"] = time.monotonic() + timer["remaining"]
        timer["running"] = True
        timer["gen"] += 1
        update_timer_ui()
        page.run_task(timer_loop, timer["gen"])

    def timer_pause(e=None):
        if not timer["running"]:
            return
        timer["remaining"] = max(0, math.ceil(timer["end_at"] - time.monotonic()))
        timer["running"] = False
        timer["gen"] += 1
        update_timer_ui()

    def timer_finish():
        """خلّص الجلسة (من الوقت أو بالتخطي) وسجّل اللي اتذاكر."""
        elapsed = timer["total"] - max(0, timer["remaining"])
        was_focus = timer["mode"] == "focus"
        completed = timer["remaining"] <= 0
        timer["running"] = False
        timer["gen"] += 1
        timer_set_mode("break" if was_focus else "focus")
        update_timer_ui()
        if was_focus:
            minutes = round(elapsed / 60) if completed else elapsed // 60
            log_study(minutes, completed=completed)
        elif completed:
            toast("الاستراحة خلصت، يلا نرجع نذاكر 💪", "info")

    def timer_skip(e=None):
        if timer["running"]:
            timer["remaining"] = max(0, math.ceil(timer["end_at"] - time.monotonic()))
        timer_finish()

    def timer_reset(e=None):
        if timer["running"]:
            timer["remaining"] = max(0, math.ceil(timer["end_at"] - time.monotonic()))
        elapsed = timer["total"] - timer["remaining"]
        was_focus = timer["mode"] == "focus"
        timer["running"] = False
        timer["gen"] += 1
        timer_set_mode(timer["mode"])
        update_timer_ui()
        if was_focus and elapsed // 60 >= 1:
            log_study(elapsed // 60)

    def pick_preset(focus, brk):
        if timer["running"]:
            toast("وقّف المؤقت الأول عشان تغيّر المدة", "info")
            return
        data["settings"]["focus_min"], data["settings"]["break_min"] = focus, brk
        save_data(data)
        timer_set_mode(timer["mode"])
        update_timer_ui()
        render_timer_controls()
        safe_update(page)

    def pick_timer_subject(sid):
        timer["subject_id"] = sid
        render_timer_subjects()
        safe_update(ui["timer_subjects"])

    def tick_ui():
        ui["timer_text"].value = mmss(timer["remaining"])
        total = max(1, timer["total"])
        ui["timer_ring"].value = max(0.0, min(1.0, 1 - timer["remaining"] / total))
        ui["mini_text"].value = mmss(timer["remaining"])
        for key in ("timer_text", "timer_ring", "mini_text"):
            safe_update(ui[key])

    def update_timer_ui():
        focus = timer["mode"] == "focus"
        color = T["primary"] if focus else T["success"]
        ui["timer_mode"].value = "وقت التركيز 🎯" if focus else "وقت الاستراحة ☕"
        ui["timer_mode"].color = color
        ui["timer_ring"].color = color
        ui["mini_box"].visible = timer["running"]
        acts = ui["timer_actions"]
        acts.controls.clear()
        if timer["running"]:
            acts.controls.append(pill("إيقاف مؤقت", icon="PAUSE", kind="tonal", on_click=timer_pause))
        else:
            acts.controls.append(pill("ابدأ" if timer["remaining"] == timer["total"] else "كمّل",
                                      icon="PLAY_ARROW", kind="primary" if focus else "success",
                                      on_click=timer_start))
        acts.controls.append(ibtn("REPLAY", timer_reset, tooltip="إعادة"))
        acts.controls.append(ibtn("SKIP_NEXT", timer_skip, tooltip="تخطي"))
        tick_ui()
        for key in ("timer_mode", "timer_actions", "mini_box"):
            safe_update(ui[key])

    def render_timer_controls():
        row = ui["timer_presets"]
        row.controls.clear()
        cur = (data["settings"]["focus_min"], data["settings"]["break_min"])
        for f, b in PRESETS:
            row.controls.append(chip(f"{f} / {b} د", cur == (f, b), lambda e, f=f, b=b: pick_preset(f, b)))

    def render_timer_subjects():
        row = ui["timer_subjects"]
        row.controls.clear()
        row.controls.append(chip("بدون مادة", timer["subject_id"] is None, lambda e: pick_timer_subject(None)))
        for s in data["subjects"]:
            row.controls.append(chip(s["name"], timer["subject_id"] == s["id"],
                                     lambda e, sid=s["id"]: pick_timer_subject(sid),
                                     color=s["color"], dot=s["color"]))

    def render_timer_today():
        today = date.today().isoformat()
        mins = minutes_on(data, today)
        sessions = sum(1 for e in data["study_log"] if e["date"] == today)
        goal = data["settings"]["daily_goal_min"]
        ui["timer_today"].value = f"النهارده: {fmt_minutes(mins)} من {fmt_minutes(goal)}  ·  {sessions} جلسة"

    # ------------------------------------------------------------------
    # الشاشات: الرئيسية
    # ------------------------------------------------------------------
    def go_tab(i):
        state["tab"] = i
        for idx, v in enumerate(views):
            v.visible = idx == i
        ui["title"].value = TITLES[i]
        try:
            ui["nav"].selected_index = i
        except Exception:
            pass
        refresh_all()

    def render_dashboard():
        col = ui["dash"]
        col.controls.clear()
        today = date.today()
        now = datetime.now()
        done, total = overall_progress(data)
        pct = int(round(done * 100 / total)) if total else 0
        name = data["profile"]["name"].split(" ")[0] if data["profile"]["name"] else "يا بطل"
        quote = QUOTES[today.toordinal() % len(QUOTES)]

        ring = ft.ProgressRing(value=pct / 100, width=84, height=84, stroke_width=8,
                               color="#FFFFFF", bgcolor=ft.Colors.with_opacity(0.25, "#FFFFFF"))
        ring_box = ft.Stack(width=84, height=84, controls=[
            ring,
            ft.Container(width=84, height=84, alignment=center(),
                         content=txt(f"{pct}%", size=20, weight=ft.FontWeight.BOLD, color="#FFFFFF")),
        ])
        hero = ft.Container(
            padding=20, border_radius=22,
            gradient=ft.LinearGradient(begin=ft.Alignment(-1, -1), end=ft.Alignment(1, 1),
                                       colors=[T["hero1"], T["hero2"]]),
            content=ft.Row([
                ft.Column([
                    txt(f"{greeting(now)}،", size=14, color="#E0E7FF"),
                    txt(name, size=24, weight=ft.FontWeight.BOLD, color="#FFFFFF"),
                    txt(quote, size=12, color="#E0E7FF"),
                ], spacing=4, expand=True),
                ft.Column([ring_box, txt(f"{done}/{total} درس", size=12, color="#E0E7FF")],
                          spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=12),
        )
        col.controls.append(hero)

        if not data["subjects"]:
            col.controls.append(card(ft.Column([
                txt("ابدأ رحلتك 🚀", size=18, weight=ft.FontWeight.BOLD),
                txt("ضيف أول مادة، وقسّمها لوحدات ودروس، وبعدها علّم اللي خلّصته وشوف تقدّمك.",
                    size=13, color=T["sub"]),
                pill("إضافة أول مادة", icon="ADD", on_click=lambda e: (go_tab(1), subject_dialog())),
            ], spacing=10)))

        # إحصائيات سريعة
        streak = current_streak(data, today)
        units_done, units_total = completed_units_count(data), total_units_count(data)
        today_min = minutes_on(data, today.isoformat())
        goal = data["settings"]["daily_goal_min"]

        def tile(icon, color, value, label):
            return ft.Container(
                expand=1, padding=12, border_radius=16, bgcolor=T["card"],
                border=border_all(1, T["line"]),
                content=ft.Column([
                    ft.Icon(ico(icon), size=22, color=color),
                    txt(value, size=18, weight=ft.FontWeight.BOLD),
                    txt(label, size=11, color=T["sub"]),
                ], spacing=2),
            )

        col.controls.append(ft.Row([
            tile("LOCAL_FIRE_DEPARTMENT", "#F97316", f"{streak} يوم", "أيام ورا بعض"),
            tile("TASK_ALT", T["success"], f"{units_done}/{units_total}", "وحدات خلصت"),
            tile("TIMER", T["primary"], fmt_minutes(today_min), "مذاكرة النهارده"),
        ], spacing=10))

        goal_frac = min(1.0, today_min / goal) if goal else 0
        col.controls.append(card(ft.Column([
            ft.Row([txt("هدف النهارده", size=15, weight=ft.FontWeight.BOLD),
                    txt(f"{fmt_minutes(today_min)} / {fmt_minutes(goal)}", size=13, color=T["sub"])],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            progress_bar(goal_frac, T["success"] if goal_frac >= 1 else T["primary"], height=10),
            pill("ابدأ جلسة مذاكرة", icon="PLAY_ARROW", small=True, kind="tonal",
                 on_click=lambda e: go_tab(3)),
        ], spacing=10)))

        # أقرب امتحان
        upcoming = sorted((x for x in data["exams"] if days_until(x["date"], today) >= 0),
                          key=lambda x: x["date"])
        if upcoming:
            x = upcoming[0]
            n = days_until(x["date"], today)
            d = parse_date(x["date"])
            sub = subject_name(x["subject_id"])
            col.controls.append(card(ft.Row([
                exam_badge(n),
                ft.Column([
                    txt("أقرب امتحان", size=12, color=T["sub"]),
                    txt(x["title"], size=16, weight=ft.FontWeight.BOLD),
                    txt(f"{AR_DAYS[d.weekday()]} {d.day}/{d.month}" + (f"  ·  {sub}" if sub else ""),
                        size=12, color=T["sub"]),
                ], spacing=2, expand=True),
            ], spacing=14), on_click=lambda e: go_tab(2)))

        # كمّل من حيث وقفت
        nxt = next_lesson(data)
        if nxt:
            s, u, l = nxt

            def mark_done(e, s=s, u=u, l=l):
                toggle_lesson(s, u, l)

            def study_it(e, s=s):
                timer["subject_id"] = s["id"]
                go_tab(3)

            col.controls.append(card(ft.Column([
                ft.Row([ft.Icon(ico("FLAG"), size=18, color=s["color"]),
                        txt("كمّل من حيث وقفت", size=15, weight=ft.FontWeight.BOLD)], spacing=8),
                txt(l["title"], size=16, weight=ft.FontWeight.W_600),
                txt(f"{s['name']}  ›  {u['name']}", size=12, color=T["sub"]),
                ft.Row([pill("خلّصته", icon="CHECK_CIRCLE", small=True, kind="success", on_click=mark_done),
                        pill("ذاكره بالمؤقت", icon="TIMER", small=True, kind="tonal", on_click=study_it)],
                       spacing=8, wrap=True, run_spacing=8),
            ], spacing=8)))
        elif data["subjects"] and total:
            col.controls.append(card(ft.Column([
                txt("🎉 خلّصت كل الدروس!", size=17, weight=ft.FontWeight.BOLD),
                txt("ضيف دروس جديدة أو راجع اللي فات.", size=13, color=T["sub"]),
            ], spacing=6)))

        # رسم أسبوعي
        days = [today - timedelta(days=i) for i in range(6, -1, -1)]
        vals = [minutes_on(data, d.isoformat()) for d in days]
        top = max(max(vals), goal, 1)
        bars = []
        for d, v in zip(days, vals):
            h = max(6, int(90 * v / top)) if v else 6
            is_today = d == today
            bars.append(ft.Column([
                txt(str(v) if v else "", size=10, color=T["sub"]),
                ft.Container(width=22, height=h, border_radius=7,
                             bgcolor=(T["primary"] if is_today else T["primary_soft"]) if v else T["soft"]),
                txt(AR_DAYS_SHORT[d.weekday()], size=10,
                    color=T["primary"] if is_today else T["sub"],
                    weight=ft.FontWeight.BOLD if is_today else None),
            ], spacing=4, horizontal_alignment=ft.CrossAxisAlignment.CENTER))
        col.controls.append(card(ft.Column([
            ft.Row([txt("آخر ٧ أيام (بالدقايق)", size=15, weight=ft.FontWeight.BOLD),
                    txt(f"المجموع {fmt_minutes(sum(vals))}", size=12, color=T["sub"])],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Row(bars, alignment=ft.MainAxisAlignment.SPACE_AROUND,
                   vertical_alignment=ft.CrossAxisAlignment.END),
        ], spacing=14)))
        col.controls.append(ft.Container(height=12))

    # ------------------------------------------------------------------
    # الشاشات: المواد
    # ------------------------------------------------------------------
    def build_lesson_row(subj, unit, lesson):
        done = lesson["completed"]
        return ft.Container(
            padding=padsym(0, 0),
            content=ft.Row([
                ibtn("CHECK_CIRCLE" if done else "RADIO_BUTTON_UNCHECKED",
                     lambda e: toggle_lesson(subj, unit, lesson),
                     color=T["success"] if done else T["sub"], size=24),
                ft.Container(
                    expand=True, ink=True, border_radius=8,
                    padding=padsym(2, 8),
                    on_click=lambda e: edit_lesson(unit, lesson),
                    content=txt(lesson["title"], size=14,
                                color=T["sub"] if done else T["text"],
                                weight=ft.FontWeight.NORMAL if done else ft.FontWeight.W_500),
                ),
                ibtn("STAR" if lesson["starred"] else "STAR_BORDER",
                     lambda e: toggle_star(lesson),
                     color="#F59E0B" if lesson["starred"] else T["sub"], size=22),
            ], spacing=0, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )

    def build_unit(subj, unit, lessons_shown, filtering):
        done_n, total_n = lesson_counts(unit["lessons"])
        finished = is_unit_completed(unit)
        collapsed = unit["id"] in state["collapsed"]
        header = ft.Container(
            ink=True, border_radius=10, on_click=lambda e: toggle_collapsed(unit["id"]),
            content=ft.Row([
                ft.Icon(ico("CHECK_CIRCLE" if finished else "RADIO_BUTTON_UNCHECKED"), size=22,
                        color=T["success"] if finished else T["sub"]),
                txt(unit["name"], size=15, weight=ft.FontWeight.BOLD,
                    color=T["success"] if finished else T["text"], expand=True),
                ft.Container(padding=padsym(8, 2), border_radius=12,
                             bgcolor=T["success_soft"] if finished else T["soft"],
                             content=txt(f"{done_n}/{total_n}", size=12,
                                         color=T["success"] if finished else T["sub"])),
                ft.Icon(ico("EXPAND_LESS" if not collapsed else "EXPAND_MORE"), size=20, color=T["sub"]),
            ], spacing=8, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        )
        kids = [header, progress_bar(done_n / total_n if total_n else 0, subj["color"], height=6)]
        if not collapsed:
            if lessons_shown:
                kids += [build_lesson_row(subj, unit, l) for l in lessons_shown]
            elif not filtering:
                kids.append(txt("مفيش دروس لسه في الوحدة دي.", size=12, color=T["sub"]))
            if not filtering:
                acts = [pill("درس", icon="ADD", small=True, kind="tonal", on_click=lambda e: add_lesson(unit)),
                        pill("عدة دروس", icon="PLAYLIST_ADD", small=True, kind="soft",
                             on_click=lambda e: add_many_lessons(unit))]
                if total_n:
                    if finished:
                        acts.append(pill("إلغاء التحديد", icon="UNDO", small=True, kind="soft",
                                         on_click=lambda e: set_all(unit, False)))
                    else:
                        acts.append(pill("تحديد الكل", icon="DONE_ALL", small=True, kind="soft",
                                         on_click=lambda e: set_all(unit, True)))
                kids.append(ft.Row(acts, wrap=True, spacing=6, run_spacing=6))
                kids.append(ft.Row([ibtn("EDIT_OUTLINED", lambda e: edit_unit(unit), size=18, tooltip="تعديل الوحدة"),
                                    ibtn("DELETE_OUTLINE", lambda e: delete_unit(subj, unit),
                                         color=T["danger"], size=18, tooltip="حذف الوحدة")],
                                   spacing=0))
        return ft.Container(
            padding=12, border_radius=14,
            bgcolor=T["success_soft"] if finished else T["soft"],
            border=border_all(1, T["success"] if finished else T["line"]),
            content=ft.Column(kids, spacing=6),
        )

    def render_subjects():
        col = ui["subjects_col"]
        col.controls.clear()
        q = (state["query"] or "").strip().lower()
        only_open = state["only_open"]
        filtering = bool(q) or only_open
        shown = 0

        for subj in data["subjects"]:
            unit_blocks = []
            for unit in subj["units"]:
                lessons = []
                for l in unit["lessons"]:
                    if only_open and l["completed"]:
                        continue
                    if q and not (q in l["title"].lower() or q in unit["name"].lower()
                                  or q in subj["name"].lower()):
                        continue
                    lessons.append(l)
                if filtering and not lessons:
                    continue
                unit_blocks.append(build_unit(subj, unit, lessons if filtering else unit["lessons"], filtering))
            if filtering and not unit_blocks:
                continue

            done_n, total_n = lesson_counts(all_lessons(subj))
            frac = done_n / total_n if total_n else 0
            collapsed = subj["id"] in state["collapsed"]
            head = ft.Container(
                ink=True, border_radius=12, on_click=lambda e, sid=subj["id"]: toggle_collapsed(sid),
                content=ft.Row([
                    ft.Container(width=40, height=40, border_radius=12,
                                 bgcolor=ft.Colors.with_opacity(0.15, subj["color"]), alignment=center(),
                                 content=ft.Icon(ico("MENU_BOOK"), size=22, color=subj["color"])),
                    ft.Column([
                        txt(subj["name"], size=17, weight=ft.FontWeight.BOLD),
                        txt(f"{len(subj['units'])} وحدة · {done_n}/{total_n} درس", size=12, color=T["sub"]),
                    ], spacing=1, expand=True),
                    txt(f"{int(round(frac * 100))}%", size=15, weight=ft.FontWeight.BOLD, color=subj["color"]),
                    ft.Icon(ico("EXPAND_MORE" if collapsed else "EXPAND_LESS"), size=20, color=T["sub"]),
                ], spacing=10, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            )
            kids = [head, progress_bar(frac, subj["color"], height=8)]
            if not collapsed:
                kids += unit_blocks
                if not filtering:
                    if not subj["units"]:
                        kids.append(txt("لسه مفيش وحدات. اضغط «وحدة» وابدأ.", size=12, color=T["sub"]))
                    kids.append(ft.Row([
                        pill("وحدة", icon="CREATE_NEW_FOLDER_OUTLINED", small=True, kind="tonal",
                             on_click=lambda e, s=subj: add_unit(s)),
                        ft.Container(expand=True),
                        ibtn("EDIT_OUTLINED", lambda e, s=subj: subject_dialog(s), size=20, tooltip="تعديل المادة"),
                        ibtn("DELETE_OUTLINE", lambda e, s=subj: delete_subject(s),
                             color=T["danger"], size=20, tooltip="حذف المادة"),
                    ], vertical_alignment=ft.CrossAxisAlignment.CENTER))
            col.controls.append(card(ft.Column(kids, spacing=10), padding=14))
            shown += 1

        if not data["subjects"]:
            col.controls.append(empty_state("MENU_BOOK_OUTLINED", "لسه مفيش مواد",
                                            "اضغط «مادة جديدة» وابدأ تنظّم مذاكرتك."))
        elif shown == 0:
            col.controls.append(empty_state("SEARCH", "مفيش نتايج", "جرّب كلمة تانية أو شيل الفلتر."))
        col.controls.append(ft.Container(height=12))

        ui["filter_open"].content = chip("غير المذاكر بس", state["only_open"], toggle_only_open).content
        ui["filter_open"].bgcolor = T["primary"] if state["only_open"] else T["soft"]
        ui["filter_open"].border = border_all(1, T["primary"] if state["only_open"] else T["line"])

    def toggle_only_open(e=None):
        state["only_open"] = not state["only_open"]
        render_subjects()
        safe_update(page)

    def on_search(e):
        state["query"] = e.control.value or ""
        render_subjects()
        safe_update(ui["subjects_col"])
        safe_update(ui["filter_open"])

    # ------------------------------------------------------------------
    # الشاشات: الامتحانات
    # ------------------------------------------------------------------
    def render_exams():
        col = ui["exams_col"]
        col.controls.clear()
        today = date.today()
        if not data["exams"]:
            col.controls.append(empty_state("EVENT_NOTE_OUTLINED", "مفيش امتحانات",
                                            "ضيف مواعيد امتحاناتك وهنعدّلك الأيام الباقية."))
        items = sorted(data["exams"], key=lambda x: (days_until(x["date"], today) < 0, x["date"]))
        for x in items:
            n = days_until(x["date"], today)
            d = parse_date(x["date"])
            s = find_subject(x["subject_id"]) if x["subject_id"] else None
            meta = f"{AR_DAYS[d.weekday()]} {d.day}/{d.month}/{d.year}"
            kids = [txt(x["title"], size=16, weight=ft.FontWeight.BOLD,
                        color=T["sub"] if n < 0 else T["text"]),
                    txt(meta, size=12, color=T["sub"])]
            if s:
                kids.append(ft.Row([ft.Container(width=9, height=9, border_radius=5, bgcolor=s["color"]),
                                    txt(s["name"], size=12, color=T["sub"])], spacing=6))
            if x["note"]:
                kids.append(txt(x["note"], size=12, color=T["sub"]))
            col.controls.append(card(ft.Row([
                exam_badge(n),
                ft.Column(kids, spacing=3, expand=True),
                ft.Column([ibtn("EDIT_OUTLINED", lambda e, x=x: exam_dialog(x), size=19),
                           ibtn("DELETE_OUTLINE", lambda e, x=x: delete_exam(x), color=T["danger"], size=19)],
                          spacing=0),
            ], spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER)))
        col.controls.append(ft.Container(height=12))

    # ------------------------------------------------------------------
    # الشاشات: حسابي (الجزء المتغيّر)
    # ------------------------------------------------------------------
    def render_profile_dynamic():
        col = ui["profile_dyn"]
        col.controls.clear()
        done, total = overall_progress(data)

        def stat(label, value):
            return ft.Container(expand=1, padding=12, border_radius=14, bgcolor=T["soft"],
                                content=ft.Column([txt(value, size=17, weight=ft.FontWeight.BOLD),
                                                   txt(label, size=11, color=T["sub"])], spacing=2))

        col.controls.append(card(ft.Column([
            txt("إحصائياتك", size=16, weight=ft.FontWeight.BOLD),
            ft.Row([stat("دروس خلصت", str(done)), stat("مواد", str(len(data["subjects"])))], spacing=10),
            ft.Row([stat("إجمالي المذاكرة", fmt_minutes(total_minutes(data))),
                    stat("أطول سلسلة أيام", f"{best_streak(data)} يوم")], spacing=10),
        ], spacing=10)))

        tiles = []
        for icon, title, desc, ok in compute_badges(data):
            tiles.append(ft.Container(
                width=100, padding=10, border_radius=14,
                bgcolor=T["warn_soft"] if ok else T["soft"],
                border=border_all(1, T["warn"] if ok else T["line"]),
                content=ft.Column([
                    ft.Icon(ico(icon if ok else "LOCK_OUTLINE"), size=26, color=T["warn"] if ok else T["sub"]),
                    txt(title, size=12, weight=ft.FontWeight.BOLD, color=T["text"] if ok else T["sub"],
                        text_align=ft.TextAlign.CENTER),
                    txt(desc, size=10, color=T["sub"], text_align=ft.TextAlign.CENTER),
                ], spacing=3, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
            ))
        got = sum(1 for b in compute_badges(data) if b[3])
        col.controls.append(card(ft.Column([
            ft.Row([txt("أوسمة الإنجاز", size=16, weight=ft.FontWeight.BOLD),
                    txt(f"{got}/{len(tiles)}", size=13, color=T["sub"])],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ft.Row(tiles, wrap=True, spacing=8, run_spacing=8, alignment=ft.MainAxisAlignment.CENTER),
        ], spacing=12)))

    # ------------------------------------------------------------------
    # تجميع التحديثات
    # ------------------------------------------------------------------
    def refresh_all():
        render_dashboard()
        render_subjects()
        render_exams()
        render_timer_subjects()
        render_timer_controls()
        render_timer_today()
        render_profile_dynamic()
        safe_update(page)

    # ------------------------------------------------------------------
    # بناء الواجهة
    # ------------------------------------------------------------------
    def scroll_col(key):
        col = ft.Column(spacing=14, expand=True, scroll=ft.ScrollMode.AUTO)
        ui[key] = col
        return col

    def build_ui():
        set_theme(data["settings"]["dark"])
        page.theme_mode = ft.ThemeMode.DARK if data["settings"]["dark"] else ft.ThemeMode.LIGHT
        page.bgcolor = T["bg"]
        try:
            page.theme = ft.Theme(color_scheme_seed=T["primary"])
            page.dark_theme = ft.Theme(color_scheme_seed=T["primary"])
        except Exception:
            pass

        views.clear()
        s = data["settings"]
        if not timer["running"]:
            timer_set_mode(timer["mode"])

        # ---------- الرئيسية
        dash = scroll_col("dash")
        views.append(ft.Container(content=dash, expand=True, padding=pad(16, 6, 16, 0)))

        # ---------- المواد
        ui["filter_open"] = chip("غير المذاكر بس", False, toggle_only_open)
        search = ft.TextField(label="دوّر في المواد والدروس", on_change=on_search,
                              value=state["query"])
        sub_list = ft.Column(spacing=12)
        ui["subjects_col"] = sub_list
        sub_view = ft.Column([
            ft.Row([txt("موادي", size=22, weight=ft.FontWeight.BOLD),
                    pill("مادة جديدة", icon="ADD", on_click=lambda e: subject_dialog())],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            search,
            ft.Row([ui["filter_open"]]),
            sub_list,
        ], spacing=12, expand=True, scroll=ft.ScrollMode.AUTO)
        views.append(ft.Container(content=sub_view, expand=True, padding=pad(16, 6, 16, 0), visible=False))

        # ---------- الامتحانات
        ex_list = ft.Column(spacing=12)
        ui["exams_col"] = ex_list
        ex_view = ft.Column([
            ft.Row([txt("الامتحانات", size=22, weight=ft.FontWeight.BOLD),
                    pill("امتحان جديد", icon="ADD", on_click=lambda e: exam_dialog())],
                   alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
            ex_list,
        ], spacing=12, expand=True, scroll=ft.ScrollMode.AUTO)
        views.append(ft.Container(content=ex_view, expand=True, padding=pad(16, 6, 16, 0), visible=False))

        # ---------- المؤقت
        ui["timer_text"] = txt(mmss(timer["remaining"]), size=46, weight=ft.FontWeight.BOLD)
        ui["timer_ring"] = ft.ProgressRing(value=0.0, width=240, height=240, stroke_width=12,
                                           color=T["primary"], bgcolor=T["soft"])
        ui["timer_mode"] = txt("", size=15, weight=ft.FontWeight.W_600, color=T["primary"])
        ui["timer_actions"] = ft.Row(alignment=ft.MainAxisAlignment.CENTER,
                                     vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=8)
        ui["timer_presets"] = ft.Row(wrap=True, spacing=8, run_spacing=8)
        ui["timer_subjects"] = ft.Row(wrap=True, spacing=8, run_spacing=8)
        ui["timer_today"] = txt("", size=12, color=T["sub"], text_align=ft.TextAlign.CENTER)
        dial = ft.Stack(width=240, height=240, controls=[
            ui["timer_ring"],
            ft.Container(width=240, height=240, alignment=center(),
                         content=ft.Column([ui["timer_mode"], ui["timer_text"]],
                                           spacing=4, tight=True,
                                           horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                                           alignment=ft.MainAxisAlignment.CENTER)),
        ])
        timer_view = ft.Column([
            ft.Container(content=dial, alignment=center(), padding=pad(0, 8, 0, 0)),
            ui["timer_actions"],
            ui["timer_today"],
            card(ft.Column([txt("مدة الجلسة (تركيز / استراحة)", size=13, color=T["sub"]),
                            ui["timer_presets"]], spacing=10)),
            card(ft.Column([txt("بتذاكر إيه؟", size=13, color=T["sub"]),
                            ui["timer_subjects"]], spacing=10)),
            ft.Container(height=12),
        ], spacing=14, expand=True, scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        views.append(ft.Container(content=timer_view, expand=True, padding=pad(16, 6, 16, 0), visible=False))

        # ---------- حسابي
        p = data["profile"]
        ui["avatar_box"] = ft.Container(width=92, height=92, border_radius=46)
        render_avatar()
        ui["f_name"] = ft.TextField(label="الاسم الكامل", value=p["name"])
        ui["f_phone"] = ft.TextField(label="رقم التليفون (اختياري)", value=p["phone"],
                                     keyboard_type=ft.KeyboardType.PHONE)
        ui["f_birth"] = ft.TextField(label="تاريخ الميلاد (مثال: 2005-08-15)", value=p["birth_date"])
        ui["f_year"] = ft.TextField(label="السنة الدراسية (مثال: الصف الثالث الثانوي)",
                                    value=p["academic_year"])
        ui["f_goal"] = ft.TextField(label="هدف المذاكرة اليومي (بالدقايق)",
                                    value=str(s["daily_goal_min"]), keyboard_type=ft.KeyboardType.NUMBER)
        ui["term_row"] = ft.Row(wrap=True, spacing=8, run_spacing=8)
        render_term_chips()
        ui["profile_dyn"] = ft.Column(spacing=14)

        profile_card = card(ft.Column([
            ft.Row([
                ft.Column([ui["avatar_box"],
                           pill("اختيار صورة", icon="UPLOAD", small=True, kind="soft", on_click=pick_avatar)],
                          spacing=8, horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                ft.Column([txt("الملف الشخصي", size=20, weight=ft.FontWeight.BOLD),
                           txt("بياناتك بتفضل على جهازك بس.", size=12, color=T["sub"])],
                          spacing=4, expand=True),
            ], spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ui["f_name"], ui["f_phone"], ui["f_birth"], ui["f_year"],
            txt("الترم", size=13, color=T["sub"]), ui["term_row"],
            ui["f_goal"],
            pill("حفظ البيانات", icon="SAVE", on_click=save_profile, expand=True),
        ], spacing=12))

        dark_switch = ft.Switch(value=data["settings"]["dark"], on_change=toggle_dark)
        settings_card = card(ft.Row([
            ft.Icon(ico("DARK_MODE"), color=T["primary"]),
            txt("الوضع الليلي", size=15, weight=ft.FontWeight.W_600, expand=True),
            dark_switch,
        ], vertical_alignment=ft.CrossAxisAlignment.CENTER))

        profile_view = ft.Column([profile_card, settings_card, ui["profile_dyn"], ft.Container(height=12)],
                                 spacing=14, expand=True, scroll=ft.ScrollMode.AUTO)
        views.append(ft.Container(content=profile_view, expand=True, padding=pad(16, 6, 16, 0), visible=False))

        # ---------- الهيدر
        ui["title"] = txt(TITLES[state["tab"]], size=20, weight=ft.FontWeight.BOLD)
        ui["mini_text"] = txt(mmss(timer["remaining"]), size=13, weight=ft.FontWeight.BOLD, color="#FFFFFF")
        ui["mini_box"] = ft.Container(
            visible=timer["running"], padding=padsym(10, 4), border_radius=14, bgcolor=T["primary"],
            on_click=lambda e: go_tab(3),
            content=ft.Row([ft.Icon(ico("TIMER"), size=14, color="#FFFFFF"), ui["mini_text"]],
                           spacing=4, tight=True),
        )
        header = ft.Container(
            padding=pad(16, 10, 8, 4),
            content=ft.Row([
                ft.Row([ft.Icon(ico("SCHOOL"), color=T["primary"], size=26), ui["title"]], spacing=8),
                ft.Row([ui["mini_box"],
                        ibtn("LIGHT_MODE" if data["settings"]["dark"] else "DARK_MODE", toggle_dark,
                             color=T["sub"], tooltip="الوضع الليلي")], spacing=4),
            ], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        )

        for i, v in enumerate(views):
            v.visible = i == state["tab"]

        ui["nav"] = ft.NavigationBar(
            selected_index=state["tab"], bgcolor=T["nav"], indicator_color=T["primary_soft"],
            on_change=lambda e: go_tab(int(e.control.selected_index)),
            destinations=[
                ft.NavigationBarDestination(icon=ico("HOME_OUTLINED"), selected_icon=ico("HOME"), label="الرئيسية"),
                ft.NavigationBarDestination(icon=ico("MENU_BOOK_OUTLINED"), selected_icon=ico("MENU_BOOK"), label="المواد"),
                ft.NavigationBarDestination(icon=ico("EVENT_NOTE_OUTLINED"), selected_icon=ico("EVENT_NOTE"), label="الامتحانات"),
                ft.NavigationBarDestination(icon=ico("TIMER_OUTLINED"), selected_icon=ico("TIMER"), label="المؤقت"),
                ft.NavigationBarDestination(icon=ico("PERSON_OUTLINE"), selected_icon=ico("PERSON"), label="حسابي"),
            ],
        )
        page.navigation_bar = ui["nav"]

        root = ft.SafeArea(expand=True, content=ft.Column(
            [header, ft.Column(views, expand=True, spacing=0)], expand=True, spacing=0))
        page.controls.clear()
        page.add(root)
        update_timer_ui()
        refresh_all()

    def rebuild_ui():
        build_ui()

    timer_set_mode("focus")
    build_ui()


if __name__ == "__main__":
    if hasattr(ft, "run"):
        ft.run(main)
    else:
        ft.app(target=main)