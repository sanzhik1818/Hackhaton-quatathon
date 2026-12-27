"""TRACE Lite: рабочее место аналитика. Запуск: streamlit run app.py"""
import hashlib
from pathlib import Path

import pandas as pd
import streamlit as st

from trace_lite.cases import CHECKS, ICONS, STATUSES, headline, plural
from trace_lite.detectors import money
from trace_lite.flow import flow_html
from trace_lite.graph import account_figure
from trace_lite.loader import CsvError, load_csv
from trace_lite.scoring import analyze

ROOT = Path(__file__).parent
DEMO = ROOT / "data" / "transactions.csv"
PAGES = ["Дела", "Операции", "Счета", "Данные"]
LEVELS = ["высокий", "средний", "низкий"]
LEVEL_STYLE = {"высокий": "color:#c4311c;font-weight:600", "средний": "color:#96590a;font-weight:600",
               "низкий": "color:#5d626b"}

st.set_page_config(page_title="TRACE Lite", page_icon=":material/account_tree:", layout="wide")
st.html(ROOT / "style.css")


@st.cache_data(show_spinner="Проверяю операции…")
def process(raw: bytes):
    loaded = load_csv(raw)
    return analyze(loaded.data), loaded.warnings


# --- Переходы и отметки ---

def go(page: str, **values):
    st.session_state.update(page=page, scroll_up=True, **values)


def toggle_mark(tx_id: str):
    st.session_state.marked ^= {tx_id}


def case_state(case_id: str) -> dict:
    return st.session_state.cases.setdefault(case_id, {"status": STATUSES[0], "note": ""})


def save_case(case_id: str, field: str):
    case_state(case_id)[field] = st.session_state[f"{field}_{case_id}"]


# --- Таблицы ---

def show_table(view: pd.DataFrame, key: str, height, selectable=True):
    """Таблица, где цветом выделен только уровень риска."""
    styled = view.style.map(lambda v: LEVEL_STYLE.get(v, ""), subset=["Уровень"]) if "Уровень" in view else view
    options = dict(on_select="rerun", selection_mode="single-row") if selectable else {}
    config = {c: st.column_config.NumberColumn(format="localized") for c in view if c.endswith("₸")}
    config |= {"Риск": st.column_config.NumberColumn(width=60), "Почему": st.column_config.TextColumn(width=440),
               "Время": st.column_config.DatetimeColumn(format="DD.MM.YYYY HH:mm")}
    event = st.dataframe(styled, key=key, hide_index=True, width="stretch",
                         height=height if len(view) > 9 else "content", column_config=config, **options)
    rows = event.selection.rows if selectable else []
    return rows[0] if rows and rows[0] < len(view) else None


def tx_view(tx: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "Операция": tx["transaction_id"], "Риск": tx["risk_score"], "Уровень": tx["level"],
        "Сумма, ₸": tx["amount"], "Почему": tx["reasons"].map("; ".join), "Время": tx["timestamp"],
        "Отправитель": tx["sender_account"], "Получатель": tx["receiver_account"],
        "Город": tx["city"], "Канал": tx["channel"], "Дело": tx["scheme"]})


def to_csv(tx: pd.DataFrame, **extra) -> bytes:
    out = tx.drop(columns="codes").assign(reasons=tx["reasons"].map("; ".join), **extra)
    return out.to_csv(index=False).encode("utf-8-sig")


# --- Страница «Дела» ---

def page_cases(a):
    if not a.schemes:
        st.info("Связанных схем в этом файле не нашлось. Посмотрите отдельные операции.")
        return
    ids = [s.id for s in a.schemes]
    if st.session_state.get("case") not in ids:
        st.session_state.case = ids[0]
    left, right = st.columns([1, 3.6], gap="medium")
    with left:
        case_list(a)
    with right:
        case_view(a, a.schemes[ids.index(st.session_state.case)])


def case_list(a):
    done = sum(case_state(s.id)["status"] != STATUSES[0] for s in a.schemes)
    st.subheader(f"{len(a.schemes)} {plural(len(a.schemes), 'дело', 'дела', 'дел')}")
    st.caption(f"Собраны из {len(a.transactions)} операций. Разобрано: {done}.")
    with st.container(height=760, border=False, key="case_list"):
        for s in a.schemes:
            status = case_state(s.id)["status"]
            mark = "" if status == STATUSES[0] else f"  \n{status}"
            st.button(f"**{money(s.amount)}**  \n{s.kind}{mark}", key=f"open_{s.id}", width="stretch",
                      icon=f":material/{ICONS.get(s.kind, 'account_tree')}:",
                      type="primary" if s.id == st.session_state.case else "secondary",
                      on_click=go, args=("Дела",), kwargs={"case": s.id})


def case_view(a, case):
    part = a.transactions[a.transactions["transaction_id"].isin(case.tx_ids)].sort_values("timestamp")
    with st.container(key="stage"):
        st.caption(f"{case.id}. {case.kind}")
        st.title(headline(case), anchor=False)
        html, height = flow_html(a, case)
        st.iframe(html, height=height)
    st.caption("Чем толще поток, тем больше сумма. Число на счёте: риск от 0 до 100, "
               "красный высокий, жёлтый средний, серый низкий.")

    why, decision = st.columns([3, 2], gap="large")
    with why:
        st.subheader("Почему стоит проверить", anchor=False)
        reasons = dict.fromkeys(r for row in part.sort_values("risk_score", ascending=False)["reasons"] for r in row)
        st.markdown("\n".join(f"- {r[0].upper() + r[1:]}" for r in list(reasons)[:3]))
        st.subheader("Что сделать", anchor=False)
        st.markdown("\n".join(f"1. {step}" for step in CHECKS.get(case.kind, [])))
    with decision:
        st.subheader("Ваше решение", anchor=False)
        state = case_state(case.id)
        st.selectbox("Статус", STATUSES, index=STATUSES.index(state["status"]), key=f"status_{case.id}",
                     on_change=save_case, args=(case.id, "status"))
        st.text_area("Заметка", state["note"], key=f"note_{case.id}", height=90,
                     placeholder="Что выяснили и почему так решили", on_change=save_case, args=(case.id, "note"))
        st.download_button("Скачать отчёт по делу", width="stretch", mime="text/csv",
                           data=to_csv(part, case_status=state["status"], case_note=state["note"]),
                           file_name=f"{case.id.replace(' ', '_')}.csv")
        st.caption("Система подсказывает, решаете вы. Отметки хранятся, пока открыта страница.")

    st.subheader("Операции дела", anchor=False)
    row = show_table(tx_view(part).drop(columns="Дело"), f"case_tx_{case.id}", 360)
    if row is not None:
        transaction_card(part.iloc[row])


# --- Страница «Операции» ---

def page_transactions(a):
    st.title("Подозрительные операции", anchor=False)
    tx = a.transactions
    search, level = st.columns([2, 3], vertical_alignment="bottom")
    query = search.text_input("Найти", placeholder="Номер операции или счёта", key="query").strip().upper()
    levels = level.pills("Уровень риска", LEVELS, selection_mode="multi", default=LEVELS[:2], key="levels")
    shown = tx[tx["level"].isin(levels)]
    if query:
        found = [tx[c].str.upper().str.contains(query, regex=False)
                 for c in ("transaction_id", "sender_account", "receiver_account")]
        shown = tx[found[0] | found[1] | found[2]]
    shown = shown.sort_values(["risk_score", "amount"], ascending=False)
    st.caption(f"Найдено: {len(shown)} из {len(tx)}. Выберите строку, чтобы увидеть причины.")
    if shown.empty:
        st.info("Ничего не нашлось. Измените уровень риска или запрос.")
        return
    row = show_table(tx_view(shown), "risky", 420)
    if row is not None:
        transaction_card(shown.iloc[row])
    marked = tx[tx["transaction_id"].isin(st.session_state.marked)]
    if len(marked):
        st.download_button(f"Скачать отмеченные операции ({len(marked)})", to_csv(marked), "na_proverku.csv", "text/csv")


def transaction_card(row):
    with st.container(border=True):
        color = {"высокий": "red", "средний": "orange", "низкий": "gray"}[row.level]
        st.markdown(f"**{row.transaction_id}, {money(row.amount)}.** {row.sender_account} → {row.receiver_account}, "
                    f"{row.timestamp:%d.%m.%Y в %H:%M}, {row.city}. Риск :{color}[**{row.risk_score}, {row.level}**]")
        st.markdown("\n".join(f"- {r[0].upper() + r[1:]}" for r in row.reasons))
        with st.container(horizontal=True):
            done = row.transaction_id in st.session_state.marked
            st.button("Снять отметку" if done else "Отметить для проверки", type="primary",
                      on_click=toggle_mark, args=(row.transaction_id,))
            for account in dict.fromkeys([row.sender_account, row.receiver_account]):
                st.button(f"Связи {account}", on_click=go, args=("Счета",), kwargs={"account": account},
                          key=f"links_{account}")
            if row.scheme and st.session_state.page != "Дела":
                st.button(f"Открыть {row.scheme.lower()}", on_click=go, args=("Дела",), kwargs={"case": row.scheme})


# --- Страница «Счета» ---

def page_accounts(a):
    names = a.accounts["account"].tolist()
    if st.session_state.get("account") not in names:
        st.session_state.account = names[0]
    info = a.accounts.set_index("account")
    pick, steps, only = st.columns([2, 1, 2], vertical_alignment="bottom")
    account = pick.selectbox("Счёт, сверху самые рискованные", names, key="account",
                             format_func=lambda n: f"{n}, риск {info.at[n, 'risk_score']}")
    depth = steps.segmented_control("Шагов", [1, 2], default=2, key="steps", required=True)
    risky = only.toggle("Только операции с риском от 40", value=True, key="only_risky")
    row = info.loc[account]
    st.title(f"{account}: {row.role}", anchor=False)
    about, graph = st.columns([2, 5], gap="large")
    with about:
        st.metric("Риск счёта", f"{row.risk_score} из 100", border=False)
        st.metric("Получил", money(row.received))
        st.metric("Отправил", money(row.sent))
        st.markdown("\n".join(f"- {r[0].upper() + r[1:]}" for r in row.reasons))
    with graph, st.container(key="stage"):
        figure, hidden = account_figure(a, account, depth, risky)
        st.plotly_chart(figure, width="stretch", key="fig_account", config={"displaylogo": False})
        st.caption("Стрелка показывает, куда ушли деньги. Наведите курсор на счёт или линию, чтобы увидеть подробности."
                   + (f" Ещё счетов не поместилось: {hidden}." if hidden else ""))
    tx = a.transactions
    part = tx[(tx["sender_account"] == account) | (tx["receiver_account"] == account)]
    st.subheader("Все операции счёта", anchor=False)
    show_table(tx_view(part.sort_values(["risk_score", "timestamp"], ascending=[False, True])), "account_tx", 360, False)
    st.download_button("Скачать отчёт по счёту", to_csv(part), f"{account}.csv", "text/csv")


# --- Страница «Данные» ---

def page_data(a, warnings):
    tx = a.transactions
    st.title("Загруженные данные", anchor=False)
    cols = st.columns(4)
    cols[0].metric("Транзакций", f"{len(tx):,}".replace(",", " "))
    cols[1].metric("Счетов", len(a.accounts))
    cols[2].metric("Общая сумма", money(tx["amount"].sum()))
    cols[3].metric("Период", f"{tx['timestamp'].min():%d.%m} – {tx['timestamp'].max():%d.%m}")
    if warnings:
        st.warning("\n\n".join(warnings))
    else:
        st.caption("Все колонки на месте, строк с ошибками нет.")
    show_table(tx[["transaction_id", "timestamp", "sender_account", "receiver_account", "amount", "channel", "city",
                   "sender_account_age_days"]].set_axis(
        ["Операция", "Время", "Отправитель", "Получатель", "Сумма, ₸", "Канал", "Город", "Возраст счёта, дней"], axis=1),
        "all_tx", 520, False)


def sidebar():
    with st.sidebar:
        st.header("TRACE Lite", anchor=False)
        page = st.radio("Раздел", PAGES, key="page", label_visibility="collapsed", width="stretch")
        upload = st.file_uploader("Файл с транзакциями, CSV", type="csv")
        st.caption(f"Открыт {upload.name}" if upload else "Открыт демо-файл хакатона")
        with st.expander("Как считается риск"):
            st.markdown("Каждый признак закрывает часть сомнений, вместе они дают оценку от 0 до 100. От 70 риск "
                        "высокий, от 40 средний. Город, возраст счёта и ночное время сами по себе высокий риск не дают.")
        with st.expander("Где возможна ошибка"):
            st.markdown("- Человек купил машину или вернул крупный долг.\n- Друзья скинулись на общий счёт.\n"
                        "- У счёта мало истории, и обычная сумма неизвестна.")
        st.caption("Высокий риск не доказывает вину. Решение принимает человек.")
    return page, upload


def main():
    st.session_state.setdefault("marked", set())
    st.session_state.setdefault("cases", {})
    page, upload = sidebar()
    raw = upload.getvalue() if upload else DEMO.read_bytes()
    try:
        analysis, warnings = process(raw)
    except CsvError as err:
        st.error(f"Файл не подошёл. {err}")
        return
    file_id = hashlib.sha256(raw).hexdigest()
    if st.session_state.setdefault("file_id", file_id) != file_id:      # новый файл: старые решения к нему не относятся
        st.session_state.update(file_id=file_id, cases={}, marked=set())
        for key in [k for k in st.session_state if str(k).startswith(("status_", "note_"))]:
            del st.session_state[key]
    if st.session_state.pop("scroll_up", False):                        # после перехода показываем верх страницы
        st.html("<script>document.querySelector('[data-testid=stMain]').scrollTo(0, 0)</script>",
                unsafe_allow_javascript=True)
    {"Дела": page_cases, "Операции": page_transactions, "Счета": page_accounts}.get(
        page, lambda a: page_data(a, warnings))(analysis)


main()
