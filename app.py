"""TRACE Lite: интерфейс аналитика. Запуск: streamlit run app.py"""
from pathlib import Path

import pandas as pd
import streamlit as st

from trace_lite.detectors import money
from trace_lite.graph import account_figure, scheme_figure
from trace_lite.loader import CsvError, load_csv
from trace_lite.scoring import analyze

DEMO = Path(__file__).parent / "data" / "transactions.csv"
PAGES = ["Данные", "Риски", "Граф"]
LEVELS = ["высокий", "средний", "низкий"]
MARK = {"высокий": "◆ высокий", "средний": "■ средний", "низкий": "● низкий"}

st.set_page_config(page_title="TRACE Lite", page_icon="🔎", layout="wide")


@st.cache_data(show_spinner="Проверяю операции…")
def process(raw: bytes):
    loaded = load_csv(raw)
    return analyze(loaded.data), loaded.warnings


def open_graph(kind: str, value: str):
    st.session_state.update({"page": "Граф", "graph_kind": kind, f"graph_{kind}": value, "scroll_up": True})


def toggle_mark(tx_id: str):
    st.session_state.marked ^= {tx_id}


def tx_table(tx: pd.DataFrame, key: str, selectable=False):
    view = pd.DataFrame({
        "Операция": tx["transaction_id"], "Риск": tx["risk_score"], "Уровень": tx["level"].map(MARK),
        "Почему": tx["reasons"].map("; ".join), "Сумма, ₸": tx["amount"], "Время": tx["timestamp"],
        "Отправитель": tx["sender_account"], "Получатель": tx["receiver_account"],
        "Город": tx["city"], "Канал": tx["channel"], "Дело": tx["scheme"],
    })
    options = dict(on_select="rerun", selection_mode="single-row") if selectable else {}
    return st.dataframe(view, key=key, hide_index=True, width="stretch",
                        height=380 if len(view) > 9 else "content", column_config={
        "Риск": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d", width="small"),
        "Почему": st.column_config.TextColumn(width="large"),
        "Сумма, ₸": st.column_config.NumberColumn(format="localized"),
        "Время": st.column_config.DatetimeColumn(format="DD.MM.YYYY HH:mm"),
    }, **options)


def page_data(a, warnings):
    tx = a.transactions
    accounts = pd.concat([tx["sender_account"], tx["receiver_account"]]).nunique()
    cols = st.columns(4)
    cols[0].metric("Транзакций", f"{len(tx):,}".replace(",", " "))
    cols[1].metric("Счетов", accounts)
    cols[2].metric("Общая сумма", money(tx["amount"].sum()))
    cols[3].metric("Период", f"{tx['timestamp'].min():%d.%m} – {tx['timestamp'].max():%d.%m}")
    if warnings:
        st.warning("\n\n".join(warnings))
    else:
        st.success("Все колонки на месте, ошибок в строках нет.")
    st.dataframe(tx.drop(columns=["risk_score", "level", "reasons", "codes", "scheme"]).rename(columns={
        "transaction_id": "Операция", "timestamp": "Время", "sender_account": "Отправитель",
        "receiver_account": "Получатель", "amount": "Сумма, ₸", "channel": "Канал", "city": "Город",
        "sender_account_age_days": "Возраст счёта отправителя, дней"}),
        hide_index=True, width="stretch", height=460)


def page_risks(a):
    tx = a.transactions
    st.subheader("С чего начать")
    st.caption("Связанные операции собраны в дела. Сверху дела с самой большой суммой.")
    if a.schemes:
        cases = pd.DataFrame([{"Дело": s.id, "Схема": s.kind, "Сумма, ₸": s.amount,
                               "Операций": len(s.tx_ids), "Подробности": s.note} for s in a.schemes])
        picked = st.dataframe(cases, key="cases", hide_index=True, width="stretch", height=280,
                              on_select="rerun", selection_mode="single-row",
                              column_config={"Сумма, ₸": st.column_config.NumberColumn(format="localized")})
        rows = picked.selection.rows
        if rows:
            case = a.schemes[rows[0]]
            st.button(f"Показать на графе: {case.id}, {case.kind.lower()}", type="primary",
                      on_click=open_graph, args=("Дело", case.id))
        else:
            st.caption("Выберите строку слева, чтобы открыть дело на графе.")
    else:
        st.info("Связанных схем не нашлось.")

    st.subheader("Подозрительные операции")
    levels = st.pills("Уровень риска", LEVELS, selection_mode="multi", default=["высокий", "средний"], key="levels")
    shown = tx[tx["level"].isin(levels)].sort_values(["risk_score", "amount"], ascending=False)
    st.caption(f"Показано операций: {len(shown)}. Выберите строку, чтобы увидеть подробности.")
    picked = tx_table(shown, "risky", selectable=True)
    if picked.selection.rows and picked.selection.rows[0] < len(shown):
        transaction_card(shown.iloc[picked.selection.rows[0]])
    marked_block(tx)

    st.subheader("Счета")
    acc = a.accounts[a.accounts["level"].isin(levels)]
    picked = st.dataframe(pd.DataFrame({
        "Счёт": acc["account"], "Риск": acc["risk_score"], "Уровень": acc["level"].map(MARK), "Роль": acc["role"],
        "Почему": acc["reasons"].map("; ".join), "Получено, ₸": acc["received"], "Отправлено, ₸": acc["sent"]}),
        key="accounts", hide_index=True, width="stretch", height=320, on_select="rerun", selection_mode="single-row",
        column_config={"Риск": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d", width="small"),
                       "Почему": st.column_config.TextColumn(width="large"),
                       "Получено, ₸": st.column_config.NumberColumn(format="localized"),
                       "Отправлено, ₸": st.column_config.NumberColumn(format="localized")})
    if picked.selection.rows and picked.selection.rows[0] < len(acc):
        name = acc.iloc[picked.selection.rows[0]]["account"]
        st.button(f"Показать связи счёта {name}", on_click=open_graph, args=("Счёт", name))


def transaction_card(row):
    with st.container(border=True):
        st.markdown(f"**{row.transaction_id}: {money(row.amount)}**, {row.sender_account} → {row.receiver_account}, "
                    f"{row.timestamp:%d.%m.%Y %H:%M}, {row.city}")
        st.markdown(f"Риск **{row.risk_score}** из 100, {row.level}. Причины:")
        st.markdown("\n".join(f"- {r}" for r in row.reasons))
        cols = st.columns(4)
        done = row.transaction_id in st.session_state.marked
        cols[0].button("Снять отметку" if done else "Отметить для проверки", type="primary",
                       on_click=toggle_mark, args=(row.transaction_id,), width="stretch")
        cols[1].button(f"Связи {row.sender_account}", on_click=open_graph,
                       args=("Счёт", row.sender_account), width="stretch")
        cols[2].button(f"Связи {row.receiver_account}", on_click=open_graph,
                       args=("Счёт", row.receiver_account), width="stretch", key="to_receiver")
        if row.scheme:
            cols[3].button(f"Открыть: {row.scheme}", on_click=open_graph, args=("Дело", row.scheme), width="stretch")


def marked_block(tx):
    marked = tx[tx["transaction_id"].isin(st.session_state.marked)]
    if len(marked):
        st.download_button(f"Скачать отмеченные операции ({len(marked)})", to_csv(marked), "na_proverku.csv", "text/csv")


def to_csv(tx: pd.DataFrame) -> bytes:
    out = tx.drop(columns="codes").assign(reasons=tx["reasons"].map("; ".join))
    return out.to_csv(index=False).encode("utf-8-sig")


def page_graph(a):
    if st.session_state.pop("scroll_up", False):          # после перехода по кнопке показываем верх страницы
        st.html("<script>document.querySelector('[data-testid=stMain]').scrollTo(0, 0)</script>",
                unsafe_allow_javascript=True)
    tx = a.transactions
    kind = st.segmented_control("Что показать", ["Дело", "Счёт"], key="graph_kind", required=True)
    if kind == "Дело":
        if not a.schemes:
            st.info("Связанных схем не нашлось. Выберите «Счёт».")
            return
        by_id = {s.id: s for s in a.schemes}
        case = by_id[st.selectbox("Дело", list(by_id), key="graph_Дело",
                                  format_func=lambda i: f"{i}: {by_id[i].kind.lower()}, {money(by_id[i].amount)}")]
        st.markdown(f"**{case.kind}.** {case.note}")
        st.plotly_chart(scheme_figure(a, case), width="stretch", key="fig_case")
        part, name = tx[tx["transaction_id"].isin(case.tx_ids)], case.id.replace(" ", "_")
    else:
        cols = st.columns([2, 1, 2], vertical_alignment="bottom")
        account = cols[0].selectbox("Счёт", a.accounts["account"], key="graph_Счёт")
        steps = cols[1].segmented_control("Шагов", [1, 2], default=2, key="steps", required=True)
        only = cols[2].toggle("Только операции с риском от 40", value=True, key="only_risky")
        info = a.accounts.set_index("account").loc[account]
        st.markdown(f"**{account}**: риск {info.risk_score}, {info.level}. Роль: {info.role}.")
        st.markdown("\n".join(f"- {r}" for r in info.reasons))
        figure, hidden = account_figure(a, account, steps, only)
        st.plotly_chart(figure, width="stretch", key="fig_account")
        if hidden:
            st.caption(f"Показаны самые рискованные соседи. Ещё счетов не поместилось: {hidden}.")
        part, name = tx[(tx["sender_account"] == account) | (tx["receiver_account"] == account)], account
    st.caption("Стрелка показывает, куда ушли деньги. Ромб: высокий риск, квадрат: средний, круг: низкий. "
               "Наведите курсор на счёт или линию, чтобы увидеть подробности.")
    st.download_button("Скачать отчёт (CSV)", to_csv(part), f"otchet_{name}.csv", "text/csv")
    tx_table(part.sort_values("timestamp"), "graph_tx")


def main():
    st.session_state.setdefault("marked", set())
    st.session_state.setdefault("page", "Данные")
    st.session_state.setdefault("graph_kind", "Дело")
    with st.sidebar:
        st.title("TRACE Lite")
        st.caption("Помощник аналитика: где проверить внимательнее и почему.")
        upload = st.file_uploader("CSV с транзакциями", type="csv")
        st.caption(f"Открыт файл: {upload.name}" if upload else "Сейчас открыт демо-файл хакатона.")
        with st.expander("Как считается риск"):
            st.markdown("Каждый признак закрывает часть сомнений, вместе они дают оценку от 0 до 100. "
                        "**0–39** низкий, **40–69** средний, **70–100** высокий. Город, возраст счёта и ночное "
                        "время сами по себе высокий риск не дают.")
        with st.expander("Где система может ошибиться"):
            st.markdown("- Человек купил машину или вернул крупный долг.\n- Семья скинулась на общий счёт.\n"
                        "- У счёта мало истории, и обычная сумма неизвестна.")
    st.info("Оценка подсказывает, что проверить. Это не обвинение: решение принимает человек.")
    try:
        analysis, warnings = process(upload.getvalue() if upload else DEMO.read_bytes())
    except CsvError as err:
        st.error(f"Файл не подошёл. {err}")
        return
    # выбор из прошлого файла может не существовать в новом
    if st.session_state.get("graph_Дело") not in {s.id for s in analysis.schemes}:
        st.session_state.pop("graph_Дело", None)
    if st.session_state.get("graph_Счёт") not in set(analysis.accounts["account"]):
        st.session_state.pop("graph_Счёт", None)
    page = st.segmented_control("Раздел", PAGES, key="page", label_visibility="collapsed", required=True)
    if page == "Данные":
        page_data(analysis, warnings)
    elif page == "Риски":
        page_risks(analysis)
    else:
        page_graph(analysis)


main()
