# Доказательства HIT-176

Исходный код адаптера закреплён на `e8f6415dc30169de18b9c971d440f790eb6da583`. При открытии работы проверено совпадение файлов адаптера и штатных тестов в ветке методичек с этой версией. Ожидания зафиксированы в [плане](plan.md) до прогона.

| Доказательство | Что в нём |
| --- | --- |
| [process.jsonl](process.jsonl), [process.strace](process.strace) | Состояния процесса, поток и дескриптор открытого файла, системные вызовы и выход. |
| [frame_send.py](frame_send.py), [frame_receive.py](frame_receive.py), [pipe_probe.py](pipe_probe.py) | Авторский обмен через канал и семь проверок. |
| [pipe.log](pipe.log), [pipe.strace](pipe.strace) | PID, общие концы канала, разбиение чтения, EOF и EPIPE. |
| [resource-baseline.jsonl](resource-baseline.jsonl), [resource-final.jsonl](resource-final.jsonl) | Исходные и итоговые снимки дескрипторов. В исходном запуске оставался открытый fd после синтетического отказа файловой обёртки, общий код выхода был 1. После исправления восстановление подтверждено во всех пяти случаях. |
| [tests-local.txt](tests-local.txt) | Все 13 тестов `provider-demo` прошли в Linux. |
| [postgres-check.sh](postgres-check.sh), [postgres-18.7.txt](postgres-18.7.txt) | Одноразовый PostgreSQL 18.7, штатная миграция Intake, версия схемы, видимость своих строк и откат. |

## Команды

Наблюдения выполнены в контейнере Linux aarch64 с Python 3.12.11 и strace 6.13. Для повторения соберите образ из `python:3.12.11-slim` с пакетом Debian `strace`. Скопируйте файлы из этого каталога и Python-файлы `deploy/edu/provider-demo/` в отдельные доступные для записи каталоги контейнера, укажите путь второго каталога в `PYTHONPATH`. В контейнере с `--network none` выполните `sh record.sh` в первом каталоге. Сценарий пишет протоколы рядом с собой.

Для первичного прогона использовался тот же `resource_probe.py`, вызов `python -B resource_probe.py all` и доработки ещё не было. Для PostgreSQL запустите из проверенной рабочей копии `sh docs/labs/pr34/nb/evidence/0104-pz03/postgres-check.sh`. Скрипту нужен объект Git `838e8b17e6bf8e6a392b154370948f7685a25d9e` со штатной миграцией, а также Docker. Контейнер БД создаётся без сетевого доступа и удаляется по окончании. [CR-001](https://github.com/hitpipe/hitpipe/blob/260326693405b28746a92e596fea52467582f506/docs/labs/pr34/CR-001.md).

## Снимки для отчёта

[Процесс](screenshot-01.jpg), [системные вызовы файла](screenshot-02.jpg), [контракт и код](screenshot-03.jpg), [дробное чтение](screenshot-04.jpg), [закрытие канала](screenshot-05.jpg), [поведение при отказе ресурса](screenshot-06.jpg).
