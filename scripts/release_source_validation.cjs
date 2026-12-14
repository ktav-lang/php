'use strict';

// Pure, dependency-free validation helpers for the Release workflow's
// trusted workflow_dispatch publication path. The workflow's
// validate-source job requires THIS file from the IMMUTABLE event commit
// of the dispatch (GitHub pins github.sha to the exact commit of the
// refs/heads/main dispatch the tracked workflow enforces; actual GitHub
// branch protection on main is an external, admin-level setting that is
// NOT asserted by tracked files), so the shipped workflow and its
// validation logic can never drift apart. Everything here is a pure
// function over its arguments: no network, filesystem, Git or GitHub
// API access, so ci/test_release_source_validation.cjs can exercise the
// exact production logic with synthetic inputs (invalid tag, unverified
// SHA / missing successful CI run).

const SOURCE_REF_RE = /^[0-9a-f]{40}$/;
const RELEASE_TAG_RE = /^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?![\s\S])/;
// Exact stable-version policy: every component is (0|[1-9][0-9]*), so a
// leading-zero component such as 01.2.3 is rejected — the version parser
// must stay consistent with the exact stable vMAJOR.MINOR.PATCH tag
// policy enforced by RELEASE_TAG_RE.
const STABLE_VERSION_RE = /^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?![\s\S])/;

// Trusted dispatch rule: the workflow may only run its publication path
// when it was dispatched on EXACTLY refs/heads/main. No other branch is
// designated here (no protected release branch is proven in the
// repository), so every other ref — including arbitrary feature branches
// chosen at dispatch time — must be refused. This is a repository-level
// guard only; it does NOT assert that GitHub branch-protection admin
// settings are enforced from tracked files.
const TRUSTED_DISPATCH_REF = 'refs/heads/main';

function requireTrustedDispatchRef(contextRef) {
  if (contextRef !== TRUSTED_DISPATCH_REF) {
    throw new Error(
      `refusing dispatch from untrusted ref ${JSON.stringify(contextRef)}; publication requires an exact workflow_dispatch on ${TRUSTED_DISPATCH_REF}`,
    );
  }
  return contextRef;
}

function normalizeSourceRef(source) {
  if (typeof source !== 'string' || !SOURCE_REF_RE.test(source)) {
    throw new Error('source-ref must be an exact 40-hex commit SHA');
  }
  return source;
}

function requireStableVersion(version) {
  if (typeof version !== 'string' || !STABLE_VERSION_RE.test(version)) {
    throw new Error('NativeLib::LIB_VERSION must be a stable three-part version');
  }
  return version;
}

// Publication decision: tag selection and publication authorization are
// INDEPENDENT inputs. The dispatch carries an explicit `publish` boolean
// (default false = dry-run rehearsal) and a separate `release-tag`.
// publish=true with no tag is ALWAYS refused: publication authorization
// alone can never create a release without a validated tag, and a tag
// alone never authorizes publication.
function requirePublishTagPair(publish, tag) {
  if (publish !== true && publish !== false) {
    throw new Error('publish must be an explicit boolean input');
  }
  if (publish && (typeof tag !== 'string' || tag.trim() === '')) {
    throw new Error('publish=true requires a nonempty release-tag; refusing publication without one');
  }
  return true;
}

// ONE immutable orchestration decision for the dispatch: the publish
// decision is normalized exactly once (boolean true or the string
// 'true'; anything else is a dry-run) and the release-tag is consumed
// EXACTLY as supplied — it is NEVER trim-normalized or otherwise
// coerced, so a whitespace-padded or otherwise non-exact tag input is
// carried through verbatim and refused by validateReleaseTag /
// releaseTagRef downstream instead of silently becoming a valid tag.
// publish=true with a missing (empty) tag is refused here, before any
// build job can start. The returned object is frozen: downstream jobs
// must consume this single decision, never re-read raw inputs.
function resolveDispatchDecision(rawPublish, rawTag) {
  const publish = rawPublish === true || rawPublish === 'true';
  const releaseTag = typeof rawTag === 'string' ? rawTag : '';
  requirePublishTagPair(publish, releaseTag);
  return Object.freeze({ publish, releaseTag });
}

// Mutable-tag TOCTOU defense: the tag is ALWAYS queried through its
// explicit refs/tags/<tag> ref, never a bare short name that GitHub
// could resolve against some other ref namespace.
function releaseTagRef(tag) {
  if (typeof tag !== 'string' || !RELEASE_TAG_RE.test(tag)) {
    throw new Error(`refusing non-release tag ${tag}`);
  }
  return `refs/tags/${tag}`;
}

// Immediate pre-publication recheck: the tag must STILL resolve to the
// exact validated source commit at publication time; if it moved after
// validation, this fails closed before the publisher runs.
function requireTagResolvesTo(tag, expectedSha, resolvedSha) {
  if (resolvedSha !== expectedSha) {
    throw new Error(`release tag ${tag} moved after validation: it no longer resolves to the exact selected commit ${expectedSha}`);
  }
  return true;
}

function validateReleaseTag(tag, version) {
  if (typeof tag !== 'string' || !RELEASE_TAG_RE.test(tag)) {
    throw new Error(`refusing non-release tag ${tag}`);
  }
  if (tag !== `v${version}`) {
    throw new Error(`tag ${tag} does not match NativeLib version ${version}`);
  }
  return tag;
}

// A source commit is releasable only when ci.yml had a COMPLETED,
// SUCCESSFUL push run on main for EXACTLY that commit SHA: any other
// head SHA, event, branch, pending/failed/cancelled state is unverified.
function requireVerifiedRun(runs, source) {
  const verified = (Array.isArray(runs) ? runs : []).some(
    (run) =>
      run.head_sha === source &&
      run.event === 'push' &&
      run.head_branch === 'main' &&
      run.status === 'completed' &&
      run.conclusion === 'success',
  );
  if (!verified) {
    throw new Error('exact source commit has no successful completed push run of ci.yml');
  }
  return true;
}

module.exports = {
  SOURCE_REF_RE,
  RELEASE_TAG_RE,
  STABLE_VERSION_RE,
  normalizeSourceRef,
  requireStableVersion,
  requirePublishTagPair,
  resolveDispatchDecision,
  releaseTagRef,
  requireTagResolvesTo,
  validateReleaseTag,
  requireVerifiedRun,
  requireTrustedDispatchRef,
  TRUSTED_DISPATCH_REF,
};
