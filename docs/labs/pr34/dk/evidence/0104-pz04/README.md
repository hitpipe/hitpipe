# HIT-174. Воспроизведение замеров исполнения IAM

База IAM: e8f6415dc30169de18b9c971d440f790eb6da583.
Код замеренного среза: 79a7a17b7b9922584b7045805c9c549df1982915.
[Предварительные гипотезы](hypothesis.md) и фактические [условия](environment.log).
Все команды ниже запускаются из `services/iam`.

```sh
export GOTOOLCHAIN=go1.27.2 GOWORK=off
go build -trimpath -o /tmp/hit174-execution ./tools/pr34/dk/execution
/tmp/hit174-execution -mode cpu -fixtures testdata
/tmp/hit174-execution -mode io -fixtures testdata
/tmp/hit174-execution -mode baseline -fixtures testdata
/tmp/hit174-execution -mode counter -fixtures testdata
/tmp/hit174-execution -mode baseline -fixtures testdata
go test -count=1 ./...
go test -race -count=1 ./...
go vet -tags=integration ./...
go build -race -trimpath -o /tmp/hit174-execution-race ./tools/pr34/dk/execution
GORACE=halt_on_error=1 /tmp/hit174-execution-race -mode counter -fixtures testdata
```

- CPU: [тайминги](cpu.log), 524 288 снимков, 2 прогрева + 7 измерений на вариант.
  Пул считает статические непересекающиеся диапазоны и объединяет результаты в
  заранее выделенном массиве. Проверка заново очищаемого массива полная.
  S = T1/Tp, E = S/p, оценка f = (1/S−1/p)/(1−1/p).
- I/O: [тайминги](io.log), 8192 вызова, те же valid.json и idle-equal.json,
  тот же порядок, тёплый кэш, 2/7. Результаты целиком сверены с Fixed.
- Счётчик: [тайминги](counter.log), 4096 проб на вариант, 2/7 при замере.
  Расписание фиксировано: два Load до первого Store. Детерминированная
  потеря обновления, отдельные операции атомарны. Исправление Add сохраняет
  инвариант. 21,596 и 20,837 мс соответственно, интервалы перекрываются.
  Общий барьер влияет на замер. [Race detector](verify.log) завершился с 0 и
  подтверждает отсутствие обнаруженной гонки памяти в данном запуске.
- Повтор опыта ПР 2: [первая](baseline.log) и [вторая](baseline-rerun.log)
  серии File/Fixed, каждая 8192 решений на повтор, 2/7.
  [Решение, пределы и отклонённая замена авторитетного источника](ADR.md).
- [Краткая выборка из сырых журналов](results-summary.log).
- CR-001: эксперимент использует fixture-адаптеры, без PostgreSQL в замере.
  Отдельный интеграционный прогон того же модуля с 18.6/18.7 записан в HIT-172.
  Снимки в Word получены из отдельного xterm на локальном Xvfb, где отображены
  выдержки из этих журналов и кода. К каждой выдержке добавлен SHA-256 источника.
