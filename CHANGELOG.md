# Changelog

**Languages:** **English** · [Русский](docs/ru/CHANGELOG.ru.md) · [简体中文](docs/zh/CHANGELOG.zh.md)

All notable changes to the PHP binding are tracked here. Format based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/) with the pre-1.0 convention
that a MINOR bump is breaking.

This changelog tracks **binding releases**, not changes to the Ktav format
itself — for the latter see
[`ktav-lang/spec`](https://github.com/ktav-lang/spec/blob/main/CHANGELOG.md).

## Unreleased — 0.9 preparation

- Add native and standalone pure editing by textual path or literal segments: source splicing, preserved container forms, minimal readability transitions, comment protection, byte-identical no-op and semantic verification.
- Apply 0.9 source diagnostics and the pinned 412-case conformance corpus, including 72 diagnostic fixtures with raw UTF-8 byte locations and EOF opener spans.
- Native uses the immutable preparing-0.9 core and C ABI 2; pure remains independent of native binaries. Package versions are unchanged; this functionality is not published in 0.8.1.
- Release-candidate version alignment: workspace `ktav-cabi` 0.9.0 (spec-version 0.9.0), pure marker `pure-0.9.0`, native library version `0.9.0`; the immutable core pin moves to `c1d569f60b7f64fe94b5f022082a52c0bcac194e` (ABI 2). The 0.9 candidate resolves the native library OFFLINE from the staged CI-verified binary (`KTAV_LIB_PATH`); the v0.9.0 release download appears only after publication, and this candidate publishes nothing.

### Documentation

- Expand README examples for dotted and literal-key paths, mixed arrays, String/Integer identity, multiline unfolding, byte-identical no-op and BOM/CRLF/EOF preservation. Clarify 0.9 byte diagnostics, safe refusal, ABI 2 and standalone pure usage; these additions are not part of published 0.8.1.

## Unreleased

- PHP source mutation now includes insert, remove and rename in both native and standalone pure backends. Insert adds a new final Object key without overwriting; remove targets an existing Object member or Array element without pruning ancestors (later Array elements shift); rename requires an existing final Object member and an absent destination key in that Object, preserving position and value. Insert requires an existing parent Object; Array insertion is unsupported. Native uses ABI 2 and the verified Rust core pin `c1d569f60b7f64fe94b5f022082a52c0bcac194e`; package versions remain unchanged and this unreleased 0.9 functionality is not part of published 0.8.1.

### 0.8.1

#### Added

- **Pure-PHP backend** — a full parser AND writer implementation of
  Ktav 0.8.1 in pure PHP, usable in both directions as a complete
  alternative to the Rust-backed implementation. Opt in per call via
  `Ktav\PureBackend` (`loads`, `loadsStrict`, `dumps`,
  `dumpsForceStrings`, `emitCanonical`, `format`,
  `canonicalFromSource`, `version()`, `isAvailable()`); the native
  default `Ktav` facade is unchanged, there is no global backend flag
  and no silent fallback in either direction. The pure backend
  requires only `ext-json` — no FFI extension and no native binary
  download. The same `KtavException` nine-field error envelopes with
  byte-offset spans are produced on both paths.

#### Changed

- Core upgraded to the published Rust ktav **0.8.1**; the spec is
  pinned to 0.8.1 (normative corpus 0.8.1) and native assets are
  built from it.

## 0.8.0 — 2026-09-24

### Added

- **`Ktav::format(string $src): string`** — a comment-preserving
  formatter over Ktav *source text*, not a value-to-text renderer. It
  normalises the document's structural spelling to canonical form
  (§ 5.9) while keeping the trivia the canonical writer drops. Every
  comment survives verbatim; Ktav has no trailing comments (§ 3.4: a
  comment owns a whole line), so attachment is unambiguous. Blank lines
  survive as a grouping hint, but a run of two or more collapses to
  exactly one and blank padding immediately inside a bracket is
  dropped — which is what makes the transform a fixed point:
  `Ktav::format(Ktav::format($s)) === Ktav::format($s)`. Key order is
  never changed (canonical form has no sorting rule). For a document
  with no comments *and no blank lines* the result equals
  `Ktav::canonicalFromSource($src)`; the stronger condition is
  deliberate, since blank lines are no more part of the value model
  than comments are.

  ```php
  Ktav::format("## the server\nserver: {host: a, port: 80}\n");
  // ## the server
  // server: {
  //     host: a
  //     port: 80
  // }
  ```

- **`KtavException` now carries the nine structured error fields** from
  the Rust core's error envelope: `getError()`, `getReason()`,
  `getErrorLine()`, `getLineText()`, `getSpan()`, `getPath()`,
  `getBody()`, `getCanonical()`, `getSpecSection()`. Absent information
  is `null`, never a missing accessor.

  `getPath()` returns an **array of exact decoded key segments, never a
  joined string** — a key literally named `a.b` is one segment and
  cannot be confused with a two-segment path.

  ```php
  try {
      Ktav::loadsStrict("a: 1.10\n");
  } catch (KtavException $e) {
      $e->getError();        // "LossyScalar"
      $e->getBody();         // "1.10"
      $e->getCanonical();    // "1.1"
      $e->getSpecSection();  // "§3.6/§5.2"
  }
  ```

  The envelope names the two writer rejections apart:
  `"UnrepresentableAt"` when the writer can say where the offending
  node is (it also fills `getPath()`), `"Unrepresentable"` when it
  cannot. The `reason` code is identical in both, so a caller that only
  needs "the write was refused" matches on `getReason()`.

  `getErrorLine()` rather than `getLine()` because PHP's
  `Exception::getLine()` is `final`.

- **`Ktav::canonicalFromSource(string $src): string`** canonicalizes source
  directly, preserving empty Object/Array distinctions that PHP values lose.
  Unlike `emitCanonical(loads($src))`, it never round-trips through PHP values.

### Changed

- **Error messages now use the core's `message` when provided.** With
  core 0.8.0 this preserves its `Display` output verbatim; older cores
  without that field fall back to a message built from the envelope.
  `getMessage()` remains human-readable and is never the raw JSON.

- PHP-side invalid UTF-8, scalar-root and non-finite Float errors now carry
  the spec's error category or writer reason in `KtavException`.

- Minimum `ktav` core is **0.8.0**; the conformance tests are pinned to
  spec **v0.8.0**.

- **Float serialization now round-trips PHP floats reliably.** After
  ktav 0.6.4, floats are encoded through `json_encode()`'s
  round-trip-safe representation instead of PHP's precision-limited
  `(string)` conversion; integral floats retain a decimal marker.


- Migrated `crates/cabi` to a single `ktav::declare_cabi!()` invocation
  (ktav's `cabi` feature) instead of a hand-rolled C ABI shim; the
  exported symbol surface is unchanged, so the PHP API is unaffected.
  Dependency floor is **0.8.0**, and the spec submodule is pinned to
  `v0.8.0` (adds § 5.2: a decimal with a redundant leading zero parses
  as a String, not an Integer).

- The package version moves to **0.8.0**, in step with the core and the
  specification; the prebuilt-library download fallback now targets the
  `v0.8.0` release asset.

- Quoted keys (§ 5.3.3) and `\uXXXX` escapes in inline values (§ 3.7.1)
  arrived with spec 0.7.0 and remain available through the Rust core.
  The MSRV is Rust 1.71; current `[package.metadata.ktav] spec-version`
  is "0.8.0".
- Conformance suite points at `spec/versions/0.8/tests` (it silently
  kept reading the stale `0.7` corpus after the submodule was
  re-pinned to `0.8.0` — the path was hardcoded, not derived from the
  pin) and executes every fixture category the corpus ships:
  `unrepresentable/` and `parseable-unrepresentable/` (the writer must
  refuse the fixture's value / a parseable value the canonical emit
  must refuse) and the new `strict-lossy/` (`loads()` must equal the
  lax value, `loadsStrict()` must throw with the matching reason, body
  and canonical form). A guard test fails the build if an unrecognized
  category directory appears under the corpus, so a future addition
  can't repeat this silently.

### Known limitations

- **An empty Object and an empty Array are indistinguishable after
  parsing.** PHP has a single `array` type for both compounds, and an
  *empty* compound loses which one it was the moment `Ktav::loads()`
  returns it:

  ```php
  Ktav::loads("a: {}\n");  // → ["a" => []]
  Ktav::loads("a: []\n");  // → ["a" => []] — same value
  ```

  Written back, both come out as `a: []`. At the document root the
  ambiguity resolves the other way: an empty PHP array is emitted as
  an empty Object (`Ktav::dumps([])` → `{}`), so a top-level `[]`
  document reads back and re-renders as `{}`. A configuration storing
  `a: {}` and expecting `a: {}` back will observe `a: []`.

  Non-empty compounds are unaffected — object vs array shape is
  recoverable from key form. Fixing this requires representing
  objects differently from lists on the PHP side (for example
  decoding to `stdClass`), which is a breaking public-API change.
  The conformance suite keeps the six affected fixtures as named,
  skipped specs rather than silently relaxing their assertions.

## 0.6.4 — 2026-08-23

### Added

- **`Ktav::loadsStrict(string $src): mixed`** — exposes strict numeric
  parsing through PHP FFI and the `ktav_loads_strict` C ABI symbol.

### Changed

- Tracks `ktav 0.6.4` and spec 0.6.4, including the normative float
  canonicalisation boundary and the `notation_boundaries` fixture.
- Native-library resolution now targets the exact `v0.6.4` release asset.

## [0.6.1] — 2026-06-05

- Docs: rewrite all README examples to spec 0.6 syntax (bare numbers instead of removed `:i`/`:f` markers; `##` comments instead of `#`).

## [0.6.0] — 2026-06-01

Sync to Ktav 0.6.0 — keys now support escaping.

### Added

- Keys process the full §3.7 escape set, with two new escapes:
  - `\.` → `.` (literal dot — does **not** split a dotted path)
  - `\:` → `:` (literal colon — does **not** act as the key/value separator)
- Examples: `a\.b: v` → `{"a.b": "v"}`, `a\:b: v` → `{"a:b": "v"}`,
  `x.y\.z: v` → `{"x": {"y.z": "v"}}`.

### Breaking

- A literal backslash inside a key now requires `\\` (previously `\` in a
  key was a plain byte). Rare in practice; per pre-1.0 SemVer this is a
  MINOR bump.

### Changed

- Tracks ktav-rust 0.6.0 / Ktav spec 0.6.0. Binding source unchanged —
  the escape change is internal to the Rust core and transparent across
  the FFI boundary.

---

## [0.5.0] — 2026-05-28

Implements Ktav spec 0.5.0. Tracks ktav-rust 0.5.0.

### Breaking

- Typed markers `:i` / `:f` removed. Numbers, booleans, and `null` are
  inferred from the lexical form (spec §§ 3.6, 5.2). Write `port: 8080`
  for Integer, `port:: 8080` to keep a String.
- Comments now use `##` (own line). A single `#` byte is content, not a
  comment.
- Bare integers and floats no longer parse as String — `port: 8080`
  yields integer `8080`, not string `"8080"`.
- Key segments are trimmed of leading/trailing whitespace.

### Added

- **Inline compounds** `{k: v, …}` / `[i, …]` (spec § 5.8).
- **Eight escape sequences** in inline scalars: `\\`, `\,`, `\}`, `\]`,
  `\{`, `\[`, `\n`, `\r` (spec § 3.7).
- **`Ktav::emitCanonical($value)`** — render to the deterministic
  canonical Ktav form (spec § 7), via the new `ktav_emit_canonical`
  C ABI export.

### Changed

- License: MIT → MIT OR Apache-2.0 (`LICENSE-MIT` + `LICENSE-APACHE`).
- Spec submodule: v0.5.0.
- ktav-rust dependency: 0.5.0.
- Conformance tests now run against `spec/versions/0.5/tests/`.

---

## [0.3.1] — 2026-05-10

### Added

- **Top-level Array support (spec § 5.0.1).** A document whose first
  content line has an array-item shape (bare scalar, `:: text`,
  `:i 42`, `:f 3.14`, lone `{` / `[`, or a multi-line opener `(` /
  `((`) now parses as a sequential PHP list. Previously a bare-scalar
  first line errored as `MissingSeparator`. Empty / comments-only
  documents still default to an empty associative array (preserves
  0.3.0 behaviour).
- **`Ktav::dumps()` accepts top-level Arrays.** Sequential PHP arrays
  at the root now render as bare item-per-line (no surrounding
  `[...]` brackets). Previously `dumps([1,2,3])` threw — now it
  succeeds. Bare scalars at the root are still rejected.
- **`Ktav::dumpsForceStrings($value)`** — render any value with
  every scalar coerced to a String: typed integers, typed floats,
  booleans, and null are flattened to their textual form
  (`42`, `3.14`, `true`, `null`) and emitted via the raw-marker
  `::` so the output round-trips back through the parser as the
  same string scalars. Compounds preserve their structure; only
  leaf scalars are coerced. Useful for "everything is a string"
  dumps for downstream consumers that don't understand the
  `:i` / `:f` typed markers.

### Changed

- **Picked up `ktav 0.3.1`** — the upstream Rust crate now
  implements top-level Array detection and exposes
  `ktav::to_string_force_strings`, both surfaced through the cabi
  layer (`ktav_dumps_force_strings`, plus root-Array acceptance in
  `ktav_dumps`). See the
  [`ktav` crate CHANGELOG](https://github.com/ktav-lang/rust/blob/main/CHANGELOG.md#031--2026-05-10).

### Compatibility

Strictly additive. Every 0.3.0-valid document stays valid and
produces the same value. Every 0.3.0-valid `dumps` call returns
the same text. Only inputs 0.3.0 rejected as `MissingSeparator`
now succeed (as top-level Arrays), and only `dumps([1,2,3])`-style
calls that previously threw now succeed.

### Spec

- spec submodule synced to **0.1.1** (commit `7256816`) — top-level
  Array detection in § 5.0.1, anchored first-line invalid fixtures,
  clarified pair-shape-inside-Array behaviour.


## 0.3.0 — 2026-05-08

### Changed (breaking)

- **Picked up `ktav 0.3.0`** — the upstream Rust crate now rejects
  `key: (value)` and `key: ((value))` with
  `ErrorKind::InlineNonEmptyCompound { body: "paren-string" }`.
  These shapes were previously accepted as plain string scalars
  but are visually indistinguishable from multi-line openers. Use
  the raw-marker form `key:: (value)` to encode such literals;
  the ktav-lsp formatter auto-rewrites the legacy form on save.
  See the
  [`ktav` crate CHANGELOG](https://github.com/ktav-lang/rust/blob/main/CHANGELOG.md#030--2026-05-08).

### Fixed

- `LIB_VERSION` now tracks the binding's release tag, so the
  runtime downloads the matching `ktav_cabi-*` asset from
  `https://github.com/ktav-lang/php/releases/download/v0.3.0/`.
  Previously this constant was pinned at `0.1.1` even on `0.2.0`,
  so the loader fetched the older cabi build.

### Spec

- spec submodule synced (paren-string handling tightened —
  new invalid fixtures `inline_paren_string_single` /
  `inline_paren_string_double`; `partial_parens` valid fixture
  trimmed of newly-illegal forms).


## 0.2.0 — 2026-05-07

### Changed (breaking)

- **Picked up `ktav 0.2.0`** — multi-line strings now serialize in the
  indented stripped `( ... )` form by default. `:f 42` accepts integer
  literals (parsed as `42.0`). See the
  [`ktav` crate CHANGELOG](https://github.com/ktav-lang/rust/blob/main/CHANGELOG.md#020--2026-05-07).

  Code comparing serialized output byte-for-byte to a baked-in
  `((...))` literal must be updated. Round-trip is unchanged.

### Spec

- spec submodule synced (typed_float_integer_body fixture; oracle 42.0).


## 0.1.2 — 2026-05-03

### Changed

- **Picked up `ktav 0.1.5`** — the upstream Rust crate now exposes
  `Error::Structured(ErrorKind)` with byte-offset spans, retroactive
  `#[non_exhaustive]` on the error enums, and a public `ktav::thin`
  event-based parser. The PHP binding's user-visible behaviour is
  unchanged: `KtavException` carries the same human-readable message
  (Display strings for the seven canonical categories are byte-
  identical to ktav 0.1.4 — verified by ktav's own pinning tests).
  Mapping `ktav::ErrorKind` to a structured PHP exception hierarchy
  (`KtavMissingSeparatorSpaceException`, `KtavDuplicateKeyException`,
  etc.) is separate follow-up work tracked in the workspace's
  [`STRUCTURED_ERRORS.md`](https://github.com/ktav-lang/.github/blob/main/STRUCTURED_ERRORS.md).

Packagist: `ktav-lang/ktav` ^0.1.2.

## 0.1.1 — 2026-04-26

### Changed

- **Picked up `ktav 0.1.4`** — the upstream Rust crate's untyped
  `parse() → Value` path (which is what `cabi` uses) is now ~30%
  faster on small documents and ~13% faster on large ones, just from
  a one-line `Frame::Object` capacity tweak (4 → 8). Every `Ktav::loads`
  call benefits transparently.
- **`Ktav::dumps([])` now renders an empty document** instead of
  throwing. Previously the list/object disambiguation rejected the
  empty array as ambiguous, which diverged from cabi's accept-empty-
  object semantics.
- **`NativeLoader::download` flushes + fsyncs** the temp file before
  rename so a crash mid-rename can't surface as a truncated cached
  library.
- **`fopen` failure now hints at `allow_url_fopen=Off`** in php.ini
  — the most common first-run grief on locked-down installs.
- **Dropped redundant `typedef`s** from `NativeLib::CDEF` (PHP-FFI
  knows `uint8_t` / `size_t` natively, and the `size_t` typedef was
  wrong on 32-bit platforms).
- Tests migrated from PHPUnit to **[Kahlan](https://kahlan.github.io/docs/)**
  (BDD-style `describe`/`it` specs). `composer require-dev` now
  pulls `kahlan/kahlan` instead of `phpunit/phpunit`; `composer test`
  (or `vendor/bin/kahlan`) replaces `vendor/bin/phpunit`. Same
  coverage — smoke specs + the full `valid/` + `invalid/` Ktav 0.1
  conformance suite from the spec submodule.

## 0.1.0 — first public release

First release. Targets **Ktav format 0.1**.

### Coordinates

Artifact group/name: `io.github.ktav-lang:ktav`. Maven Central
publication is planned; for now JARs ship as GitHub Release assets.

### Public API

- `Ktav.loads(String) -> Value` — parse a Ktav document.
- `Ktav.dumps(Value) -> String` — render a `array` as Ktav text.
- `Ktav.nativeVersion() -> String` — version of the loaded `ktav_cabi`.
- `KtavException` — parse / render error with the native-side message.
- `array` — associative array with seven variants (`Null`, `Bool`, `Int`,
  `Flt`, `Str`, `Arr`, `Obj`), mirroring the Rust crate's `array` enum.

### Architecture

- **Native core** — the reference Rust `ktav` crate, wrapped with a tiny
  `extern "C"` C ABI (`crates/cabi`) and distributed as a prebuilt
  `.so` / `.dylib` / `.dll`.
- **Java loader** — FFI (no JNI compilation on the consumer side):
  the library is resolved at first call from `$KTAV_LIB_PATH` or
  downloaded once into the user cache from the matching GitHub Release
  asset.
- **Wire format** — JSON between Rust and Java, with `{"$i":"..."}` /
  `{"$f":"..."}` tagged wrappers for lossless typed-integer / typed-float
  round-trips and arbitrary-precision integers (`BigInteger`).

### Type mapping

| Ktav             | `array` variant                                         |
| ---------------- | ------------------------------------------------------- |
| `null`           | `Value.Null.NULL`                                       |
| `true` / `false` | `Value.Bool`                                            |
| `:i <digits>`    | `Value.Int` (text form — arbitrary precision)           |
| `:f <number>`    | `Value.Flt` (text form — exact round-trip)              |
| bare scalar      | `Value.Str`                                             |
| `[ ... ]`        | `Value.Arr` (`List<Value>`)                             |
| `{ ... }`        | `Value.Obj` (`LinkedHashMap<String, Value>`)            |

### Platforms

Prebuilt native binaries ship for:

- `linux/amd64`, `linux/arm64` (glibc)
- `darwin/amd64`, `darwin/arm64`
- `windows/amd64`, `windows/arm64`

Alpine (musl) is planned for a follow-up.

### Test coverage

Runs the full Ktav 0.1 conformance suite (all `valid/` and `invalid/`
fixtures) on JDK 17 / 21 across Linux / macOS / Windows.

### Credits

Built on top of the reference `ktav` Rust crate. Dynamic loading via
[FFI](https://github.com/java-native-access/jna). JSON streaming via
[Jackson](https://github.com/FasterXML/jackson-core).
