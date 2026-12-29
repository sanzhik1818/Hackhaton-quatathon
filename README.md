# SafetyTrace

SafetyTrace помогает аналитику банка находить подозрительные переводы: загружает CSV, объясняет риск простыми словами и показывает путь денег между счетами. Программа подсказывает, что проверить, а решение принимает человек.

Решение кейса 2 TRACE Lite, QUATATHON 2027, команда Ctrl+c ctrl+v. **Полное описание: [docs/SafetyTrace.pdf](docs/SafetyTrace.pdf).**

**Открыть без установки: https://sanzhik1818.github.io/Hackhaton-quatathon/** Первый запуск занимает до 30 секунд, загруженный файл остаётся в вашем браузере.

![SafetyTrace: случай, путь денег и решение](docs/img/screen.png)

## Запуск

Нужен Python 3.10 или новее. Интернет нужен один раз, чтобы установить библиотеки из `requirements.txt`.

**Скачали ZIP?** Сначала распакуйте его целиком: из архива программа не запустится.

**Windows, самый простой способ:** дважды нажмите на `start.bat`. Программа сама всё установит и откроется в браузере.

**Windows, командами** (если команда `python` не найдена, пишите `py`):

```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python app.py --open
```

**macOS и Linux:**

```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py --open
```

Адрес программы: http://127.0.0.1:8050. Если порт занят, она возьмёт следующий и напишет его в окне. Чтобы остановить программу, нажмите Ctrl+C или закройте окно.

## Как проверить

1. Файл `data/transactions.csv` открывается сам. Свой файл загружает кнопка «Загрузить CSV».
2. Выберите случай слева и нажмите «Показать по шагам».
3. Нажмите на квадрат счёта, чтобы увидеть его связи на 1–2 шага.
4. На странице «Данные» видны все операции, число счетов и общая сумма.

**`results.csv`** лежит в корне: 1000 операций, колонки `transaction_id,risk_score`. Создать его заново: `python export_results.py`, тем же Python, что и при запуске.

**Тесты:** `python -m pip install -r requirements-dev.txt`, затем `python -m pytest -q`.

**Подробнее:** правила и пороги описаны в [docs/rules.md](docs/rules.md), код правил лежит в `trace_lite/rules.py`, расчёт оценки в `trace_lite/scoring.py`.

**Справка через Gemini, необязательно:** скопируйте `.env.example` в `.env` и впишите ключ. Без ключа программа пишет справку по готовому шаблону.

## Команда

- **Санжар**, капитан: PM и питч, идея потока денег, решений и заметок. Его версия на Streamlit лежит в ветке `sanzhar-streamlit`.
- **Арстан**: backend, правила риска, интерфейс.

## Сторонние компоненты

- [Flask](https://flask.palletsprojects.com) (BSD-3): веб-сервер.
- [NetworkX](https://networkx.org) (BSD-3): граф связей и поиск групп.
- [Pyodide](https://pyodide.org) (MPL-2.0): нужен только для сайта без сервера.
- [pytest](https://pytest.org) (MIT): тесты, для запуска программы не нужен.
- Gemini API (Google): справка по счёту, необязательно.
- Код, документы и видео подготовлены с помощью ИИ-ассистента Claude (Anthropic).

Данные вымышленные: `transactions.csv` дали организаторы, `labeled_example.csv` создан скриптом `tests/synthetic.py`.
