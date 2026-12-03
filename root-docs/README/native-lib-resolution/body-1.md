>>>>> lang=en
## How the native library is resolved

On first call:

1. **`KTAV_LIB_PATH`** env var, if set.
2. **User cache** — `<userCache>/ktav-php/v<version>/<asset>`, downloaded
   on a previous call.
3. **GitHub Release download** — fetched once from
   `github.com/ktav-lang/php/releases/download/v<version>/<asset>` and
   cached under (2). Requires network on first call after install.

`<userCache>` is `%LOCALAPPDATA%` on Windows, `~/Library/Caches` on
macOS, `$XDG_CACHE_HOME` or `~/.cache` on Linux.

The 0.9.0 candidate resolves the native library OFFLINE first: an explicit `KTAV_LIB_PATH` (step 1) pointing at the staged, CI-verified binary is the primary path and never touches the network; the GitHub Release download (step 3) only exists after the v0.9.0 release is published. Overrides and cached binaries are verified at load time by the AUTHORITATIVE C ABI gate: the loaded library must report ABI version 2, or a KtavException names expected vs actual (the version STRING is informational since the immutable git-core pin). The
pure PHP backend (`Ktav\PureBackend`) bypasses this entire chain —
it needs no native library, even with `ext-ffi` disabled.

>>>>> lang=ru
## Как резолвится нативная библиотека

При первом вызове:

1. **`KTAV_LIB_PATH`** env-переменная, если задана.
2. **Кэш пользователя** — `<userCache>/ktav-php/v<version>/<asset>`, скачанный
   на одном из предыдущих вызовов.
3. **Скачивание с GitHub Release** — загружается один раз с
   `github.com/ktav-lang/php/releases/download/v<version>/<asset>` и
   кладётся в кэш (2). Сеть нужна на первый вызов после установки.

`<userCache>` — это `%LOCALAPPDATA%` на Windows, `~/Library/Caches` на
macOS, `$XDG_CACHE_HOME` или `~/.cache` на Linux.

Кандидат 0.9.0 сначала резолвит нативную библиотеку OFFLINE: явный `KTAV_LIB_PATH` (шаг 1) на staged, проверенный в CI бинарник — основной путь без сети; скачивание с GitHub Release (шаг 3) появится только после публикации релиза v0.9.0. Переопределения и кэшированные бинарники проверяются при загрузке авторитетным гейтом C ABI: загруженная библиотека должна сообщать ABI-версию 2, иначе KtavException назовёт ожидаемую и фактическую (строка версии информационна с момента immutable git-core pin). Чистый
PHP-бэкенд (`Ktav\PureBackend`) обходит всю эту цепочку — ему не нужна
нативная библиотека, даже при выключенном `ext-ffi`.

>>>>> lang=zh
## 原生库的查找顺序

首次调用时：

1. **`KTAV_LIB_PATH`** 环境变量（若已设置）。
2. **用户缓存** —— `<userCache>/ktav-php/v<version>/<asset>`，在此前某次调用中
   下载。
3. **从 GitHub Release 下载** —— 一次性从
   `github.com/ktav-lang/php/releases/download/v<version>/<asset>` 获取并
   缓存到 (2)。安装后的首次调用需要网络。

`<userCache>` 在 Windows 上是 `%LOCALAPPDATA%`，macOS 上是
`~/Library/Caches`，Linux 上是 `$XDG_CACHE_HOME` 或 `~/.cache`。

候选 0.9.0 首先离线解析原生库：显式 `KTAV_LIB_PATH`（步骤 1）指向 staged 且经 CI 验证的二进制是主要路径，不访问网络；GitHub Release 下载（步骤 3）仅在 v0.9.0 发布后可用。覆盖路径与缓存的二进制在加载时由权威的 C ABI 门校验：加载的库必须报告 ABI 版本 2，否则抛出 KtavException 并指明期望与实际（自不可变 git-core pin 起版本字符串仅为信息性）。纯 PHP 后端
（`Ktav\PureBackend`）完全绕过这条链 —— 即使 `ext-ffi` 被禁用，
它也不需要原生库。

