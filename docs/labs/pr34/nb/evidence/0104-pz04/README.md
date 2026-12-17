# Доказательства HIT-177

Авторские сценарии выполнены на закреплённой версии Stripe-адаптера после QE. Наблюдения ПР №3 использованы для разграничения файлового ресурса и вычислительного участка. [Исходник адаптера](https://github.com/hitpipe/hitpipe/blob/e8f6415dc30169de18b9c971d440f790eb6da583/deploy/edu/provider-demo/school_stripe_ingress.py) · [Протокол HIT-176](https://github.com/hitpipe/hitpipe/tree/13ec8216cbc07357c017efd963d3f5b5eade7b88/docs/labs/pr34/nb/evidence/0104-pz03)

| Материал | Содержание |
| --- | --- |
| [Протокол до замеров](protocol.md) | Вход, инварианты, прогревы, гипотеза и ожидаемое поведение. |
| [Сценарии](benchmark.py), [отдельная модель ошибки](unsafe_counter.py) | Процессы, потоки, счётчик и подготовленный JSON. |
| [Среда](runtime.txt), [сырые серии](raw-series.json), [сводка](summary.txt) | Условия, отпечаток набора, все прогревы и измерения, результаты контролируемой гонки. |
| [Проверки](test_benchmark.py), [локальный протокол](tests-local.txt) | Три проверки стенда и пять штатных тестов Stripe-адаптера. |
| [ADR](ADR.md) | Гипотеза, цена подготовки, вердикт и границы. |

## Повторение

В корне проверенного checkout:

```sh
evidence=docs/labs/pr34/nb/evidence/0104-pz04
image=python:3.12.11-slim@sha256:47ae396f09c1303b8653019811a8498470603d7ffefc29cb07c88f1f8cb3d19f
docker run --rm --network none -v "$PWD:/repo:ro" \
  -e PYTHONPATH=/repo/deploy/edu/provider-demo -w "/repo/$evidence" "$image" \
  python -B benchmark.py > "$evidence/raw-series.json"
python3 "$evidence/summarize.py" "$evidence/raw-series.json" > "$evidence/summary.txt"
```

Для проверки без замеров в той же среде выполните `python -B -m unittest -v test_benchmark` из каталога доказательств и `python -B -m unittest -v test_school_stripe_ingress` из каталога адаптера. Для нового прогона сохраняйте отдельный протокол среды. Состояние кэша — тёплое после генерации, предварительного чтения и прогревов, принудительной очистки не было.

## Снимки для отчёта

[Версии CPU](screenshot-01.jpg), [замеры CPU](screenshot-02.jpg), [замеры I/O](screenshot-03.jpg), [воспроизведение гонки](screenshot-04.jpg), [стоимость исправлений](screenshot-05.jpg), [базовая линия](screenshot-06.jpg), [повторный замер](screenshot-07.jpg).
