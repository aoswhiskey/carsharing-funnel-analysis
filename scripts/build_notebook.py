"""Build the narrative notebook. Execution is handled by run_notebook.py."""

from pathlib import Path
import textwrap
import nbformat as nbf

ROOT = Path(__file__).resolve().parents[1]


def build():
    cells = []

    def md(text):
        cells.append(nbf.v4.new_markdown_cell(textwrap.dedent(text).strip()))

    def code(text):
        cells.append(nbf.v4.new_code_cell(textwrap.dedent(text).strip()))

    md("""# Воронка каршеринга: где изменился путь до первой поездки

Я разобрал 56 дней с 6 января по 2 марта 2025 года. Сравнил первые шесть недель с последними двумя и сверил расчёты Excel с Python.

Первые поездки / установки снизилось с **26,36% до 19,06%**. Самое большое изменение между соседними этапами — регистрация → поиск: **72,16% → 49,85% (−22,30 п.п.)**.

Дальше я проверил бы сбор событий, переход после регистрации, API и трафик. В таблице нет user_id и правил когорт, поэтому причину по этим счётчикам определить нельзя. Для проверки изменения подготовил план A/B-теста, сам тест не проводил.""")
    md("""## 1. Задача и данные

Я искал, на каком этапе меняется путь от установки до первой поездки. В таблице шесть дневных счётчиков: установки, регистрации, открытия поиска, просмотры машин, брони и первые поездки.

Восемь полных недель Пн–Вс дают одинаковые доли дней недели в сравниваемых периодах. Сезонность и изменение аудитории всё равно могут влиять на результат.

[Описание данных](../data/README.md) · [Excel](../data/raw/funnel_source.xlsx) · [CSV](../data/raw/daily_funnel.csv).

Сведения о сервисе и способе сбора в задании не указаны. Размещение Excel и CSV согласовано с владельцем материалов; отдельная открытая лицензия не указана.""")
    code("""
    from pathlib import Path
    import sys
    import json
    import importlib.metadata
    import numpy as np
    import pandas as pd
    from IPython.display import display, Image

    ROOT = Path.cwd()
    if not (ROOT / 'data/raw/daily_funnel.csv').exists():
        ROOT = ROOT.parent
    if not (ROOT / 'data/raw/daily_funnel.csv').exists():
        raise FileNotFoundError('Запустите notebook из корня проекта или notebooks/')
    sys.path.insert(0, str(ROOT))

    from src.funnel_analysis import (
        STAGES, LABELS, TRANSITIONS, BOUNDARY, SOURCE_SHA256, sha256,
        load_daily, with_ratios, weekly_summary, period_summary,
        transition_comparison, volume_comparison, reconcile_workbook,
        quality_summary, experiment_scenarios,
    )
    from src.plots import build_figures

    versions = {name: importlib.metadata.version(name)
                for name in ['pandas', 'numpy', 'matplotlib', 'openpyxl']}
    display(pd.Series(versions, name='Версия'))
    """)
    code("""
    daily = load_daily(ROOT / 'data/raw/daily_funnel.csv')
    display(daily.head())
    display(daily[STAGES].describe().round(2))
    """)
    md("""## 2. Проверка данных и сверка с Excel

Проверил столбцы, даты, повторы, непрерывность календаря, числовые типы, целые неотрицательные счётчики и соответствие недели дате. Пропущенные дни не заполняю нулями. При нулевом знаменателе сохраняю NaN.

В каждом дне счётчики убывают по этапам. Это полезная проверка, но она ещё не означает, что во всех столбцах посчитаны одни и те же люди.""")
    code("""
    source_path = ROOT / 'data/raw/funnel_source.xlsx'
    assert sha256(source_path) == SOURCE_SHA256, 'Исходный XLSX изменился'
    reconciliation = reconcile_workbook(source_path, daily)
    quality = quality_summary(daily, reconciliation)
    display(pd.Series({
        'Дней': quality['rows'],
        'Уникальных дат': quality['unique_dates'],
        'Пропущенных значений': quality['missing_values'],
        'Дней в каждой неделе': list(quality['days_per_week'].values()),
        'Проверенных формул Excel': quality['source_formula_checks'],
        'Формулы совпали': quality['source_formulas_match'],
        'Кэш совпал с Python': quality['source_cached_values_match'],
        'Счётчики убывают по этапам': quality['stage_counts_nonincreasing_each_day'],
    }, name='Проверка'))
    assert quality['source_formulas_match'] and quality['source_cached_values_match']
    """)
    md("""Все **56 строк** CSV совпали с Excel после приведения дат и заголовков к одному виду. Отдельно сверил **70 формул и сохранённых значений**: 6 итогов, 48 недельных сумм и 16 процентных расчётов.

openpyxl не пересчитывает книгу. Я сравнил тексты формул, сохранённый кэш и свежий расчёт Python. Саму книгу в Excel с изменением входных данных не пересчитывал. [Таблица сверки](../results/source_reconciliation.csv).""")
    md("""## 3. Динамика по неделям

Отношение этапов считаю как сумму следующего этапа, делённую на сумму предыдущего. Дневные проценты не усредняю. Границу сравнения выбрал по ряду; сведений о релизе в начале седьмой недели нет.""")
    code("""
    weekly = weekly_summary(daily)
    weekly_view = weekly[['week', *STAGES, 'registration_to_search', 'install_to_ride']].copy()
    weekly_view.columns = ['Неделя', *LABELS, 'Регистрация → поиск', 'Установка → поездка']
    display(weekly_view.style.format({
        'Регистрация → поиск': '{:.2%}', 'Установка → поездка': '{:.2%}'}))
    """)
    code("""
    periods = period_summary(daily)
    transitions = transition_comparison(periods)
    volumes = volume_comparison(periods)
    build_figures(daily, weekly, transitions, volumes, ROOT / 'reports/figures')
    display(Image(filename=str(ROOT / 'reports/figures/weekly_ratios.png'), width=1100))
    """)
    md("""На первых шести неделях поиск / регистрации находится в диапазоне **70,82–74,10%**, на последних двух — **49,36–50,34%**. Первые поездки / установки: **25,65–27,49%** и **18,55–19,57%**.

Изменение есть в обеих последних неделях. Одним необычным днём его не объяснить. Статистическую значимость по пользовательским исходам здесь не проверяю.""")
    md("""## 4. Сравнение периодов

Сравнил **06.01–16.02.2025 (42 дня)** и **17.02–02.03.2025 (14 дней)**. Отношения считаю по суммам, объёмы сравниваю в среднем за день.""")
    code("""
    period_view = periods[['period', 'days', *STAGES, 'registration_to_search', 'install_to_ride']].copy()
    period_view['period'] = period_view['period'].map({'baseline': 'Недели 1–6', 'recent': 'Недели 7–8'})
    period_view.columns = ['Период', 'Дней', *LABELS, 'Регистрация → поиск', 'Установка → поездка']
    display(period_view.style.format({'Регистрация → поиск': '{:.2%}', 'Установка → поездка': '{:.2%}'}))
    display(transitions[['label', 'baseline_ratio', 'recent_ratio', 'change_pp', 'relative_change_pct']].rename(columns={
        'label': 'Показатель', 'baseline_ratio': 'Недели 1–6', 'recent_ratio': 'Недели 7–8',
        'change_pp': 'Изменение, п.п.', 'relative_change_pct': 'Относительное изменение, %',
    }).style.format({'Недели 1–6': '{:.2%}', 'Недели 7–8': '{:.2%}',
                    'Изменение, п.п.': '{:+.2f}', 'Относительное изменение, %': '{:+.2f}'}))
    """)
    code("""
    display(Image(filename=str(ROOT / 'reports/figures/transition_changes.png'), width=1100))
    """)
    md("""Главный перепад — **−22,30 п.п.** между регистрацией и поиском. Остальные отношения тоже изменились: поиск → просмотр **+2,98 п.п.**, просмотр → бронь **+1,54 п.п.**, бронь → поездка **−1,25 п.п.**

После поиска могли остаться другие пользователи, а сами счётчики могут иметь разные правила. Поэтому рост этих отношений ещё не подтверждает улучшение пути для одних и тех же людей. Произведение пяти отношений совпадает с общим отношением арифметически.""")
    code("""
    display(volumes.rename(columns={
        'stage': 'Код', 'label': 'Этап', 'baseline_per_day': 'Недели 1–6, в день',
        'recent_per_day': 'Недели 7–8, в день', 'change_per_day': 'Изменение в день',
        'relative_change_pct': 'Относительное изменение, %',
    }).drop(columns='Код').style.format(precision=2))
    display(Image(filename=str(ROOT / 'reports/figures/daily_volumes.png'), width=1100))
    """)
    md("""Установок за день стало больше на **7,75%**, регистраций — на **8,13%**. Поисков стало меньше на **25,29%**, первых поездок — на **22,09%**.

Число первых поездок снизилось при росте установок. Но каналы и качество трафика неизвестны, поэтому изменение аудитории я бы проверил отдельно.""")
    code("""
    display(Image(filename=str(ROOT / 'reports/figures/daily_ratios.png'), width=1100))
    """)
    md("""## 5. Что проверил бы дальше

1. Сверил бы событие поиска с серверными запросами: нет ли потерь или смены определения.
2. Разобрал бы путь от регистрации через клик, загрузку экрана и ответ API.
3. Сравнил бы версии, платформы, города, каналы, наличие машин и статус допуска.
4. Построил бы пользовательские когорты с одинаковым полным окном после регистрации.

Для этого нужны user_id/session_id, время и версии событий, релизы и правила подсчёта. Денег, отмен и стоимости изменений в таблице нет; потери выручки по ней я не считал.

[План диагностики и нужные события](../docs/diagnostic-plan.md). Новых событий из плана в Excel пока нет.""")
    md("""## 6. План A/B-теста

После диагностики я выбрал бы одно изменение после регистрации. В контроле оставил бы текущий работающий сценарий, в тестовой группе показал бы изменение. Найденный технический сбой сначала исправил бы.

Назначение — по стабильному user_id, 1:1, сразу после регистрации и до показа изменения. Основная метрика — доля всех назначенных с готовым экраном поиска (`search_screen_loaded`) за 24 часа. Защитная бизнес-метрика — первая завершённая поездка за 7 суток. Окна перед запуском проверил бы по задержкам действий.

Для примера выборки взял независимый бинарный исход, p0=50%, двусторонний α=5%, мощность 80%, равные группы. p0 — допущение, а не измеренная пользовательская частота из Excel.""")
    code("""
    scenarios = experiment_scenarios()
    scenarios_view = scenarios[['absolute_mde', 'assumed_treatment_probability', 'participants_per_arm', 'total_participants']].copy()
    scenarios_view['absolute_mde'] = scenarios_view['absolute_mde'].map(lambda x: f'+{x * 100:.0f} п.п.')
    display(scenarios_view
        .rename(columns={'absolute_mde': 'Абсолютный MDE', 'assumed_treatment_probability': 'Плановый treatment',
                         'participants_per_arm': 'Участников на вариант', 'total_participants': 'Всего участников'})
        .style.format({'Плановый treatment': '{:.0%}'}))
    """)
    md("""Для обнаружения +3 п.п. нужно примерно **4356 участников на группу, 8712 всего**. Это расчёт чувствительности теста. Число подходящих уникальных участников в день неизвестно, поэтому календарный срок пока не считаю.

Помимо выборки нужны полные недели, окно последних участников и доставка событий. До старта отдельно выбрал бы MDE, минимально полезный эффект и допустимые потери защитных метрик. Отсутствие значимого ухудшения ещё не исключает вред: нужна достаточная точность проверки.

[Полный план, формула и ссылки на методы](../docs/experiment-plan.md).""")
    md("""## 7. Запуск и результат

Excel и CSV включены в проект. Расчёты и рисунки пересоздаются локально. Последняя ячейка сохраняет таблицы и сверку, команда из README выполняет ноутбук и обновляет PDF.

Я нашёл самое заметное изменение между регистрацией и поиском и сверил расчёты Excel с Python. Следующий шаг — проверить события пользователей и релизы, чтобы выбрать исправление.""")
    code("""
    from scripts.reproduce import reproduce
    _ = reproduce()
    display(pd.DataFrame({'Артефакт': [
        'results/weekly_metrics.csv', 'results/period_metrics.csv',
        'results/transition_comparison.csv', 'results/volume_comparison.csv',
        'results/source_reconciliation.csv', 'results/data_quality.json',
        'results/experiment_scenarios.csv', 'reports/figures/*.png',
    ]}))
    """)
    notebook = nbf.v4.new_notebook(cells=cells, metadata={
        "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
        "language_info": {"name": "python", "version": "3.11"},
        "authors": [{"name": "Илья Пашов"}],
    })
    path = ROOT / "notebooks/funnel_analysis.ipynb"
    path.parent.mkdir(exist_ok=True)
    nbf.write(notebook, path)
    print(f"Built notebook with {len(cells)} cells")


if __name__ == "__main__":
    build()
