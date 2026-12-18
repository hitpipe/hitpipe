# HIT-172 · Протокол ресурсов IAM

Учебная база backend `e8f6415dc30169de18b9c971d440f790eb6da583`, методичка
`260326693405b28746a92e596fea52467582f506`, исходники опытов
`112e5267a3090a1a1f42830c4d971b63828a7a4e`. Данные синтетические.
[Ожидания](expectations.md) записаны до запуска в коммите
`27251f1fc082f530e06e6650cb9c356f2340d9b4`.

## Наблюдение и IPC

Потребуются Linux с `/proc`, Go 1.27.2, Python 3 и strace 6.19. На ноутбуке
`strace` взят из Ubuntu `6.19+ds-0ubuntu5` и распакован `dpkg-deb -x` в
отдельный каталог. Из `services/iam`:

```sh
export GOTOOLCHAIN=go1.27.2 GOWORK=off
lab_tmp=$(mktemp -d)
go build -o "$lab_tmp/iam-contractcheck" ./cmd/iam-contractcheck
go build -o "$lab_tmp/resources" ./tools/pr34/dk/resources
python3 tools/pr34/dk/resources/observe.py \
  --strace "$(command -v strace)" \
  --cli "$lab_tmp/iam-contractcheck" --ipc "$lab_tmp/resources" \
  --logs "$lab_tmp/trace"
```

Для защиты CR-001 запускать не требуется. В `observe.py` можно выбрать
`--case closure`, `--case cli`, `--case split` или `--case faults`.
IPC также запускается обычным конвейером оболочки:

```sh
"$lab_tmp/resources" send --split one two three | "$lab_tmp/resources" receive
```

[observations.log](observations.log) содержит команды, показатели трёх
состояний и результаты обеих сторон. Полная трасса CLI —
[iam-contractcheck.strace](iam-contractcheck.strace). Отдельные трассы
`ipc-…-send.strace` и `ipc-…-receive.strace` соответствуют каждому случаю.
Задержки `openat` введены для выборки `/proc`, они влияют на длительность
сценария. Исходные PID, TID и FD сохранены в протоколах.

### Файловый адаптер

```sh
go test ./internal/adapters/fixtures/sessionlookup -run '^TestFileDescriptorOwnership$' -count=1 -v
go test -count=1 ./...
go test -race -count=1 ./...
go vet ./...
```

[ownership.log](ownership.log) содержит проверки живого `/proc/self/fd`.
[ownership.strace](ownership.strace) показывает `ENOENT` при открытии, `EISDIR`
при чтении и закрытие без чтения после отмены. [go-checks.log](go-checks.log)
содержит отдельную проверку модуля IAM. [build-source.log](build-source.log)
фиксирует хеши собранных бинарников и исходников.

## CR-001 на изолированных PostgreSQL 18.6 и 18.7

В сравнении использовались PostgreSQL Ubuntu/amd64 PGDG с официального
[архива apt.postgresql.org](https://apt.postgresql.org/pub/repos/apt/pool/main/p/postgresql-18/).
Скачанные `postgresql-18` и `postgresql-client-18` имеют точные версии
`18.6-1.pgdg26.04+2` и `18.7-1.pgdg26.04+2`. Временные каталоги содержат
содержимое пакетов, распакованных `dpkg-deb -x` без sudo. Скрипту требуются
`bwrap`, разрешённые пространства имён и `libpq5` из Ubuntu 26.04.
Контрольные суммы пакетов и тестовой SQL зафиксированы в
[postgres-comparison.log](postgres-comparison.log).

Из `services/iam` можно собрать интеграционный тест в отдельной папке и
запустить с принятыми тестовыми пакетами. Имена пакетов внутри `pg_tmp`
приведены в протоколе. `18.6/`, `18.7/` и `libpq/root/` — каталоги распаковки.

```sh
pg_tmp=$(realpath /путь/к/распакованным/тестовым/пакетам)
proof=$(realpath ../../docs/labs/pr34/dk/evidence/0104-pz03)
cp "$proof/run-pg-version.sh" "$pg_tmp/"
mkdir -p "$pg_tmp/repeat"
go test -tags=integration -race -c -o "$pg_tmp/iam-pg-test" ./internal/adapters/postgres/sessionlookup
bash "$proof/run-pg-comparison.sh" "$pg_tmp" \
  internal/adapters/postgres/sessionlookup/testdata/iam.sql "$pg_tmp/repeat"
```

Для каждой версии создаётся и удаляется новый кластер. Сеть содержит только
`lo`, окружение очищается, файл SQL монтируется для чтения. Роль тестового
чтения ограничена `hp_iam_app` и `default_transaction_read_only=on`.
Параметры сохранности при запросах `fsync`, `full_page_writes`,
`synchronous_commit` включены. Настройки `trust`, `--no-sync` при `initdb`
и отдельный `tmpfs` относятся к этому одноразовому опыту.

[PostgreSQL 18.6](postgres-18.6.log) и [PostgreSQL 18.7](postgres-18.7.log)
подтверждают 9/9 тестов на каждой версии. [CR-001](../../../CR-001.md),
[HP-ADR-010](https://hitpipe.atlassian.net/wiki/spaces/Hitpipe/pages/24608769) и
[официальное уведомление](https://www.postgresql.org/support/security/CVE-2026-120154/)
описывают причину обновления. Прогоны проверяют обычный `SELECT` адаптера Lookup
на обеих версиях. Измерения физического пула PostgreSQL и эксперимент со сценарием
CVE в работу не входили.

[Снимки](figures) получены из xterm в отдельном Xvfb с локальной аутентификацией.
В терминал выведены выдержки из исходников и настоящих захваченных протоколов,
часть абсолютных путей в подписях сокращена. Полные сырые данные приложены.
