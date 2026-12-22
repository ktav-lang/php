>>>>> lang=en
## 0.9.0 — 2026-12-15

- Add native and standalone pure editing by textual path or literal segments: source splicing, preserved container forms, minimal readability transitions, comment protection, byte-identical no-op and semantic verification.
- Apply 0.9 source diagnostics and the pinned 412-case conformance corpus, including 72 diagnostic fixtures with raw UTF-8 byte locations and EOF opener spans.
- Native uses the 0.9 core and C ABI 2; pure remains independent of native binaries.
- Version alignment: workspace `ktav-cabi` 0.9.0 (spec-version 0.9.0), pure marker `pure-0.9.0`, native library version `0.9.0`; the immutable core pin moves to `ktav = "0.9.*" (crates.io)` (ABI 2).

### Documentation

- Expand README examples for dotted and literal-key paths, mixed arrays, String/Integer identity, multiline unfolding, byte-identical no-op and BOM/CRLF/EOF preservation. Clarify 0.9 byte diagnostics, safe refusal, ABI 2 and standalone pure usage.

>>>>> lang=ru
## 0.9.0 — 2026-12-15

- Добавлено редактирование по текстовому пути или буквальным сегментам в native- и самостоятельном pure-backend: source splice, сохранение форм контейнеров, минимальные переходы читаемости, защита комментариев, byte-identical no-op и семантическая проверка.
- Применена диагностика исходника 0.9 и закреплён corpus из 412 фикстур, включая 72 диагностические фикстуры с позициями сырых байтов UTF-8 и EOF spans от opener.
- Native использует ядро 0.9 и C ABI 2; pure не требует native-бинарников.
- Согласование версий: workspace `ktav-cabi` 0.9.0 (spec-version 0.9.0), маркер pure `pure-0.9.0`, версия native-библиотеки `0.9.0`; immutable pin ядра перенесён на `ktav = "0.9.*" (crates.io)` (ABI 2).

### Документация

- Дополнены примеры README: dotted-пути и буквальные ключи, смешанные массивы, различие String/Integer, раскрытие многострочной замены, побайтовый no-op и сохранение BOM/CRLF/EOF. Уточнены байтовая диагностика 0.9, безопасные отказы, ABI 2 и самостоятельный pure-бэкенд.

>>>>> lang=zh
## 0.9.0 — 2026-12-15

- 新增原生及独立纯实现的路径编辑，支持点分文本或字面路径段：源文本拼接、保留容器形式、最小可读性展开、注释保护、逐字节 no-op 及语义验证。
- 应用 0.9 源诊断及固定的 412 个一致性 fixture，包括 72 个诊断 fixture，检查原始 UTF-8 字节位置及从起始标记到 EOF 的区间。
- 原生后端使用0.9 核心及 C ABI 2；纯实现不需要原生二进制。
- 版本对齐：workspace `ktav-cabi` 0.9.0（spec-version 0.9.0）、pure 标记 `pure-0.9.0`、原生库版本 `0.9.0`；不可变核心 pin 更新为 `ktav = "0.9.*" (crates.io)`（ABI 2）。

### 文档

- 扩展 README 示例：点分路径与字面键、混合数组、String/Integer 区别、多行展开、逐字节 no-op 及 BOM/CRLF/EOF 保留。明确 0.9 字节诊断、安全拒绝、ABI 2 和独立纯实现用法。

