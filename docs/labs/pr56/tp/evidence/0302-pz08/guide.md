# Руководство по передаче • Т. А. Патрушев, С322

Передаётся только архив processing-1.0.1-linux-arm64.tar.gz из **0302-pz08-tp-rc2**, сборка [49796056380](https://github.com/hitpipe/hitpipe/actions/runs/49796056380), [артефакт 16996933423](https://github.com/hitpipe/hitpipe/actions/runs/49796056380/artifacts/16996933423). В архиве для ревью это packages/rc2. У RC1 то же имя, но иная сумма. Оператору передаётся только RC2. Отдельно хранить доверенную сумму из этой инструкции.

Чистая Debian 12 arm64, Bash, coreutils, tar, gzip, passwd, util-linux и diffutils. Нужен root для установки, обычный PATH с /usr/local/bin. Для работы CLI не нужны Go, сеть и пароли. Остановить параллельные запуски на время установки. Из каталога пакета выполнить один раз на новом стенде.

```bash
set -eu
name=processing-1.0.1-linux-arm64
echo "e407ff6f71bd9104551f55a674ff81d3eaa41a60cb609652ca37b57bdb909ef5  $name.tar.gz" | sha256sum -c -
groupadd hp-read
useradd -M -g hp-read -s /usr/sbin/nologin hp-run
useradd -M -g hp-read -s /usr/sbin/nologin hp-config
tar -xzf "$name.tar.gz"
bash "$name/install.sh"
cmp "$name/processing-contractcheck" /usr/local/lib/hitpipe/processing-contractcheck
runuser -u hp-run -- hp-check --version
runuser -u hp-run -- hp-check
runuser -u hp-config -- bash -c 'echo json > /etc/hitpipe/output.conf'
runuser -u hp-run -- hp-check
runuser -u hp-config -- bash -c 'echo text > /etc/hitpipe/output.conf'
```

Ожидается version=1.0.1 commit=2936b6f112d530785f09942279e91ef2e6b10c84 dirty=false buildmode=release. В режиме text — VALID FINANCIAL_ELIGIBILITY_ONLY, в json те же status и reason, код 0. Оператор hp-run читает настройку, владелец hp-config меняет одну строку. При несовпадении суммы, версии или результата остановить передачу, сверить источник и повторить с чистого стенда. Для произвольного синтетического файла использовать установленный /usr/local/lib/hitpipe/processing-contractcheck --fixture файл.json --format json. При превышении 1 МиБ у обычного файла ожидаются код 2, пустой stdout и FIXTURE_TOO_LARGE с ID. Подробности обновления и восстановления приведены в INSTALL.md из поставки.
