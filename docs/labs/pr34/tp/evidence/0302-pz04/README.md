# HIT-168. Диагностика файлового адаптера Processing

[Карточка HIT-168](https://hitpipe.atlassian.net/browse/HIT-168) · [PR №105](https://github.com/hitpipe/hitpipe/pull/105) · [Учебный дефект HIT-168-EDU-01](https://hitpipe.atlassian.net/browse/HIT-168?focusedCommentId=17253). Ожидания закреплены до запуска на `a5c728e`. База `4060506`, рабочая проверка `a74049387a3b1fcb305ce1bcfb5918eb01224260`. Контрольная копия `46b6e09bfc685c95f81a565c95da9e6fe6e143e3` создана только для демонстрации и восстановлена до рабочего исходника. Рабочая ветка содержит прежний порядок обработки и регрессионный тест.

| Доказательство | Содержание |
| --- | --- |
| [Условия и команды](linux/run.log), [Dockerfile](Dockerfile), [сценарий](check.sh) | Linux/arm64, Go 1.27.2, strace 6.1, изолированные локальные пути, версии, SHA исходника, fixture и тестового бинарника |
| [Наблюдения](observations.json), [полный вывод](linux/lifecycle.log), [сырой strace](linux/lifecycle.trace) | PID 2203, 8 повторов в каждом из четырёх сценариев, набор FD до и после совпал. Linux присваивал разные TID потокам одного процесса |
| [Контрольный патч](educational-control.patch), [FAIL](linux/regression-before.log), [PASS](linux/regression-after.log), [восстановление](linux/restoration.log) | Один тест, exit 1 с открытым дескриптором и exit 0 с закрытым. После возврата локального дерева к `a740493` повтор тоже прошёл |
| [Штатная база](linux/baseline.log), [быстрая регрессия](linux/fast-fixtures.log), [race](linux/go-race.log), [vet](linux/go-vet.log), [build](linux/go-build.log) | Реальные команды и коды выхода. У контрольного прогона ожидается exit 1, рабочие проверки завершились с exit 0 |
| [CR-001 и Quality Gate](cr-001.md), [PostgreSQL](linux/postgres-18.7.log) | Сопоставлены требования и риски. Проверка PostgreSQL 18.7 выполнена отдельно от офлайн-диагностики |
| [Оценка Миллса](mills.md), [проверка источников](mills-audit.json), [повторная сверка HIT-161 и GitHub](historical-submission-check.log) | Исторические M=6, m=6, n=1. Связь с официальной сдачей ПР №2 не подтверждена. В протоколе указаны допущения и возможные смещения |

## Воспроизведение

В Linux с Go 1.27.2 и strace выполнить из `services/processing`:

```sh
go test -c -o /tmp/hit168-input.test ./internal/adapters/fixtures/input
(cd internal/adapters/fixtures/input &&
  strace -f -ttt -yy -s 64 -e trace=openat,read,close,readlinkat,getdents64,newfstatat,fstat \
    -o /tmp/hit168-lifecycle.trace /tmp/hit168-input.test -test.v -test.run '^TestFixtureResourceLifecycleLinux$')
go test -count=1 -v ./internal/adapters/fixtures/input -run '^TestReadClosesAfterPartialReadError$'
```

Из корня PR с опубликованными доказательствами учебный FAIL можно воспроизвести в отдельном временном дереве:

```sh
control_dir=$(mktemp -d)
git worktree add --detach "$control_dir" a740493
git -C "$control_dir" apply --unidiff-zero < docs/labs/pr34/tp/evidence/0302-pz04/educational-control.patch
(cd "$control_dir/services/processing" &&
  go test -count=1 -v ./internal/adapters/fixtures/input -run '^TestReadClosesAfterPartialReadError$')
# Проверить ожидаемый код 1 и сообщение о том, что дескриптор остался открыт.
git -C "$control_dir" apply -R --unidiff-zero < docs/labs/pr34/tp/evidence/0302-pz04/educational-control.patch
(cd "$control_dir/services/processing" &&
  go test -count=1 -v ./internal/adapters/fixtures/input -run '^TestReadClosesAfterPartialReadError$')
# Проверить ожидаемый код 0 после восстановления.
git worktree remove "$control_dir"
```

Ошибка EIO создаётся тестовой обёрткой после чтения реального первого фрагмента. В strace видны чтение 32 байтов и закрытие FD, а сам EIO фиксируется регрессионным тестом. Подготовка файлов и сверка их байтов выполняются отдельно от восьми диагностических попыток. В опубликованных логах префикс точки монтирования Docker заменён на `/out`. [Повторная проверка наблюдений](verify-observations.py) · [Четыре снимка Terminal](screens)

[Контрольные суммы отчёта и доказательств](sha256.json) рассчитаны от корня репозитория. Снимки сделаны в Terminal по сохранённым журналам. Из кадра убрана строка заголовка окна.

## Охват динамической диагностики

Проверены утечка FD и пропуск закрытия на исполненных путях, отказ открытия (ENOENT), обработка частичного чтения (тестовый EIO) и повреждённого JSON, возврат пустого результата при отказе и сохранность входных файлов. Гонки проверены отдельно детектором Go на путях полного набора тестов.

Целевой прогон не покрывает ошибки памяти и неопределённое поведение, исчерпание ресурсов, ошибки самого `close`, реальные аппаратные ошибки ввода-вывода, таймауты и прерывания, а также конкурентные вызовы адаптера. Сеть, провайдеры и эксплуатационные отказы БД в этот опыт не входят. Успешный отдельный прогон PostgreSQL подтверждает версию и откат временной таблицы.
