# screens/test_sets.py - test sets. Teacher: build tests, review questions, publish, see results and flags.
# Student: take a published test with timer, leave detection and copy/paste blocked.
import threading
import time
import traceback
import uuid

import flet as ft

from screens.theme import TEXT, MUTED, ACCENT, RED, field, primary_button, card, section_title
from services import api, db

LETTERS = ["a", "b", "c", "d"]
ACTIVE = {}   # token -> attempt id of the test being taken now
TYPE_OPTIONS = [
    ("mcq", "Multiple choice"),
    ("fill_blank", "Fill in the blank"),
    ("short", "Short answer"),
    ("match", "Match the following"),
    ("true_false", "True or false"),
]
TYPE_LABEL = dict(TYPE_OPTIONS)
TYPE_HEADING = {
    "mcq": "MULTIPLE CHOICE",
    "fill_blank": "FILL IN THE BLANKS",
    "short": "SHORT ANSWER",
    "match": "MATCH THE FOLLOWING",
    "true_false": "TRUE OR FALSE",
}


def _marks(value):
    """Positive marks with up to 2 decimals, such as 2, 2.5 or 0.75. None if invalid."""
    try:
        v = float(str(value).strip())
    except ValueError:
        return None
    if v <= 0 or v > 1000 or abs(v * 100 - round(v * 100)) > 1e-9:
        return None
    return round(v, 2)


def _whole(value, low, high):
    try:
        v = int(str(value).strip())
    except ValueError:
        return None
    return v if low <= v <= high else None


def _fmt(n):
    """Shows 5 for 5.0 and 2.5 for 2.5."""
    return f"{float(n):g}"


def _say(page, label, text, color=MUTED):
    label.value = text
    label.color = color
    page.update()


# =====================================================================
# TEACHER
# =====================================================================
def teacher_tests(page, token, show):
    root = ft.Column(spacing=14, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    status = ft.Text(color=MUTED)
    list_box = ft.Column(spacing=10)

    # ---- create-test form ----
    title_f = field("Test title")
    subject_f = field("Subject, e.g. Physics")
    class_f = field("Class (leave empty for all classes)")
    total_f = field("Total marks, e.g. 20 or 10.5", keyboard_type=ft.KeyboardType.NUMBER)
    minutes_f = field("Time limit in minutes", keyboard_type=ft.KeyboardType.NUMBER)
    cheat_on = ft.Switch(label="Check for cheating", value=True)
    flag_f = field("Flag after how many exits", keyboard_type=ft.KeyboardType.NUMBER)
    flag_f.value = "1"
    auto_f = field("Auto-submit after how many exits", keyboard_type=ft.KeyboardType.NUMBER)
    auto_f.value = "2"

    def create(e):
        total = _marks(total_f.value)
        minutes = _whole(minutes_f.value, 1, 300)
        flag = _whole(flag_f.value, 1, 50)
        auto = _whole(auto_f.value, 1, 50)
        if not title_f.value.strip():
            return _say(page, status, "Enter a title.", RED)
        if total is None:
            return _say(page, status, "Total marks must be a number, like 20 or 10.5.", RED)
        if minutes is None:
            return _say(page, status, "Time limit must be 1 to 300 minutes.", RED)
        if flag is None or auto is None or auto < flag:
            return _say(page, status, "Auto-submit must be the same as or after the flag.", RED)
        try:
            res = api.call("create-test", token, title=title_f.value.strip(),
                           subject=subject_f.value.strip(), class_name=class_f.value.strip(),
                           total_marks=total, time_limit_minutes=minutes,
                           cheating={"enabled": bool(cheat_on.value), "flag_after": flag,
                                     "auto_submit_after": auto})
        except api.ApiError as ex:
            return _say(page, status, str(ex), RED)
        show_builder(res["id"], title_f.value.strip())

    create_card = card(
        section_title("Create a test"),
        title_f, subject_f, class_f, total_f, minutes_f,
        section_title("Cheating check"),
        cheat_on, flag_f, auto_f,
        ft.Text("Exit = the student leaves the test screen. Flagged tests are marked for you to review. "
                "Students are never told.", color=MUTED, size=12),
        primary_button("Create test", create, icon=ft.Icons.ADD),
    )

    # ---- test list ----
    def publish(test_id, make_public):
        try:
            api.call("publish-test", token, test_id=test_id, publish=make_public)
            status.color, status.value = ACCENT, ("Published." if make_public else "Unpublished.")
        except api.ApiError as ex:
            status.color, status.value = RED, str(ex)
        load_list()

    def load_list():
        list_box.controls.clear()
        try:
            tests = api.call("list-tests", token).get("tests", [])
        except api.ApiError as ex:
            list_box.controls.append(ft.Text(str(ex), color=RED))
            page.update()
            return
        if not tests:
            list_box.controls.append(ft.Text("No tests yet. Create one above.", color=MUTED))
        for t in tests:
            where = t.get("class_name") or "All classes"
            state = "Published" if t.get("published") else "Draft"
            list_box.controls.append(card(
                ft.Text(t["title"], weight=ft.FontWeight.BOLD, color=TEXT),
                ft.Text(f"{t.get('subject') or 'No subject'} · {where} · {_fmt(t['total_marks'])} marks · "
                        f"{t['time_limit_minutes']} min · {state}", color=MUTED, size=13),
                ft.Row([
                    ft.OutlinedButton("Questions", on_click=lambda e, x=t: show_builder(x["id"], x["title"])),
                    ft.OutlinedButton("Results", on_click=lambda e, x=t: show_results(x["id"], x["title"])),
                ], wrap=True, spacing=8),
                primary_button("Unpublish" if t.get("published") else "Publish",
                               lambda e, x=t: publish(x["id"], not x.get("published")),
                               icon=ft.Icons.PUBLIC),
            ))
        page.update()

    def show_list():
        root.controls = [status, create_card, ft.Text("Your tests", size=18, weight=ft.FontWeight.BOLD, color=TEXT), list_box]
        load_list()
        page.update()

    # ---- question builder ----
    def show_builder(test_id, title):
        q_list = ft.Column(spacing=8)
        b_status = ft.Text(color=MUTED)
        type_dd = ft.Dropdown(label="Question type", value="mcq",
                              options=[ft.dropdown.Option(key=k, text=v) for k, v in TYPE_OPTIONS])
        prompt_f = field("Question")
        marks_f = field("Marks, e.g. 1 or 2.5", keyboard_type=ft.KeyboardType.NUMBER)
        opt_fs = [field(f"Option {l.upper()}") for l in LETTERS]
        answer_dd = ft.Dropdown(label="Correct option",
                                options=[ft.dropdown.Option(key=l, text=l.upper()) for l in LETTERS])
        tf_dd = ft.Dropdown(label="Correct answer", options=[
            ft.dropdown.Option(key="true", text="True"), ft.dropdown.Option(key="false", text="False")])
        accepted_f = field("Accepted answers, separated by /  (e.g. water / H2O)")
        points_f = field("Marking points for the AI, e.g. mentions water and sunlight")
        left_fs = [field(f"Left item {i + 1}") for i in range(3)]
        right_fs = [field(f"Matching item {i + 1}") for i in range(3)]
        shuffle_sw = ft.Switch(label="Shuffle options for each student", value=True)

        mcq_box = ft.Column([*opt_fs, answer_dd], spacing=8)
        tf_box = ft.Column([tf_dd], spacing=8, visible=False)
        text_box = ft.Column([accepted_f], spacing=8, visible=False)
        points_box = ft.Column([points_f], spacing=8, visible=False)
        match_box = ft.Column([ft.Column([left_fs[i], right_fs[i]], spacing=6) for i in range(3)],
                              spacing=10, visible=False)

        def add_pair(e):
            if len(left_fs) >= 10:
                return _say(page, b_status, "A question can have up to 10 pairs.", RED)
            n = len(left_fs) + 1
            left_fs.append(field(f"Left item {n}"))
            right_fs.append(field(f"Matching item {n}"))
            match_box.controls.insert(len(match_box.controls) - 1,
                                      ft.Column([left_fs[-1], right_fs[-1]], spacing=6))
            page.update()

        match_box.controls.append(ft.OutlinedButton("Add another pair", icon=ft.Icons.ADD, on_click=add_pair))

        def on_type(e=None):
            t = type_dd.value
            mcq_box.visible = t == "mcq"
            tf_box.visible = t == "true_false"
            text_box.visible = t in ("fill_blank", "short")
            points_box.visible = t == "short"
            match_box.visible = t == "match"
            page.update()

        type_dd.on_change = on_type

        def save_question(e):
            qtype = type_dd.value
            prompt = prompt_f.value.strip()
            marks = _marks(marks_f.value)
            if not prompt:
                return _say(page, b_status, "Write the question.", RED)
            if marks is None:
                return _say(page, b_status, "Marks must be a number, like 1 or 2.5.", RED)
            payload = {"test_id": test_id, "question_type": qtype, "prompt": prompt,
                       "marks": marks, "shuffle_options": bool(shuffle_sw.value)}
            if qtype == "mcq":
                payload["options"] = [f.value.strip() for f in opt_fs]
                if not answer_dd.value:
                    return _say(page, b_status, "Choose the correct option.", RED)
                payload["answer"] = answer_dd.value
            elif qtype == "true_false":
                if not tf_dd.value:
                    return _say(page, b_status, "Choose the correct answer.", RED)
                payload["answer"] = tf_dd.value
            elif qtype in ("fill_blank", "short"):
                payload["accepted_answers"] = [a.strip() for a in accepted_f.value.split("/") if a.strip()]
                payload["marking_points"] = points_f.value.strip()
                if not payload["accepted_answers"]:
                    return _say(page, b_status, "Enter at least one correct answer.", RED)
            else:
                pairs = [(l.value.strip(), r.value.strip()) for l, r in zip(left_fs, right_fs)]
                pairs = [(l, r) for l, r in pairs if l or r]
                payload["left"] = [l for l, _ in pairs]
                payload["right"] = [r for _, r in pairs]
            try:
                api.call("add-test-question", token, **payload)
            except api.ApiError as ex:
                return _say(page, b_status, str(ex), RED)
            prompt_f.value = marks_f.value = accepted_f.value = points_f.value = ""
            for f in opt_fs + left_fs + right_fs:
                f.value = ""
            answer_dd.value = tf_dd.value = None
            _say(page, b_status, "Question saved.", ACCENT)
            load_questions()

        def delete_question(qid):
            try:
                api.call("delete-test-question", token, question_id=qid)
            except api.ApiError as ex:
                _say(page, b_status, str(ex), RED)
                return
            load_questions()

        def load_questions():
            q_list.controls.clear()
            try:
                qs = api.call("list-test-questions", token, test_id=test_id).get("questions", [])
            except api.ApiError as ex:
                q_list.controls.append(ft.Text(str(ex), color=RED))
                page.update()
                return
            total_used = sum(q["marks"] for q in qs)
            if not qs:
                q_list.controls.append(ft.Text("No questions yet.", color=MUTED))
            for i, q in enumerate(qs, 1):
                q_list.controls.append(card(
                    ft.Text(f"{i}. {q['prompt']}", weight=ft.FontWeight.BOLD, color=TEXT),
                    ft.Text(f"{TYPE_LABEL.get(q['question_type'], '')} · {_fmt(q['marks'])} marks · "
                            f"Answer: {q.get('answer_text') or '-'}", color=MUTED, size=13),
                    ft.TextButton("Delete", icon=ft.Icons.DELETE_OUTLINE,
                                  on_click=lambda e, x=q["id"]: delete_question(x)),
                ))
            q_list.controls.insert(0, ft.Text(f"Marks added: {_fmt(total_used)}", color=MUTED, size=13))
            page.update()

        def publish_now(e):
            try:
                api.call("publish-test", token, test_id=test_id, publish=True)
                _say(page, b_status, "Test published. Students can see it now.", ACCENT)
            except api.ApiError as ex:
                _say(page, b_status, str(ex), RED)

        root.controls = [
            ft.Row([ft.TextButton("Back to tests", icon=ft.Icons.ARROW_BACK, on_click=lambda e: show_list())]),
            ft.Text(title, size=20, weight=ft.FontWeight.BOLD, color=TEXT),
            card(section_title("Questions"), q_list),
            card(section_title("Add a question"),
                 type_dd, prompt_f, marks_f, mcq_box, tf_box, text_box, points_box, match_box,
                 shuffle_sw, b_status,
                 primary_button("Save question", save_question, icon=ft.Icons.ADD)),
            primary_button("Publish test", publish_now, icon=ft.Icons.PUBLIC),
        ]
        load_questions()
        page.update()

    # ---- results with flags ----
    def show_review(test_id, title):
        box = ft.Column(spacing=8)
        note = ft.Text(color=MUTED)

        def save(r, value):
            try:
                api.call("mark-test-answer", token, attempt_id=r["attempt_id"],
                         question_id=r["question_id"], earned=value)
            except api.ApiError as ex:
                return _say(page, note, str(ex), RED)
            show_review(test_id, title)

        try:
            rows = api.call("list-test-answers", token, test_id=test_id)["answers"]
        except api.ApiError as ex:
            rows = []
            note.value, note.color = str(ex), RED
        for r in rows:
            marks_f = field("Other marks")
            box.controls.append(card(
                ft.Text(f"{r['name']}: {r['question_prompt']}", weight=ft.FontWeight.BOLD, color=TEXT),
                ft.Text(f"Student: {r['your_answer']}", color=TEXT),
                ft.Text(f"Expected: {r['correct_answer']}", color=MUTED),
                ft.Text(("NEEDS YOUR CHECK. " if r["needs_review"] else "")
                        + f"Given {_fmt(r['earned'])} / {_fmt(r['marks'])}. {r.get('feedback') or ''}", color=ACCENT),
                ft.Row([
                    ft.OutlinedButton("Full marks", on_click=lambda e, x=r: save(x, x["marks"])),
                    ft.OutlinedButton("Zero", on_click=lambda e, x=r: save(x, 0)),
                ], wrap=True),
                marks_f,
                ft.TextButton("Save these marks", on_click=lambda e, x=r, f=marks_f: save(x, f.value)),
            ))
        root.controls = [
            ft.Row([ft.TextButton("Back to results", icon=ft.Icons.ARROW_BACK,
                                  on_click=lambda e: show_results(test_id, title))]),
            note,
            box if rows else ft.Text("No short answers to check.", color=MUTED),
        ]
        page.update()

    def show_results(test_id, title):
        box = ft.Column(spacing=8)
        try:
            scores = db.select("scores",
                               f"select=user_id,score,total,exit_count,flagged,auto_submitted"
                               f"&test_id=eq.{test_id}", token)
            ids = [s["user_id"] for s in scores]
            names = {}
            if ids:
                profs = db.select("profiles", "select=id,full_name&id=in.(" + ",".join(ids) + ")", token)
                names = {p["id"]: p.get("full_name") or "Student" for p in profs}
        except Exception as ex:
            traceback.print_exc()
            scores, names = [], {}
            box.controls.append(ft.Text(f"Could not load results: {str(ex)[:150]}", color=RED))
        if not scores and not box.controls:
            box.controls.append(ft.Text("No attempts yet.", color=MUTED))
        for s in scores:
            flags = []
            if s.get("flagged"):
                flags.append("Possible cheating")
            if s.get("auto_submitted"):
                flags.append("Auto-submitted after exits")
            box.controls.append(card(
                ft.Text(names.get(s["user_id"], "Student"), weight=ft.FontWeight.BOLD, color=TEXT),
                ft.Text(f"Score {_fmt(s['score'])} / {_fmt(s['total'])} · Exits: {s.get('exit_count', 0)}",
                        color=TEXT),
                ft.Text(" · ".join(flags) if flags else "No flags", color=RED if flags else MUTED,
                        weight=ft.FontWeight.BOLD if flags else None),
            ))
        root.controls = [
            ft.Row([ft.TextButton("Back to tests", icon=ft.Icons.ARROW_BACK, on_click=lambda e: show_list())]),
            ft.Text(f"Results: {title}", size=20, weight=ft.FontWeight.BOLD, color=TEXT),
            primary_button("Check short answers", lambda e: show_review(test_id, title), icon=ft.Icons.EDIT),
            box,
        ]
        page.update()

    show_list()
    return [root]


# =====================================================================
# STUDENT
# =====================================================================
def student_tests(page, token, session, show):
    root = ft.Column(spacing=14, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
    status = ft.Text(color=MUTED)

    def show_list():
        items = [ft.Text("Tests", size=20, weight=ft.FontWeight.BOLD, color=TEXT), status]
        try:
            tests = api.call("list-tests", token).get("tests", [])
        except api.ApiError as ex:
            items.append(ft.Text(str(ex), color=RED))
            tests = []
        if not tests:
            items.append(ft.Text("No tests available right now.", color=MUTED))
        for t in tests:
            items.append(card(
                ft.Text(t["title"], weight=ft.FontWeight.BOLD, color=TEXT),
                ft.Text(f"{t.get('subject') or ''} · {_fmt(t['total_marks'])} marks · "
                        f"{t['time_limit_minutes']} minutes", color=MUTED, size=13),
                ft.Text("Completed", color=ACCENT) if t.get("done") else
                primary_button("Start test", lambda e, x=t: start(x), icon=ft.Icons.PLAY_ARROW),
            ))
        root.controls = items
        page.update()

    def start(t):
        if token in ACTIVE:     # double tap
            return
        attempt_id = str(uuid.uuid4())
        try:
            data = api.call("start-test", token, test_id=t["id"], attempt_id=attempt_id)
        except api.ApiError as ex:
            _say(page, status, str(ex), RED)
            return
        root.controls = run_test(page, token, data["test"], data["questions"], attempt_id, show_list)
        page.update()

    show_list()
    return [root]


def _answer_input(page, q, answers, key):
    qtype = q["question_type"]
    if qtype == "mcq":
        return ft.RadioGroup(
            on_change=lambda e: answers.__setitem__(key, e.control.value),
            content=ft.Column([
                ft.Radio(value=l, label=f"{l.upper()}) {opt}", label_style=ft.TextStyle(color=TEXT))
                for l, opt in zip(LETTERS, q["options"])
            ]),
        )
    if qtype == "true_false":
        return ft.RadioGroup(
            on_change=lambda e: answers.__setitem__(key, e.control.value),
            content=ft.Row([
                ft.Radio(value="true", label="True", label_style=ft.TextStyle(color=TEXT)),
                ft.Radio(value="false", label="False", label_style=ft.TextStyle(color=TEXT)),
            ]),
        )
    if qtype == "match":
        rows = []
        pairs = answers.setdefault(key, {})
        for i, left in enumerate(q["left"]):
            rows.append(ft.Column([
                ft.Text(left, color=TEXT),
                ft.Dropdown(
                    label="Choose the match",
                    options=[ft.dropdown.Option(key=r, text=r) for r in q["right"]],
                    on_change=lambda e, idx=str(i): pairs.__setitem__(idx, e.control.value),
                ),
            ], spacing=4))
        return ft.Column(rows, spacing=10)
    # fill_blank or short answer: no copy, paste or selection inside the box
    return field("Your answer", enable_interactive_selection=False,
                 multiline=(qtype == "short"), min_lines=(3 if qtype == "short" else 1),
                 on_change=lambda e: answers.__setitem__(key, e.control.value))


def _result_view(res, back):
    items = [
        ft.Text(f"YOUR SCORE: {_fmt(res['score'])} / {_fmt(res['total'])}", size=22,
                weight=ft.FontWeight.BOLD, color=ACCENT),
        section_title("ANSWER REVIEW"),
    ]
    for i, r in enumerate(res.get("review", []), 1):
        items.append(card(
            ft.Text(f"{i}. {r['question']}", weight=ft.FontWeight.BOLD, color=TEXT),
            ft.Text(f"{'Correct' if r['right'] else 'Wrong'} · {_fmt(r['earned'])} / {_fmt(r['marks'])} marks",
                    color=ACCENT if r["right"] else RED, weight=ft.FontWeight.BOLD),
            ft.Text(f"Your answer: {r['your'] or 'not answered'}", color=TEXT),
            ft.Text(f"Correct answer: {r['correct']}", color=MUTED),
            *([ft.Text(r["feedback"], color=MUTED, size=13)] if r.get("feedback") else []),
        ))
    items.append(primary_button("Back to tests", lambda e: back(), icon=ft.Icons.ARROW_BACK))
    return items


def run_test(page, token, test, questions, attempt_id, back):
    answers = {}
    state = {"done": False, "bg": False}
    timer = ft.Text("", size=18, weight=ft.FontWeight.BOLD, color=ACCENT)
    result_box = ft.Column(spacing=10)
    seconds = int(test["time_limit_minutes"]) * 60
    submit_btn = primary_button("Submit answers", lambda e: finish(False), icon=ft.Icons.CHECK)

    body = [
        ft.Text("ANSWER THE FOLLOWING QUESTIONS", weight=ft.FontWeight.BOLD, size=18, color=TEXT),
        ft.Text(test["title"], color=MUTED),
        timer,
    ]
    last_type = None
    for n, q in enumerate(questions, 1):
        if q["question_type"] != last_type:
            body.append(section_title(TYPE_HEADING.get(q["question_type"], "QUESTIONS")))
            last_type = q["question_type"]
        body.append(card(
            ft.Text(f"{n}. {q['prompt']}", weight=ft.FontWeight.BOLD, color=TEXT),
            ft.Text(f"({_fmt(q['marks'])} marks)", color=MUTED, size=13),
            _answer_input(page, q, answers, str(q["id"])),
        ))
    body += [submit_btn, result_box]

    def on_lifecycle(e):
        # Any time the app goes to the background (another app, notifications, screen off) counts as an exit.
        if state["done"]:
            return
        raw = str(getattr(e, "data", "") or "").lower()
        if "resume" in raw:
            state["bg"] = False
            return
        if state["bg"]:
            return
        state["bg"] = True
        try:
            r = api.call("log-exit", token, test_id=test["id"], attempt_id=attempt_id, answers=dict(answers))
            if r.get("submitted"):
                finish(True)
        except Exception:
            traceback.print_exc()

    def finish(auto):
        if state["done"]:
            return
        state["done"] = True
        page.on_app_lifecycle_state_change = None
        submit_btn.disabled = True
        if auto:
            ACTIVE.pop(token, None)
            result_box.controls = [card(
                ft.Text("TEST SUBMITTED", weight=ft.FontWeight.BOLD, size=18, color=ACCENT),
                ft.Text("Your answers have been sent.", color=MUTED))]
            timer.value = ""
            page.update()
            return
        result_box.controls = [ft.Text("Checking your answers...", color=MUTED)]
        page.update()
        try:
            res = api.call("submit-test-set", token, test_id=test["id"], attempt_id=attempt_id,
                           answers=dict(answers), timeout=120)
            timer.value = ""
            result_box.controls = _result_view(res, back)
            ACTIVE.pop(token, None)
        except api.ApiError as ex:
            if "already taken" in str(ex):
                ACTIVE.pop(token, None)
                result_box.controls = [ft.Text(str(ex), color=RED),
                                       primary_button("Back to tests", lambda e: back())]
                page.update()
                return
            state["done"] = False
            submit_btn.disabled = False
            page.on_app_lifecycle_state_change = on_lifecycle
            result_box.controls = [ft.Text(f"Could not submit: {ex}. Your answers are kept. "
                                           "Tap Submit answers to try again.", color=RED)]
        page.update()

    def tick():
        remaining = seconds
        while not state["done"] and ACTIVE.get(token) == attempt_id:
            m, s = divmod(max(remaining, 0), 60)
            timer.value = f"Time left: {m:02d}:{s:02d}"
            try:
                page.update()
            except Exception:
                return
            if remaining <= 0:
                finish(False)
                return
            time.sleep(1)
            remaining -= 1

    ACTIVE[token] = attempt_id
    page.on_app_lifecycle_state_change = on_lifecycle
    threading.Thread(target=tick, daemon=True).start()
    return body
