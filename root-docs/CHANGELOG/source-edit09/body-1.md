>>>>> lang=en
## Unreleased — 0.9 preparation

- Add native and standalone pure editing by textual path or literal segments: source splicing, preserved container forms, minimal readability transitions, comment protection, byte-identical no-op and semantic verification.
- Apply 0.9 source diagnostics and the pinned 412-case conformance corpus, including 72 diagnostic fixtures with raw UTF-8 byte locations and EOF opener spans.
- Native uses the immutable preparing-0.9 core and C ABI 2; pure remains independent of native binaries. Package versions are unchanged; this functionality is not published in 0.8.1.
- Release-candidate version alignment: workspace `ktav-cabi` 0.9.0 (spec-version 0.9.0), pure marker `pure-0.9.0`, native library version `0.9.0`; the immutable core pin moves to `c1d569f60b7f64fe94b5f022082a52c0bcac194e` (ABI 2). The 0.9 candidate resolves the native library OFFLINE from the staged CI-verified binary (`KTAV_LIB_PATH`); the v0.9.0 release download appears only after publication, and this candidate publishes nothing.

### Documentation

- Expand README examples for dotted and literal-key paths, mixed arrays, String/Integer identity, multiline unfolding, byte-identical no-op and BOM/CRLF/EOF preservation. Clarify 0.9 byte diagnostics, safe refusal, ABI 2 and standalone pure usage; these additions are not part of published 0.8.1.

>>>>> lang=ru
## Ещё не выпущено — подготовка 0.9

- Добавлено редактирование по текстовому пути или буквальным сегментам в native- и самостоятельном pure-backend: source splice, сохранение форм контейнеров, минимальные переходы читаемости, защита комментариев, byte-identical no-op и семантическая проверка.
- Применена диагностика исходника 0.9 и закреплён corpus из 412 фикстур, включая 72 диагностические фикстуры с позициями сырых байтов UTF-8 и EOF spans от opener.
- Native использует immutable ядро подготовки 0.9 и C ABI 2; pure не требует native-бинарников. Версии пакетов не менялись; функционал не опубликован в 0.8.1.
- Согласование версий release-кандидата: workspace `ktav-cabi` 0.9.0 (spec-version 0.9.0), маркер pure `pure-0.9.0`, версия native-библиотеки `0.9.0`; immutable pin ядра перенесён на `c1d569f60b7f64fe94b5f022082a52c0bcac194e` (ABI 2). Кандидат 0.9 резолвит native-библиотеку OFFLINE из staged, проверенного в CI бинарника (`KTAV_LIB_PATH`); скачивание релиза v0.9.0 появится только после публикации, и этот кандидат ничего не публикует.

### Документация

- Дополнены примеры README: dotted-пути и буквальные ключи, смешанные массивы, различие String/Integer, раскрытие многострочной замены, побайтовый no-op и сохранение BOM/CRLF/EOF. Уточнены байтовая диагностика 0.9, безопасные отказы, ABI 2 и самостоятельный pure-бэкенд; дополнения не относятся к опубликованному 0.8.1.

>>>>> lang=zh
## 尚未发布 — 0.9 准备版本

- 新增原生及独立纯实现的路径编辑，支持点分文本或字面路径段：源文本拼接、保留容器形式、最小可读性展开、注释保护、逐字节 no-op 及语义验证。
- 应用 0.9 源诊断及固定的 412 个一致性 fixture，包括 72 个诊断 fixture，检查原始 UTF-8 字节位置及从起始标记到 EOF 的区间。
- 原生后端使用不可变的 0.9 准备核心及 C ABI 2；纯实现不需要原生二进制。包版本不变，这些功能尚未包含在已发布的 0.8.1 中。
- 候选版本对齐：workspace `ktav-cabi` 0.9.0（spec-version 0.9.0）、pure 标记 `pure-0.9.0`、原生库版本 `0.9.0`；不可变核心 pin 更新为 `c1d569f60b7f64fe94b5f022082a52c0bcac194e`（ABI 2）。0.9 候选通过 staged 且经 CI 验证的二进制（`KTAV_LIB_PATH`）离线解析原生库；v0.9.0 发布下载仅在发布后可用，本候选不发布任何包。

### 文档

- 扩展 README 示例：点分路径与字面键、混合数组、String/Integer 区别、多行展开、逐字节 no-op 及 BOM/CRLF/EOF 保留。明确 0.9 字节诊断、安全拒绝、ABI 2 和独立纯实现用法；这些新增功能不属于已发布的 0.8.1。

