'use strict';

// Unit tests for the pure release-validation helpers used by the
// Release workflow's trusted dispatch publication path
// (scripts/release_source_validation.cjs). These tests exercise the
// EXACT production validator with synthetic inputs — no network,
// filesystem, Git or GitHub API access. Run with: node --test
// ci/test_release_source_validation.cjs

const test = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');

const validator = require(path.join(__dirname, '..', 'scripts', 'release_source_validation.cjs'));

const SHA = 'a'.repeat(40);

test('normalizeSourceRef accepts an exact 40-hex SHA and rejects every other shape', () => {
  assert.equal(validator.normalizeSourceRef(SHA), SHA);
  assert.equal(validator.normalizeSourceRef('f'.repeat(40)), 'f'.repeat(40));
  for (const bad of [
    '',
    'main',
    'v1.2.3',
    'a'.repeat(39),
    'a'.repeat(41),
    'A'.repeat(40), // uppercase is not a canonical SHA
    'g'.repeat(40), // non-hex
    '  ' + 'a'.repeat(38),
    null,
    undefined,
    42,
  ]) {
    assert.throws(() => validator.normalizeSourceRef(bad), /exact 40-hex commit SHA/, String(bad));
  }
});

test('requireStableVersion accepts three-part versions and rejects others', () => {
  assert.equal(validator.requireStableVersion('0.9.0'), '0.9.0');
  assert.equal(validator.requireStableVersion('10.20.30'), '10.20.30');
  for (const bad of ['', '0.9', '0.9.0-rc1', 'v0.9.0', '01.2.3', null, undefined]) {
    assert.throws(() => validator.requireStableVersion(bad), /stable three-part version/, String(bad));
  }
});

// Negative CI scenario: an INVALID TAG input must be refused before any
// publication can happen.
test('validateReleaseTag refuses invalid tag inputs', () => {
  const version = '0.9.0';
  for (const bad of [
    '',
    'main',
    'release',
    '1.2.3', // missing v prefix
    'v1', // not three parts
    'v1.2', // not three parts
    'v1.2.3.4',
    'v01.2.3', // leading zero
    'v1.02.3', // leading zero
    'v1.2.3-rc1', // pre-release suffix
    'V1.2.3', // wrong case
    'v1.2.x',
    'v1.2.3 ',
    'prefix-v1.2.3', // valid version embedded in garbage prefix
    'xv0.9.0', // no ^ anchor would accept this
    null,
    undefined,
  ]) {
    assert.throws(() => validator.validateReleaseTag(bad, version), /refusing non-release tag/, String(bad));
  }
});

// Negative CI scenario: a tag that is syntactically valid but does not
// match NativeLib::LIB_VERSION at the selected commit must be refused.
test('validateReleaseTag refuses a valid-shaped tag that mismatches the source version', () => {
  assert.throws(
    () => validator.validateReleaseTag('v1.2.3', '0.9.0'),
    /tag v1\.2\.3 does not match NativeLib version 0\.9\.0/,
  );
});

test('validateReleaseTag accepts only the exact vMAJOR.MINOR.PATCH tag for the version', () => {
  assert.equal(validator.validateReleaseTag('v0.9.0', '0.9.0'), 'v0.9.0');
  assert.equal(validator.validateReleaseTag('v10.20.30', '10.20.30'), 'v10.20.30');
});

// Negative CI scenario: an UNVERIFIED SHA — no completed successful
// push run of ci.yml for that exact commit — must never pass.
test('requireVerifiedRun refuses every unverified CI history', () => {
  const run = (overrides = {}) => ({
    head_sha: SHA,
    event: 'push',
    head_branch: 'main',
    status: 'completed',
    conclusion: 'success',
    ...overrides,
  });
  const histories = [
    [], // no runs at all
    [run({ head_sha: 'b'.repeat(40) })], // different commit
    [run({ event: 'pull_request' })], // PR run, not a main push run
    [run({ head_branch: 'feature' })], // not bound to main
    [run({ status: 'in_progress', conclusion: null })], // still running
    [run({ status: 'queued', conclusion: null })],
    [run({ status: 'completed', conclusion: 'failure' })],
    [run({ status: 'completed', conclusion: 'cancelled' })],
    [run({ status: 'completed', conclusion: 'timed_out' })],
    [run({ status: 'completed', conclusion: 'action_required' })],
    'not-an-array',
    null,
  ];
  for (const runs of histories) {
    assert.throws(
      () => validator.requireVerifiedRun(runs, SHA),
      /no successful completed push run of ci\.yml/,
      JSON.stringify(runs),
    );
  }
});

test('requireVerifiedRun accepts an exact successful completed main push run', () => {
  const runs = [
    { head_sha: 'b'.repeat(40), event: 'push', head_branch: 'main', status: 'completed', conclusion: 'failure' },
    { head_sha: SHA, event: 'pull_request', head_branch: null, status: 'completed', conclusion: 'success' },
    { head_sha: SHA, event: 'push', head_branch: 'main', status: 'completed', conclusion: 'success' },
  ];
  assert.equal(validator.requireVerifiedRun(runs, SHA), true);
});

// Negative CI scenario: an arbitrary-branch workflow_dispatch must be
// refused — publication is only reachable from an exact dispatch on
// refs/heads/main.
test('requireTrustedDispatchRef refuses every ref that is not exactly refs/heads/main', () => {
  assert.equal(validator.TRUSTED_DISPATCH_REF, 'refs/heads/main');
  for (const bad of [
    '',
    'main',
    'refs/heads/develop',
    'refs/heads/release',
    'refs/heads/mainx',
    ' refs/heads/main',
    'refs/heads/main ',
    'refs/tags/v1.2.3',
    'refs/heads/feature/evil',
    'refs/heads/MAIN', // case-sensitive exact match only
    null,
    undefined,
    42,
  ]) {
    assert.throws(
      () => validator.requireTrustedDispatchRef(bad),
      /refusing dispatch from untrusted ref/,
      String(bad),
    );
  }
});

// Positive CI scenario: only the exact trusted dispatch ref passes.
test('requireTrustedDispatchRef accepts exactly refs/heads/main', () => {
  assert.equal(validator.requireTrustedDispatchRef('refs/heads/main'), 'refs/heads/main');
});

// Publication decision: tag and publication authorization are
// INDEPENDENT inputs; the default is dry-run.
test('requirePublishTagPair accepts dry-run and authorized publication decisions', () => {
  // Dry-run by default: publish=false rehearses with or without a tag.
  assert.equal(validator.requirePublishTagPair(false, ''), true);
  assert.equal(validator.requirePublishTagPair(false, 'v0.9.0'), true);
  // Explicit publication authorization with a validated tag passes.
  assert.equal(validator.requirePublishTagPair(true, 'v0.9.0'), true);
});

test('requirePublishTagPair refuses publish=true without a release tag', () => {
  for (const bad of ['', '   ', null, undefined, 42]) {
    assert.throws(
      () => validator.requirePublishTagPair(true, bad),
      /publish=true requires a nonempty release-tag/,
      String(bad),
    );
  }
});

test('requirePublishTagPair refuses a non-boolean publish decision', () => {
  for (const bad of [null, undefined, 0, 1, 'true', 'false']) {
    assert.throws(
      () => validator.requirePublishTagPair(bad, 'v0.9.0'),
      /publish must be an explicit boolean input/,
      String(bad),
    );
  }
});

// ONE immutable orchestration decision: exact actual input forms are
// exercised (GitHub may deliver boolean-typed inputs as booleans OR as
// strings), the publish decision is normalized exactly once, and the
// tag is carried through VERBATIM — never trim-normalized — so a
// padded or otherwise non-exact tag stays invalid.
test('resolveDispatchDecision accepts the actual boolean and string publish input forms', () => {
  // Boolean input form.
  assert.deepEqual(validator.resolveDispatchDecision(false, ''), { publish: false, releaseTag: '' });
  assert.deepEqual(validator.resolveDispatchDecision(false, 'v0.9.0'), { publish: false, releaseTag: 'v0.9.0' });
  assert.deepEqual(validator.resolveDispatchDecision(true, 'v0.9.0'), { publish: true, releaseTag: 'v0.9.0' });
  // String input form (github.event.inputs delivers booleans as strings).
  assert.deepEqual(validator.resolveDispatchDecision('true', 'v0.9.0'), { publish: true, releaseTag: 'v0.9.0' });
  assert.deepEqual(validator.resolveDispatchDecision('false', 'v0.9.0'), { publish: false, releaseTag: 'v0.9.0' });
  // Any other representation is a dry-run.
  assert.equal(validator.resolveDispatchDecision(undefined, 'v0.9.0').publish, false);
  assert.equal(validator.resolveDispatchDecision('TRUE', 'v0.9.0').publish, false);
  assert.equal(validator.resolveDispatchDecision(1, 'v0.9.0').publish, false);
  // The decision object is frozen: one immutable decision downstream.
  const decision = validator.resolveDispatchDecision(true, 'v0.9.0');
  assert.equal(Object.isFrozen(decision), true);
});

test('resolveDispatchDecision refuses publish=true with a missing or blank tag', () => {
  for (const bad of ['', '   ', null, undefined]) {
    assert.throws(
      () => validator.resolveDispatchDecision(true, bad),
      /publish=true requires a nonempty release-tag/,
      String(bad),
    );
  }
});

// The release-tag input is NEVER trim-normalized: a whitespace-padded
// tag must survive the decision verbatim and stay invalid downstream.
test('resolveDispatchDecision carries a padded tag verbatim instead of silently coercing it', () => {
  const decision = validator.resolveDispatchDecision(false, ' v0.9.0 ');
  assert.equal(decision.releaseTag, ' v0.9.0 ');
  // The verbatim padded tag is then refused by the tag validators —
  // publish=true with a padded tag fails validation before any build.
  assert.throws(() => validator.validateReleaseTag(decision.releaseTag, '0.9.0'), /refusing non-release tag/);
  assert.throws(() => validator.releaseTagRef(decision.releaseTag), /refusing non-release tag/);
  // A non-string tag input cannot smuggle a decision through either.
  for (const bad of [null, undefined, 42, { tag: 'v0.9.0' }]) {
    assert.throws(
      () => validator.resolveDispatchDecision(true, bad),
      /publish=true requires a nonempty release-tag/,
      String(bad),
    );
  }
});

test('requireStableVersion rejects leading-zero version components consistently with the exact stable tag policy', () => {
  assert.equal(validator.STABLE_VERSION_RE.test('0.9.0'), true);
  assert.equal(validator.STABLE_VERSION_RE.test('10.20.30'), true);
  // Exact same component grammar as RELEASE_TAG_RE: (0|[1-9][0-9]*).
  for (const bad of ['01.2.3', '1.02.3', '1.2.03', '00.2.3', '1.2.3a', '1.2.3\n']) {
    assert.equal(validator.STABLE_VERSION_RE.test(bad), false, bad);
    assert.throws(() => validator.requireStableVersion(bad), /stable three-part version/, bad);
  }
});

// Mutable-tag TOCTOU defense: tags must be queried through the explicit
// refs/tags/<tag> ref, never a bare short name.
test('releaseTagRef returns the exact refs/tags/<tag> ref for valid tags only', () => {
  assert.equal(validator.releaseTagRef('v0.9.0'), 'refs/tags/v0.9.0');
  assert.equal(validator.releaseTagRef('v10.20.30'), 'refs/tags/v10.20.30');
  for (const bad of ['', 'main', '1.2.3', 'v1.2.3-rc1', 'v1.2.3\n', 'refs/tags/v1.2.3', null, undefined]) {
    assert.throws(() => validator.releaseTagRef(bad), /refusing non-release tag/, String(bad));
  }
});

// Pre-publication recheck: a tag that moved after validation must fail
// closed before the publisher runs.
test('requireTagResolvesTo accepts only the exact validated source commit', () => {
  assert.equal(validator.requireTagResolvesTo('v0.9.0', SHA, SHA), true);
  for (const moved of ['b'.repeat(40), null, undefined]) {
    assert.throws(
      () => validator.requireTagResolvesTo('v0.9.0', SHA, moved),
      /moved after validation/,
      String(moved),
    );
  }
});
