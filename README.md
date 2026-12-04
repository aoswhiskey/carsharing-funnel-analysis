# Анализ воронки каршеринга

[![Проверки](https://github.com/aoswhiskey/carsharing-funnel-analysis/actions/workflows/validate.yml/badge.svg)](https://github.com/aoswhiskey/carsharing-funnel-analysis/actions/workflows/validate.yml)

В этом проекте я разбирал, почему стало меньше первых поездок в каршеринге. Взял данные за 56 дней, посчитал переходы между этапами, сверил расчёты Excel с Python и построил графики.

## Что получилось

Сравнил первые шесть недель с последними двумя. Установок в среднем за день стало больше, а первых поездок — меньше. Основное падение оказалось между регистрацией и поиском автомобиля.

| Показатель | Первые 6 недель | Последние 2 недели |
|---|---:|---:|
| Установка → регистрация | 66,95% | 67,19% |
| Регистрация → поиск | 72,16% | 49,85% |
| Поиск → просмотр авто | 79,63% | 82,60% |
| Просмотр → бронь | 77,87% | 79,41% |
| Бронь → первая поездка | 87,99% | 86,74% |
| Установка → первая поездка | 26,36% | 19,06% |

![Динамика по неделям](reports/figures/weekly_ratios.png)

Я бы начал проверку с события поиска, ошибок приложения и различий по каналам и регионам. В данных есть только дневные суммы, без отдельных пользователей, поэтому точную причину падения по ним определить нельзя.

## Что внутри

- [Ноутбук с расчётами](notebooks/funnel_analysis.ipynb), [PDF-отчёт](reports/analysis.pdf) и [HTML-отчёт](reports/analysis.html).
- [Исходные данные и описание полей](data/README.md).
- [План диагностики](docs/diagnostic-plan.md) и [план A/B-теста](docs/experiment-plan.md). Сам тест я не проводил.

## Запуск

Нужен Python 3.11. Из папки проекта:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python scripts/reproduce.py
python scripts/run_notebook.py
```

На Linux и macOS окружение активируется командой `source .venv/bin/activate`.
Проверки: `python -m unittest discover -s tests -v`.

Обновление PDF: [инструкция](docs/pdf-export.md).

Стек: Python, pandas, matplotlib, openpyxl, Jupyter, Excel.
