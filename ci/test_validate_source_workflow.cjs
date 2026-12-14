'use strict';

// CI-only integration test for the ACTUAL `validate-source`
// github-script body in .github/workflows/release.yml. The script body
// is selected STRUCTURALLY from the tracked workflow with a real YAML
// parser (Ruby's stdlib YAML, the parser already used by CI in
// ci/check_native_distribution.rb): the extraction step in
// .github/workflows/licenses.yml parses the workflow, finds
// jobs.validate-source.steps where id === 'verify', and writes that
// step's with.script verbatim to the file named by
// VALIDATE_SOURCE_SCRIPT_FILE. This test executes that exact body in a
// Node vm sandbox with a mocked, call-recording GitHub API (`github`)
// and a mocked `core.setOutput` recorder, plus a `require` shim that
// resolves the workflow's `require(process.cwd() + '/scripts/...')` to
// the real pure validator module. No network, filesystem writes or Git
// access; no production install path is touched. Run with:
// node --test ci/test_release_source_validation.cjs ci/test_validate_source_workflow.cjs

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ROOT = path.join(__dirname, '..');
const SHA = 'a'.repeat(40);
const VERSION = '0.9.0';
const TAG = 'v0.9.0';
const TAG_REF = `refs/tags/${TAG}`;

// The exact with.script of jobs.validate-source.steps[id === 'verify'],
// extracted by the workflow's YAML-parser step (see file header). The
// script must come from the parser, not from substring/line surgery
// here: outside CI (no VALIDATE_SOURCE_SCRIPT_FILE) the workflow tests
// are skipped rather than approximated.
function loadVerifyStepScript() {
  const scriptFile = process.env.VALIDATE_SOURCE_SCRIPT_FILE;
  if (!scriptFile) {
    return { script: null, skipped: 'VALIDATE_SOURCE_SCRIPT_FILE is not set; the verify script is only available from the licenses.yml YAML-parser extraction step' };
  }
  const script = fs.readFileSync(scriptFile, 'utf8');
  assert.ok(script.trim().length > 0, 'extracted verify-step script is nonempty');
  return { script, skipped: null };
}

// Mock GitHub API that RECORDS every call it receives, so assertions
// can state what was observably called (never "no calls were made"
// unless the recorder shows it).
function makeGithub() {
  const calls = { getCommitRefs: [], compareCommits: [], getContentPaths: [], paginateQueries: [] };
  const github = {
    rest: {
      repos: {
        getCommit: async ({ ref }) => {
          calls.getCommitRefs.push(ref);
          if (ref === SHA) return { data: { sha: SHA } };
          if (ref === TAG_REF) return { data: { sha: SHA } };
          throw new Error(`unexpected getCommit ref ${ref}`);
        },
        compareCommits: async (query) => {
          calls.compareCommits.push(query);
          return { data: { status: 'ahead' } };
        },
        getContent: async ({ path: contentPath }) => {
          calls.getContentPaths.push(contentPath);
          return {
            data: {
              type: 'file',
              content: Buffer.from(`<?php\nclass NativeLib {\n  public const LIB_VERSION = '${VERSION}';\n}\n`).toString('base64'),
            },
          };
        },
      },
      actions: {
        getWorkflow: async () => ({ data: { id: 42 } }),
      },
    },
    paginate: async (_method, options) => {
      calls.paginateQueries.push(options);
      return [
        {
          head_sha: options.head_sha,
          event: 'push',
          head_branch: 'main',
          status: 'completed',
          conclusion: 'success',
        },
      ];
    },
  };
  return { github, calls };
}

// Run the verbatim script body the same way actions/github-script does:
// as the body of an async function whose `github`, `core`, `context`
// and `require` are sandbox-provided. `process.cwd()` points at the
// repository root so the workflow's own require path resolves.
async function runValidateSource(script, inputs) {
  const { github, calls } = makeGithub();
  const outputs = {};
  const core = {
    setOutput: (name, value) => {
      outputs[name] = value;
    },
    info: () => {},
  };
  const context = {
    repo: { owner: 'ktav-lang', repo: 'php' },
    ref: 'refs/heads/main',
    payload: { inputs },
  };
  const validator = require(path.join(ROOT, 'scripts', 'release_source_validation.cjs'));
  const sandbox = {
    require: (request) => {
      if (request.endsWith('/scripts/release_source_validation.cjs')) return validator;
      throw new Error(`unexpected require ${request}`);
    },
    process: { cwd: () => ROOT, env: {} },
    Buffer,
    JSON,
    console,
    github,
    core,
    context,
  };
  vm.createContext(sandbox);
  const completion = new vm.Script('(async () => {\n' + script + '\n})()', { filename: 'release.yml#validate-source' }).runInContext(sandbox);
  try {
    await completion;
  } catch (error) {
    return { error, outputs, calls };
  }
  return { error: null, outputs, calls };
}

const { script: VERIFY_SCRIPT, skipped } = loadVerifyStepScript();
if (skipped) {
  // Outside CI the extracted script does not exist. node:test does not
  // interpret a returned {skip:true,...} as a skipped test, so instead
  // register exactly ONE clearly skipped test and no body tests below.
  test('validate-source workflow integration tests', { skip: skipped }, () => {});
} else {
  // Shared setup: load the extracted script once for the whole file.
  const withScript = (fn) => async () => {
    await fn();
  };

test('publish=true (boolean) with the exact tag publishes and resolves the tag through refs/tags', withScript(async () => {
  const { error, outputs, calls } = await runValidateSource(VERIFY_SCRIPT, { 'source-ref': SHA, 'release-tag': TAG, publish: true });
  assert.equal(error, null);
  assert.equal(outputs.publish, 'true');
  assert.equal(outputs['release-tag'], TAG);
  assert.equal(outputs['source-ref'], SHA);
  assert.equal(outputs.version, VERSION);
  // Observed API behavior: the source SHA and the explicit tag ref were both looked up.
  assert.ok(calls.getCommitRefs.includes(SHA), 'source resolved through the exact SHA ref');
  assert.ok(calls.getCommitRefs.includes(TAG_REF), 'tag resolved through its explicit refs/tags ref');
}));

test("publish='true' (string form) with the exact tag also publishes (string normalization, not boolean-only)", withScript(async () => {
  // If the workflow normalized only booleans, the string input would
  // silently become a rehearsal (publish 'false'); this asserts the
  // publication decision for the string form behaviorally.
  const { error, outputs, calls } = await runValidateSource(VERIFY_SCRIPT, { 'source-ref': SHA, 'release-tag': TAG, publish: 'true' });
  assert.equal(error, null);
  assert.equal(outputs.publish, 'true');
  assert.equal(outputs['release-tag'], TAG);
  assert.ok(calls.getCommitRefs.includes(TAG_REF), 'publication decision resolved the tag');
}));

test('publish=false (boolean) with a valid tag rehearses, still validating the tag', withScript(async () => {
  const { error, outputs, calls } = await runValidateSource(VERIFY_SCRIPT, { 'source-ref': SHA, 'release-tag': TAG, publish: false });
  assert.equal(error, null);
  assert.equal(outputs.publish, 'false');
  assert.equal(outputs['release-tag'], TAG);
  assert.ok(calls.getCommitRefs.includes(TAG_REF), 'a supplied tag is validated even for a rehearsal');
}));

test("publish='false' (string) with a valid tag rehearses and emits publish false", withScript(async () => {
  const { error, outputs, calls } = await runValidateSource(VERIFY_SCRIPT, { 'source-ref': SHA, 'release-tag': TAG, publish: 'false' });
  assert.equal(error, null);
  assert.equal(outputs.publish, 'false');
  assert.equal(outputs['release-tag'], TAG);
  assert.ok(calls.getCommitRefs.includes(TAG_REF), 'a supplied tag is validated even for a string-form rehearsal');
}));

test('publish unset with no tag rehearses: no tag output and no tag lookup observed', withScript(async () => {
  const { error, outputs, calls } = await runValidateSource(VERIFY_SCRIPT, { 'source-ref': SHA });
  assert.equal(error, null);
  assert.equal(outputs.publish, 'false');
  assert.equal(outputs['release-tag'], undefined);
  assert.equal(outputs['source-ref'], SHA);
  assert.equal(outputs.version, VERSION);
  assert.deepEqual(calls.getCommitRefs.filter((ref) => ref === TAG_REF), [], 'no tag lookup may occur when no tag was supplied');
  assert.ok(calls.getCommitRefs.includes(SHA), 'the source SHA was still resolved');
}));

for (const publish of [true, 'true']) {
  for (const tag of [` ${TAG}`, `${TAG} `, 'release']) {
    test(`reject ${typeof publish} publish with inexact tag ${JSON.stringify(tag)}`, async () => {
      const { error, outputs, calls } = await runValidateSource(VERIFY_SCRIPT, {
        'source-ref': SHA, 'release-tag': tag, publish,
      });
      assert.match(error?.message ?? '', /refusing non-release tag/);
      assert.deepEqual(Object.keys(outputs), []);
      assert.deepEqual(calls.getCommitRefs, [SHA]);
    });
  }
}
for (const publish of [false, 'false']) {
  test(`rehearse without tag for ${typeof publish} false`, async () => {
    const { error, outputs, calls } = await runValidateSource(VERIFY_SCRIPT, { 'source-ref': SHA, publish });
    assert.equal(error, null);
    assert.equal(outputs.publish, 'false');
    assert.equal(outputs['release-tag'], undefined);
    assert.deepEqual(calls.getCommitRefs, [SHA]);
  });
}
}
