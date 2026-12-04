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

    md("""
    # Воронка каршеринга: где изменился путь до первой поездки

    Илья Пашов · анализ учебного кейса

    **Что изменилось:** на неделях 7–8 отношение первых поездок к установкам снизилось
    с **26,36% до 19,06%**. Самый большой перепад среди соседних этапов —
    регистрация → поиск: **72,16% → 49,85% (−22,30 п.п.)**.

    **Следующий шаг:** проверить измерение поиска, переход
    после регистрации, API и состав трафика. Причина изменения не установлена.

    Это описательный анализ 56 дневных агрегатов за 06.01–02.03.2025.
    Без user_id и правил когорт отношения счётчиков нельзя считать подтверждённой
    пользовательской конверсией. Эксперимент ниже только спроектирован.
    """)
    md("""
    ## 1. Задача и источник

    Локализовать изменение между установкой и первой поездкой, проверить расчёты
    исходного Excel и предложить следующий проверяемый шаг.

    Даны шесть счётчиков: установки, регистрации, открытие поиска, просмотр авто,
    бронирование, первая поездка. Единица строки — календарный день. Восемь полных
    недель Пн–Вс исключают различие долей дней недели между двумя периодами,
    но не устраняют сезонность, изменение аудитории и другие временные факторы.

    [Словарь и происхождение данных](../data/README.md) ·
    [Неизменённый XLSX](../data/raw/funnel_source.xlsx) ·
    [Нормализованный CSV](../data/raw/daily_funnel.csv).
    Происхождение данных как реальных или синтетических и условия их распространения
    не документированы в предоставленных материалах.
    """)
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
    md("""
    ## 2. Проверка данных и сверка с Excel

    Проверяются схема, даты, дубликаты, непрерывность календаря, числовые типы,
    целочисленность и неотрицательность счётчиков, соответствие номера недели дате.
    Пропущенные дни не заполняются нулями. Нулевой знаменатель даёт NaN, а не 0%.

    Дополнительно наблюдается убывание счётчиков по этапам в каждом дне.
    Это диагностическое свойство, а не доказательство одинаковой когорты.
    """)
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
    md("""
    **Результат:** все 56 строк CSV совпадают с XLSX после нормализации дат/заголовков;
    70 формул и сохранённых значений сверены с независимой арифметикой Python:
    6 итогов + 48 недельных сумм + 16 процентных расчётов.

    openpyxl не пересчитывает Excel: проверены тексты формул, сохранённый кэш и
    свежие суммы Python. Нативный пересчёт в Excel при изменении входа здесь
    не проводился. [Полная сверка](../results/source_reconciliation.csv).
    """)
    md("""
    ## 3. Недельная динамика

    Для каждого периода: отношение = сумма следующего этапа / сумма предыдущего.
    Все проценты ниже считаются по суммам, а не усреднением дневных процентов.
    Граница недели 7 выбрана по наблюдаемому ряду; сведений о релизе в эту дату нет.
    """)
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
    md("""
    На всех шести первых неделях отношение поиска к регистрациям находится
    в диапазоне **70,82–74,10%**; на неделях 7–8 — **49,36–50,34%**.
    Общий показатель на неделях 1–6 — **25,65–27,49%**, затем **18,55–19,57%**.
    Снижение видно в обеих последних неделях и не создаётся одним необычным днём.
    Это описательная проверка устойчивости, а не тест статистической значимости.
    """)
    md("""
    ## 4. Сравнение периодов

    База: **06.01–16.02.2025, 42 дня**. Поздний период: **17.02–02.03.2025, 14 дней**.
    Суммы используются для расчёта отношений; для сравнения объёмов — среднее за день.
    """)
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
    md("""
    Главный перепад — **−22,30 п.п.** на регистрации → поиске. Однако остальные
    переходы не остались неизменными: поиск → просмотр **+2,98 п.п.**, просмотр →
    бронь **+1,54 п.п.**, бронь → поездка **−1,25 п.п.**

    Условное отношение после поиска может увеличиться из-за отбора оставшихся
    пользователей или различий счётчиков. По этим отношениям нельзя судить об улучшении последующих этапов для одних и тех же пользователей.
    Произведение пяти переходов равно общей доле **арифметически**, но это тождество
    не доказывает ни общность пользователей, ни причину падения.
    """)
    code("""
    display(volumes.rename(columns={
        'stage': 'Код', 'label': 'Этап', 'baseline_per_day': 'Недели 1–6, в день',
        'recent_per_day': 'Недели 7–8, в день', 'change_per_day': 'Изменение в день',
        'relative_change_pct': 'Относительное изменение, %',
    }).drop(columns='Код').style.format(precision=2))
    display(Image(filename=str(ROOT / 'reports/figures/daily_volumes.png'), width=1100))
    """)
    md("""
    Установок в день стало больше на **7,75%**, регистраций — на **8,13%**.
    При этом поисков стало меньше на **25,29%**, первых поездок — на **22,09%**.
    Следовательно, падение числа первых поездок за день не объясняется одним
    уменьшением количества установок. Но качество/источники трафика неизвестны,
    поэтому исключить изменение аудитории нельзя.
    """)
    code("""
    display(Image(filename=str(ROOT / 'reports/figures/daily_ratios.png'), width=1100))
    """)
    md("""
    ## 5. Что проверить в первую очередь

    1. Наблюдаемое снижение устойчиво в обеих последних неделях. Самое сильное
       изменение соседних счётчиков — регистрация → поиск.
    2. Дневные объёмы установок/регистраций выросли, а поисков/поездок снизились.
       Число установок и качество трафика — разные факторы; второй пока не измерен.
    3. Причина не доказана: возможны изменение трекинга, UI/API, состава аудитории,
       доступности машин, допуска к сервису или зрелости когорт.
    4. Нужна выгрузка с идентификаторами, временем/версией событий и релизами.
       Приоритет — проверить полноту/семантику события поиска, затем переход и API,
       затем сопоставимые сегменты и зрелые когорты.

    Нет user_id/session_id, определения уникальности событий, общего окна прохождения,
    каналов и версий приложения. Нет данных об отменах, деньгах и стоимости изменений.
    По этим данным нельзя оценить причинный эффект, потери выручки или подтвердить
    технический сбой. A/B-тест ещё не проводился.

    [Диагностический план и предлагаемый контракт событий](../docs/diagnostic-plan.md).
    Новые микрособытия в плане — запрашиваемые поля, в текущем XLSX их нет.
    """)
    md("""
    ## 6. План будущего эксперимента

    Только после диагностики выбрать одно конкретное изменение после регистрации.
    В контрольной группе — текущий работоспособный сценарий, в тестовой — выбранное улучшение.
    При подтверждённом техническом инциденте сначала восстановить работоспособность.

    **Единица:** стабильный user_id; назначение 1:1 после регистрации, до воздействия.
    **Основная метрика:** доля назначенных подходящих пользователей с готовым экраном поиска
    (search_screen_loaded) за 24 часа. **Контрольная бизнес-метрика:** первая завершённая поездка
    за 7 суток. Оба окна — предположения, требующие согласования.
    Знаменатель ITT включает всех назначенных, даже не открывших поиск.

    Для иллюстрации выборки: независимый бинарный исход, p0=50%, двусторонний α=5%,
    мощность 80%, равные группы. p0 не является подтверждённой когортной оценкой из XLSX.
    """)
    code("""
    scenarios = experiment_scenarios()
    scenarios_view = scenarios[['absolute_mde', 'assumed_treatment_probability', 'participants_per_arm', 'total_participants']].copy()
    scenarios_view['absolute_mde'] = scenarios_view['absolute_mde'].map(lambda x: f'+{x * 100:.0f} п.п.')
    display(scenarios_view
        .rename(columns={'absolute_mde': 'Абсолютный MDE', 'assumed_treatment_probability': 'Плановый treatment',
                         'participants_per_arm': 'Участников на вариант', 'total_participants': 'Всего участников'})
        .style.format({'Плановый treatment': '{:.0%}'}))
    """)
    md("""
    Например, +3 п.п. требует примерно **4356 участников на вариант, 8712 всего**.
    Это сценарий мощности, а не обещанный эффект. Число регистраций в XLSX нельзя
    напрямую перевести в число подходящих уникальных пользователей в день; календарный срок пока неизвестен.
    Нужны набор выборки, полные недельные циклы, созревание последней когорты и доставка событий.

    MDE, минимально полезный бизнес-эффект и правило внедрения — разные параметры.
    Отсутствие значимого ухудшения guardrail не доказывает безопасность: нужна
    заранее согласованная допустимая потеря и достаточная точность проверки.
    Историческим агрегатам не приписываются пользовательские p-value или биномиальные CI.

    [Полный A/B-план, формула и первичные методические источники](../docs/experiment-plan.md).
    """)
    md("""
    ## 7. Воспроизведение и итог

    Исходный snapshot и нормализованный CSV включены в проект; подключения к внешним
    сервисам не нужны. Расчёты и рисунки пересоздаются из исходных значений.
    Финальная ячейка сохраняет таблицы и журнал сверки. Команда из README также
    выполняет notebook и экспортирует этот отчёт в HTML.

    Изменение локализовано на переходе от регистрации к поиску; расчёты Excel
    сверены с Python. Чтобы выяснить причину и выбрать исправление, нужны события
    с идентификаторами пользователей и сведения о релизах.
    """)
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
