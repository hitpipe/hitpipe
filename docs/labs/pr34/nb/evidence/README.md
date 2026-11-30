# Доказательства HIT-163

Исходная версия: `e8f6415dc30169de18b9c971d440f790eb6da583`. Код и конвейер: `fc9aac56ba1b2d50ed3ca281c1911dacecc1d65b` в [PR №113](https://github.com/hitpipe/hitpipe/pull/113).

| Материал | Содержание |
| --- | --- |
| [ruff-baseline.txt](ruff-baseline.txt) | Первый запуск с основным набором правил. |
| [ruff-baseline-expanded.txt](ruff-baseline-expanded.txt), [рисунок 1](01-ruff-baseline.png) | Расширенный запуск на исходнике, 12 находок, в том числе SIM105. Снимок показывает извлечение из реального протокола. |
| [ruff-final.txt](ruff-final.txt) | Повторный запуск на исправлении. Обязательная проверка прошла, осталось 11 диагностических находок. |
| [CI Failure](https://github.com/hitpipe/hitpipe/actions/runs/46457860758), [извлечение из лога](ci-red.txt), [рисунок 2](02-ci-red.png) | Контрольная ветка `6315477`, SIM105, код 1. |
| [metrics.py](metrics.py), [metrics.txt](metrics.txt), [рисунок 3](03-metrics.png) | Расчёт Radon 6.0.1 на исходнике и ручная сверка. |
| [CI Success](https://github.com/hitpipe/hitpipe/actions/runs/46457867915), [извлечение из лога](ci-green.txt), [рисунок 4](04-ci-green.png) | Проверка кодового коммита PR. |
| [tests-linux.txt](tests-linux.txt) | Протокол 5 профильных и 13 расширенных тестов в Linux, Python 3.12.11. |
| [peer-pr100-vet.txt](peer-pr100-vet.txt) | Техническая проверка `go vet` по версии PR №100. |

Локальные тесты выполнены на рабочей копии с тем же изменением адаптера, которое вошло в `fc9aac5`. Команды внутри Linux-контейнера: `python -B -m unittest -v test_school_stripe_ingress` и `python -B -m unittest discover -v`. Контейнер запускался с `--network none` и каталогом исходников только для чтения.

Для метрик в корне репозитория запусти `python -m pip install radon==6.0.1` в отдельном окружении, затем `python docs/labs/pr34/nb/evidence/metrics.py`. Скрипт читает закреплённый исходник через Git.

Личное замечание в [PR №100](https://github.com/hitpipe/hitpipe/pull/100) и независимая обратная связь по PR №113 ожидаются.
