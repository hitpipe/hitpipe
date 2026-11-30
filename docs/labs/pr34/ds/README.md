# Delivery. Комплект отчётов ds

Отчёты и программы воспроизведения подготовлены Codex по поручению Lasarc. Исходный срез Delivery — [e8f6415](https://github.com/hitpipe/hitpipe/tree/e8f6415dc30169de18b9c971d440f790eb6da583). Тесты работают на временных файлах, SQLite и подставном провайдере. Два контейнера CR-001 проверяют штатную SQL-схему Delivery на синтетических данных.

| Карточка | Отчёт | Доказательства |
| --- | --- | --- |
| [HIT-164](https://hitpipe.atlassian.net/browse/HIT-164) | [Контроль качества](reports/0302-pz03-ds.docx) | [Ruff, Radon и CI](evidence/0302-pz03/) |
| [HIT-179](https://hitpipe.atlassian.net/browse/HIT-179) | [Ресурсы и границы](reports/0104-pz03-ds.docx) | [IPC, strace и PostgreSQL](evidence/0104-pz03/) |
| [HIT-180](https://hitpipe.atlassian.net/browse/HIT-180) | [Модели исполнения](reports/0104-pz04-ds.docx) | [Гипотезы, ряды отсчётов и ADR](evidence/0104-pz04/) |
| [HIT-181](https://hitpipe.atlassian.net/browse/HIT-181) | [Диагностика и регрессия](reports/0302-pz04-ds.docx) | [Отказы, один тест до и после, полный набор](evidence/0302-pz04/) |

## Воспроизведение

Команды выполняются в Linux с Python 3.12+ из корня ветки [PR №117](https://github.com/hitpipe/hitpipe/pull/117). Для трассировки требуется strace. Для SQL-проверки установить образы `postgres:18.6` и `postgres:18.7`, указанные в протоколах с digest.

```bash
lab=docs/labs/pr34/ds/evidence
python3 -m pip install ruff==0.14.6 radon==6.0.1
ruff check --select E4,E7,E9,F,I,B,SIM deploy/edu/provider-demo/provider_egress.py deploy/edu/provider-demo/test_provider_egress.py
(cd deploy/edu/provider-demo && python3 -B -m unittest discover -v)
for phase in lifecycle exchange publication; do
  strace -f -yy -s 100 -e trace=openat,read,write,close,socketpair,sendto,recvfrom,shutdown,fsync,rename,exit_group \
    -o "/tmp/pr34-$phase.strace" python3 -B "$lab/0104-pz03/resources.py" "$phase"
done
bash "$lab/0104-pz03/cr001.sh"
python3 -B "$lab/0104-pz04/models.py"
python3 -B "$lab/0302-pz04/diagnostics.py"
```

Для красного прогона скопировать fixture-набор из рабочего коммита во временный каталог, заменить только `provider_egress.py` исходником из QE и запустить `python3 -B -m unittest -v test_provider_egress.EgressTests.test_create_rejects_malformed_success_without_journal_write` из каталога адаптера. На рабочем коммите выполнить ту же команду и полный набор. Баг зарегистрирован в [HIT-182](https://hitpipe.atlassian.net/browse/HIT-182).

В трассы по возможности включены все вызовы выбранных классов. Абсолютный путь рабочего каталога в опубликованных текстовых артефактах сокращён до `<repo>`. Изображения в отчётах — браузерные снимки отображённых фрагментов фактического вывода и кода. Оригинальные сырые измерения, журналы и внешние ссылки позволяют проверить эти фрагменты.

## Проверки и приёмка

Быстрый контур Delivery успешен на [5967fea](https://github.com/hitpipe/hitpipe/actions/runs/46518726974/job/142201339293). Отдельная ветка с намеренно неиспользуемым импортом дала ожидаемый [отказ Ruff](https://github.com/hitpipe/hitpipe/actions/runs/46519186025/job/142202980547), временный PR закрыт. В PR №117 запрошен независимый отзыв Никиты Будыкина. Ручная приёмка относится к карточкам и не следует из статуса CI. Источники для исторического `n` перечислены в HIT-161 и не позволяют указать численную оценку Миллса.
