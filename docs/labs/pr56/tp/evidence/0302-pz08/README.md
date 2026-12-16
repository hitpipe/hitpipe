# МДК 03.02 ПЗ 8 • Processing

[Решение](gate.log) · [Условия](PLAN.md) · [Состав](inventory.log) · [Сборки](identity.log) · [Личный раздел качества](quality.md) · [Установка и контроль](guide.md)

Область — один исполняемый пакет из поставки ПЗ 5, ветка codex/pr34-methodics-20261128. Изменён только сборщик Linux arm64 и соответствующий lock. RC1 сохраняется для сравнения, выдаче подлежит только RC2. Локальная пересборка из чистого клона RC2 совпала с Actions. [Сборка, race, vet и build на Go 1.27.5](raw/local.log) и [проверки старой среды Go 1.27.2](raw/workspace.log) приведены отдельно.

## Получение и повтор

Из полного клона с тегами, из корня репозитория. Нужны Git, gh, Bash, Python 3, shasum, Docker Linux arm64. Выходные каталоги вне клона. В архиве для ревью packages уже содержит три входных комплекта. Для получения из Actions до истечения срока хранения:

```bash
set -eu
D=docs/labs/pr56/tp/evidence/0302-pz08
(cd "$D" && shasum -a 256 -c SHA256SUMS)
for spec in base:49791938336 rc1:49795399477 rc2:49796056380; do
  id=${spec#*:}
  gh run download "$id" -R hitpipe/hitpipe -n "processing-linux-arm64-$id" -D "../packages/${spec%:*}"
done
python3 "$D/gate.py" ../packages
```

Команда gate.py проверяет зафиксированную пару версий и пересчитывает три журнала в каталоге работы. Она использует исходные протоколы и локальные архивы. Это проверка конкретной поставки, не универсальный автоматический допуск новых пакетов. Классификация сигналов и полнота разделов дополнительно проверены по материалам. В raw/rcN/ хранится JSON Actions, scan.json — поток JSON-объектов govulncheck. Идентификаторы повторяются в сообщениях по модулям, пакетам и символам. Ведомость включает files.sha256, buildinfo.txt, imports.txt, modules.txt и запись VERSION внутри пакета.

## Независимый повтор экспериментов

Использованы Gitleaks 8.30.1 из официального релиза для macOS arm64 и govulncheck 1.11.0. Сборка последнего в Linux arm64 из Go proxy с проверкой сумм Go, [данные инструмента](raw/tool.log). Для чистой установки используется Debian slim по digest из platform.lock. Для доступа к strace дополнительно применяется образ ПЗ 3 на Debian 12. Утилита проверяется от hp-run, без сети в контейнере. Производственный лимит учебного CLI сохранён. При обновлении базы Go новые результаты следует рассматривать отдельно.

```bash
mkdir -p ../tools
docker run --rm -e GOBIN=/out -v "$PWD/../tools:/out" golang:1.27.2-bookworm bash -ec 'go install golang.org/x/vuln/cmd/govulncheck@v1.11.0; go version -m /out/govulncheck'
docker image inspect hit166-observer:go1.27.2 >/dev/null || docker build -t hit166-observer:go1.27.2 docs/labs/pr34/tp/evidence/0104-pz03
for rc in rc1 rc2; do
  tag=0302-pz08-tp-$rc
  out=../repeat-$rc
  mkdir "$out"
  bash "$D/history.sh" "$tag" > "$out/history-reviewed.log"
  bash "$D/inventory.sh" "$tag" "../packages/$rc" "$out" ../tools
  bash "$D/stand.sh" "$tag" "../packages/$rc" ../packages/base "$out/installed"
done
```

Для установки без Docker см. [руководство](guide.md). В повторе сценария защиты сохранён check.py из ПЗ 7, изменён только каталог записи протоколов. /tmp/check — ссылка на установленный файл. Время и RSS взяты из 297 строк на кандидата по измерителю ПЗ 6. Для подписи версий в summary.py заменены только обозначения A и B. Параметры контейнеров и команды записаны в slim.log и observe.log. В истории при совпадениях dir возвращает 1. Итоговый скрипт history.sh дополнительно проверяет три конкретные записи go.sum и прерывается при иной находке. Временная выгрузка удаляется. Сырые значения сигналов не публикуются.
