# Processing · ПЗ №5 · Р1–Р6

Команды выполняются из корня клона с историей PR №119. Для диагностики использованы Docker на Apple Silicon, Linux arm64, кросс-сборка Go 1.27.2 для Linux amd64 и эмуляция QEMU user. Установку инструментов выполняет Dockerfile. При запуске контейнера сеть отключена. Результаты экспериментов хранятся в logs, исходные снимки Terminal — one.png, two.png и three.png. Исполнитель — Codex по поручению Т. А. Патрушева.

## Повтор

Для каждого запуска используется чистый экспорт модуля в /src. Зависимости Go внешних модулей не требуют. Скрипты запускаются через bash. Для контрольных отказов ожидаются ненулевые коды.

```bash
set -eu
lab=docs/labs/pr56/tp/evidence/0104-pz05
out=$(mktemp -d)
cp -R "$lab/." "$out/"
docker build -t tp-debug05 "$lab"
run_lab() {
  docker run --rm --network none -e GOARCH=amd64 -e CGO_ENABLED=0 -e GOMAXPROCS=2 \
    -v "$out/$version/services/processing:/src:ro" -v "$out:/out" -w /src tp-debug05 "$@"
}
for version in 31522ae7b9a9ec772d0977879cf59031380f966f 4ffc5f3a0931bef31aadb449223f3034f4105db0 b88f23606b92591315b4b5620492c85b58a68e77; do
  mkdir "$out/$version"
  git archive "$version" services/processing | tar -xf - -C "$out/$version"
  case "$version" in
    31522ae*)
      run_lab bash /out/build.sh
      for i in 1 2 3; do run_lab qemu-x86_64 /out/debug --fixture /out/bad.json --format json; done
      run_lab bash /out/trace.sh debug locate.gdb
      for mode in debug release; do run_lab bash /out/trace.sh "$mode" compare.gdb; done
      for script in one.gdb two.gdb; do run_lab bash /out/trace.sh debug "$script"; done
      run_lab bash /out/display.sh
      ;;
    4ffc5f3*)
      result=0
      run_lab go test -exec=qemu-x86_64 -count=1 -run TestFixtureOffset -v ./internal/adapters/fixtures/input || result=$?
      test "$result" = 1
      ;;
    b88f236*)
      run_lab bash /out/check.sh
      docker run --rm --network none -v "$out/$version/services/processing:/src:ro" -w /src golang:1.27.2-bookworm go test -race -count=1 ./...
      ;;
  esac
done
```

## Границы и наблюдения

В bad.json единственное отличие от testdata/valid.json — замена Z на +00:60 в session_created_at. Минимальный вход для StrictDecode приведён в red.log. База 31522ae дала VALID трижды (before.log). Ход проверки гипотез зафиксирован в hypotheses.md и locate.log. Первый сценарий debug.gdb ожидал UnmarshalJSON, стек показал UnmarshalText. Следующие попытки обнаружили несовместимый синтаксис GDB и повторный останов при перечитывании файла. Журналы first.log, attempt2.log и attempt3.log сохранены. Завершившийся сеанс использует locate.gdb. Дополнительный скрипт display.sh сокращает имена пакетов в выводе для экрана.

Debug и Release построены на базе. В build.log после успешной сборки утилита file оказалась недоступна, поэтому архитектура проверена через readelf (binaries.log). В build.sh для повтора используется readelf. Адреса и номера потоков могут отличаться. На 4ffc5f3 добавлен только тест. На b88f236 изменения проверены командами check.sh (check.log). После перезапуска Docker выполнен дополнительный прогон race на Linux arm64 (docker-offline.log, race-arm64.log). Это отдельный контроль вне эмулятора.

## Р4–Р6. Отдельная команда refund-count-lab

По сообщению Тимофея, преподаватель разрешил использование ИИ, включая реализацию на ассемблере. Код, эксперименты и отчёт подготовлены с помощью OpenAI Codex. Прогнозы и исходники зафиксированы до выполнения в e9b46463af38c7214559617c6d3ffedbf39b3397. Для повтора из корня клона с историей PR на той же платформе выполните следующие команды.

```bash
set -eu
lab=docs/labs/pr56/tp/evidence/0104-pz05
(cd "$lab" && shasum -a 256 -c SHA256SUMS)
sha=e9b46463af38c7214559617c6d3ffedbf39b3397
w=$(mktemp -d)
git archive "$sha" services/processing | tar -xf - -C "$w"
mkdir "$w/out"
cp "$lab"/abi/*.sh "$lab"/abi/*.gdb "$w/out/"
docker build -t tp-debug05 "$lab"
docker run --rm --network none -v "$w/services/processing:/src:ro" -v "$w/out:/out" -w /src \
  -e SOURCE_SHA="$sha" -e GOARCH=amd64 -e CGO_ENABLED=1 -e CC=x86_64-linux-gnu-gcc \
  -e GOMAXPROCS=2 -e QEMU_LD_PREFIX=/usr/x86_64-linux-gnu tp-debug05 \
  bash -ec 'bash /out/build-abi.sh; bash /out/debug-abi.sh debug; bash /out/debug-abi.sh release; bash /out/source.sh; bash /out/caller.sh'
```

В abi/build.log записаны команды, версии, хеши ELF, оба листинга и проверки. В debug.build и release.build приведён вывод go build -x -work. Для повторной сборки нужен свежий контейнер без кеша Go. В debug.log и release.log хеши сопоставляются с build.log. Строки IN и OUT печатает observe.gdb по регистрам и памяти остановленного процесса. Проверяются адрес следующей инструкции, выравнивание стека и значения шести регистров до и после каждого вызова. Адреса и порядок вывода потоков могут меняться. В конце журналов записан код выхода команды docker exec. Для рисунка 5 отобраны строки из debug.log, полный журнал сохранён. Рисункам 4–6 соответствуют four.png, five.png и six.png в abi.
