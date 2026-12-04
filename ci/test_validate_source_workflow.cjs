'use strict';

// CI-only integration test for the ACTUAL `validate-source`
// github-script body in .github/workflows/release.yml. The script body
// is extracted verbatim from the tracked workflow and executed in a
// Node vm sandbox with a mocked GitHub API (`github`), a mocked
// `core.setOutput` recorder and a `require` shim that resolves the
// workflow's `require(process.cwd() + '/scripts/...')` to the real
// pure validator module. No network, filesystem writes or Git access;
// no production install path is touched. Run with:
// node --test ci/test_validate_source_workflow.cjs

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ROOT = path.join(__dirname, '..');
const SHA = 'a'.repeat(40);
const VERSION = '0.9.0';
const TAG = 'v0.9.0';

// Extract the validate-source github-script body VERBATIM from the
// workflow YAML: the script block of the first actions/github-script
// step (the `id: verify` step in the validate-source job).
function extractValidateSourceScript() {
  const lines = fs
    .readFileSync(path.join(ROOT, '.github', 'workflows', 'release.yml'), 'utf8')
    .split(/\r?\n/);
  const start = lines.findIndex((line) => line === '          script: |');
  assert.ok(start !== -1, 'validate-source script block found in release.yml');
  const body = [];
  for (let i = start + 1; i < lines.length; i += 1) {
    const line = lines[i];
    if (line.trim() === '') {
      body.push('');
      continue;
    }
    if (line.length - line.trimStart().length < 12) break;
    body.push(line.slice(12));
  }
  const script = body.join('\n');
  assert.ok(script.includes("require(process.cwd() + '/scripts/release_source_validation.cjs')"), 'workflow body requires the shared validator module');
  assert.ok(script.includes('validator.resolveDispatchDecision('), 'workflow body normalizes the dispatch decision');
  return script;
}

function makeGithub() {
  const calls = { getCommitRefs: [], tagRefs: [] };
  const github = {
    rest: {
      repos: {
        getCommit: async ({ ref }) => {
          calls.getCommitRefs.push(ref);
          if (ref === SHA) return { data: { sha: SHA } };
          if (ref === `refs/tags/${TAG}`) {
            calls.tagRefs.push(ref);
            return { data: { sha: SHA } };
          }
          throw new Error(`unexpected getCommit ref ${ref}`);
        },
        compareCommits: async () => ({ data: { status: 'ahead' } }),
        getContent: async () => ({
          data: {
            type: 'file',
            content: Buffer.from(`<?php\nclass NativeLib {\n  public const LIB_VERSION = '${VERSION}';\n}\n`).toString('base64'),
          },
        }),
      },
      actions: {
        getWorkflow: async () => ({ data: { id: 42 } }),
      },
    },
    paginate: async (_method, options) => [
      {
        head_sha: options.head_sha,
        event: 'push',
        head_branch: 'main',
        status: 'completed',
        conclusion: 'success',
      },
    ],
  };
  return { github, calls };
}

// Run the verbatim script body the same way actions/github-script does:
// as the body of an async function whose `github`, `core`, `context`
// and `require` are sandbox-provided. `process.cwd()` points at the
// repository root so the workflow's own require path resolves.
async function runValidateSource(inputs) {
  const script = extractValidateSourceScript();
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

test('publish=true (boolean) with an exact tag validates and emits publish true', async () => {
  const { error, outputs, calls } = await runValidateSource({ 'source-ref': SHA, 'release-tag': TAG, publish: true });
  assert.equal(error, null);
  assert.equal(outputs.publish, 'true');
  assert.equal(outputs['release-tag'], TAG);
  assert.equal(outputs['source-ref'], SHA);
  assert.equal(outputs.version, VERSION);
  assert.ok(calls.getCommitRefs.includes(SHA), 'source resolved through the exact SHA ref');
  assert.ok(calls.getCommitRefs.includes(`refs/tags/${TAG}`), 'tag resolved through its explicit refs/tags ref');
});

test('publish=true (string form) with a padded tag fails before source/build outputs', async () => {
  // The tag input is consumed EXACTLY as supplied (never trim-normalized),
  // so a padded tag is refused by validateReleaseTag/releaseTagRef before
  // any build-facing output is emitted.
  const { error, outputs } = await runValidateSource({ 'source-ref': SHA, 'release-tag': `  ${TAG}`, publish: 'true' });
  assert.ok(error instanceof Error, `expected failure, got ${JSON.stringify(outputs)}`);
  assert.deepEqual(Object.keys(outputs), [], 'no source/build outputs may be emitted on a failed decision');
});

test('publish=true (string form) with an invalid tag fails before source/build outputs', async () => {
  const { error, outputs } = await runValidateSource({ 'source-ref': SHA, 'release-tag': 'release', publish: 'true' });
  assert.ok(error instanceof Error, `expected failure, got ${JSON.stringify(outputs)}`);
  assert.deepEqual(Object.keys(outputs), []);
});

test('publish=false (boolean) with a valid tag rehearses and emits publish false', async () => {
  const { error, outputs } = await runValidateSource({ 'source-ref': SHA, 'release-tag': TAG, publish: false });
  assert.equal(error, null);
  assert.equal(outputs.publish, 'false');
  assert.equal(outputs['release-tag'], TAG);
});

test("publish='false' (string) with a valid tag rehearses and emits publish false", async () => {
  const { error, outputs } = await runValidateSource({ 'source-ref': SHA, 'release-tag': TAG, publish: 'false' });
  assert.equal(error, null);
  assert.equal(outputs.publish, 'false');
});

test('absent tag with publish unset rehearses and emits publish false', async () => {
  const { error, outputs } = await runValidateSource({ 'source-ref': SHA });
  assert.equal(error, null);
  assert.equal(outputs.publish, 'false');
  assert.equal(outputs['release-tag'], undefined);
  assert.equal(outputs['source-ref'], SHA);
  assert.equal(outputs.version, VERSION);
});

test('the exact tag/source SHA path exercises the resolver outputs end to end', async () => {
  const { error, outputs, calls } = await runValidateSource({ 'source-ref': SHA, 'release-tag': TAG, publish: 'true' });
  assert.equal(error, null);
  // The resolver normalized the STRING 'true' input into publish true.
  assert.equal(outputs.publish, 'true');
  assert.equal(outputs['release-tag'], TAG);
  assert.equal(outputs['source-ref'], SHA);
  assert.equal(outputs.version, VERSION);
  assert.deepEqual(calls.getCommitRefs.filter((ref) => ref === SHA), [SHA]);
  assert.deepEqual(calls.getCommitRefs.filter((ref) => ref === `refs/tags/${TAG}`), [`refs/tags/${TAG}`]);
});
