>>>>> lang=en
## Release flow

Tag `v<X.Y.Z>` on `main`. A release tag is accepted only when it is an exact stable `vMAJOR.MINOR.PATCH` tag matching `NativeLib::LIB_VERSION`, points to a commit contained in `main`, and that exact commit has a successful completed push run of the PHP CI workflow. The release workflow builds the `ktav_cabi` cdylib for six targets (`linux` amd64/arm64, `darwin` amd64/arm64, `windows` amd64/arm64), creates a Composer ZIP from the same clean source commit, and checks every ZIP member against that commit's Git tree. A copied ZIP is installed in isolated Composer projects: pure mode runs without FFI or a native file; native mode uses a prepared, source-bound library. Both installations must resolve to copied package files, never a checkout symlink or fallback.

Before publication, the release job requires all six exact native asset names and their notice sidecars to be present and source-verified, plus the attested Composer ZIP. A manual workflow dispatch with a verified main commit runs the same producer, consumer and artifact-completeness gates as a non-publishing rehearsal; it does not create a GitHub Release or publish a Composer package. Successful CI and rehearsal do not themselves publish artifacts.

These checks are repository-implementable and apply only when the revised workflow files are the ones selected for that tag: a repository pull request cannot retroactively change which workflow an existing or historical tag already ran, and tag protection, required approvals and environment rules are GitHub repository/organization administration settings that are not changed here.

The native assets use the exact names `NativeLoader` constructs (`libktav_cabi-linux-amd64.so`, `libktav_cabi-linux-arm64.so`, `libktav_cabi-darwin-amd64.dylib`, `libktav_cabi-darwin-arm64.dylib`, `ktav_cabi-windows-amd64.dll`, `ktav_cabi-windows-arm64.dll`). `NativeLib::LIB_VERSION` in `src/NativeLib.php` must match the release tag — change it in the same commit as the release.

>>>>> lang=ru
## Процесс релиза

Создавайте тег `v<X.Y.Z>` на `main`. Релизный тег принимается только в точном стабильном формате `vMAJOR.MINOR.PATCH`, совпадает с `NativeLib::LIB_VERSION`, указывает на коммит, входящий в `main`, и имеет успешный завершённый запуск PHP CI для этого точного коммита от события `push`. Release-workflow собирает `ktav_cabi` для шести целей (`linux` amd64/arm64, `darwin` amd64/arm64, `windows` amd64/arm64), создаёт Composer ZIP из того же чистого коммита и сверяет каждый файл ZIP с Git-деревом этого коммита. Копия ZIP устанавливается в изолированные Composer-проекты: pure-режим запускается без FFI и нативного файла, native-режим использует подготовленную библиотеку с проверенным источником. В обоих случаях должны загружаться копии файлов пакета, без символьной ссылки на checkout и без отката к нему.

Перед публикацией workflow требует все шесть точных имён native-ассетов и проверенные sidecar-файлы уведомлений об авторских правах, а также аттестованный Composer ZIP. Ручной запуск workflow с проверенным коммитом из `main` выполняет те же сборку, проверки потребителя и полноты артефактов как репетицию без публикации; GitHub Release не создаётся и пакет Composer не публикуется. Успешные CI и репетиция сами по себе ничего не публикуют.

Эти проверки реализуются на уровне репозитория и применяются только тогда, когда для тега выбраны именно пересмотренные файлы workflow: pull request в репозитории не может задним числом изменить то, какой workflow уже был запущен для существующего или исторического тега, а защита тегов, обязательные одобрения и настройки окружений — это административные настройки репозитория или организации GitHub, которые здесь не меняются.

Native-ассеты используют точные имена, которые формирует `NativeLoader` (`libktav_cabi-linux-amd64.so`, `libktav_cabi-linux-arm64.so`, `libktav_cabi-darwin-amd64.dylib`, `libktav_cabi-darwin-arm64.dylib`, `ktav_cabi-windows-amd64.dll`, `ktav_cabi-windows-arm64.dll`). `NativeLib::LIB_VERSION` в `src/NativeLib.php` должен совпадать с тегом — меняйте его в том же коммите, что и релиз.

>>>>> lang=zh
## 发布流程

在 `main` 上创建 `v<X.Y.Z>` tag。只有精确稳定的 `vMAJOR.MINOR.PATCH` tag 才会被接受；tag 必须与 `NativeLib::LIB_VERSION` 一致、指向包含在 `main` 中的提交，并且该精确提交必须有成功完成的 PHP CI `push` 工作流运行。Release workflow 会为六个目标（`linux` amd64/arm64、`darwin` amd64/arm64、`windows` amd64/arm64）构建 `ktav_cabi`，从同一干净提交生成 Composer ZIP，并逐项核对 ZIP 内容与该提交的 Git 树。ZIP 副本会安装到隔离的 Composer 项目：pure 模式在没有 FFI 和原生文件时运行；native 模式使用已准备且来源绑定的库。两种安装都必须从复制的包文件加载，不能使用 checkout 符号链接或回退到 checkout。

发布前，工作流要求六个准确命名的 native 资产及其经过来源验证的 notice sidecar 全部齐备，并要求存在已证明的 Composer ZIP。手动调度工作流并提供经过验证的 `main` 提交时，会执行相同的生产者、消费者和工件完整性检查，作为不发布的预演；它不会创建 GitHub Release，也不会发布 Composer 包。CI 或预演成功本身都不会发布工件。

这些检查在仓库层面实现，并且仅当该 tag 实际选用的正是修订后的 workflow 文件时才生效：仓库中的 pull request 无法追溯更改某个已有或历史 tag 已经运行过的 workflow；而 tag 保护、必须的审批以及环境规则属于 GitHub 仓库或组织的行政管理设置，此处不作更改。

Native 资产使用 `NativeLoader` 为平台构造的准确名称（`libktav_cabi-linux-amd64.so`、`libktav_cabi-linux-arm64.so`、`libktav_cabi-darwin-amd64.dylib`、`libktav_cabi-darwin-arm64.dylib`、`ktav_cabi-windows-amd64.dll`、`ktav_cabi-windows-arm64.dll`）。`src/NativeLib.php` 中的 `NativeLib::LIB_VERSION` 必须与发布 tag 一致——请在同一提交中修改。

