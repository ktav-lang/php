require 'yaml'
path = './.github/workflows/native-distribution.yml'
workflow = YAML.load_file(path)
triggers = workflow['on'] || workflow[true]
abort 'missing native workflow contract' unless triggers.fetch('workflow_call').fetch('inputs').fetch('source-ref').fetch('required')
job = workflow.fetch('jobs').fetch('build-native')
settings = job.fetch('strategy').fetch('matrix').fetch('settings')
expected = {
  'x86_64-unknown-linux-gnu' => 'libktav_cabi-linux-amd64.so',
  'aarch64-unknown-linux-gnu' => 'libktav_cabi-linux-arm64.so',
  'x86_64-apple-darwin' => 'libktav_cabi-darwin-amd64.dylib',
  'aarch64-apple-darwin' => 'libktav_cabi-darwin-arm64.dylib',
  'x86_64-pc-windows-gnullvm' => 'ktav_cabi-windows-amd64.dll',
  'aarch64-pc-windows-gnullvm' => 'ktav_cabi-windows-arm64.dll'
}
gnu_path = './.github/workflows/windows-gnu-cabi-candidate.yml'
gnu_call = workflow.fetch('jobs').fetch('windows-gnu')
abort 'wrong GNU producer caller' unless gnu_call.fetch('uses') == gnu_path
abort 'GNU source is not forwarded' unless gnu_call.fetch('with').fetch('source-ref') == '${{ inputs.source-ref }}'
gnu = YAML.load_file(gnu_path)
gnu_triggers = gnu['on'] || gnu[true]
abort 'missing GNU exact-source contract' unless gnu_triggers.fetch('workflow_call').fetch('inputs').fetch('source-ref').fetch('required')
abort 'duplicate GNU PR producer' if gnu_triggers.key?('pull_request')
gnu_jobs = gnu.fetch('jobs')
gnu_targets = gnu_jobs.fetch('cabi-gnullvm').fetch('strategy').fetch('matrix').fetch('include').map { |item| item.fetch('target') }
abort 'wrong GNU target matrix' unless gnu_targets.sort == %w[x86_64-pc-windows-gnullvm aarch64-pc-windows-gnullvm].sort
consumers = gnu_jobs.fetch('php-consumers')
abort 'missing GNU producer dependency' unless consumers.fetch('needs') == 'cabi-gnullvm'
actual = consumers.fetch('strategy').fetch('matrix').fetch('include').map { |item| [item.fetch('os'), item.fetch('arch'), item.fetch('target')] }
required = [['windows-latest', 'x64', 'x86_64-pc-windows-gnullvm'], ['windows-11-arm', 'arm64', 'aarch64-pc-windows-gnullvm']]
abort 'incomplete genuine PHP consumer matrix' unless actual.sort == required.sort
consumer_step = consumers.fetch('steps').find { |item| item['name'] == 'Execute unchanged original PHP suites on the genuine CPU' }
abort 'missing mandatory PHP consumer execution' unless consumer_step && !consumer_step.key?('if') && !consumer_step['continue-on-error'] && consumer_step.fetch('run').include?('check_php_gnu_consumer.py')
staging = gnu_jobs.fetch('stage-release')
abort 'missing complete GNU consumer gate' unless staging.fetch('needs').sort == %w[cabi-gnullvm php-consumers].sort
windows = staging.fetch('strategy').fetch('matrix').fetch('settings')
abort 'native target or asset matrix changed' unless settings.length == 4 && windows.length == 2 && (settings + windows).to_h { |item| [item.fetch('target'), item.fetch('asset')] } == expected
steps = staging.fetch('steps')
abort 'missing GNU staging command' unless steps.any? { |item| item['run'].to_s.include?('python -I scripts/stage_php_gnu_release.py') && !item.key?('if') && !item['continue-on-error'] }
outputs = steps.select { |item| item['uses'].to_s.start_with?('actions/upload-artifact@') }
abort 'wrong GNU distribution artifact role' unless outputs.length == 1 && outputs[0].fetch('with').fetch('name') == 'native-distribution-${{ matrix.settings.target }}' && outputs[0].fetch('with').fetch('path') == '${{ runner.temp }}/php-gnu-release/' && outputs[0].fetch('with').fetch('if-no-files-found') == 'error' && !outputs[0].key?('if') && !outputs[0]['continue-on-error']
stager = File.read('scripts/stage_php_gnu_release.py')
%w[ktav_cabi-windows-amd64.dll ktav_cabi-windows-arm64.dll .NOTICE.json .NOTICE.manifest.json check_embedded_notices.py source_ref target].each do |role|
  abort "missing GNU delivery role #{role}" unless stager.include?(role)
end
release_workflow = YAML.load_file('.github/workflows/release.yml')
release = release_workflow.fetch('jobs')
producer = release.fetch('build-native')
abort 'production native build differs from CI' unless producer.fetch('uses') == path
abort 'production source must follow verified caller commit' unless producer.fetch('with').fetch('source-ref') == '${{ needs.validate-source.outputs.source-ref }}'
validation = release.fetch('validate-source')
verify = validation.fetch('steps').find { |step| step['uses'].to_s.start_with?('actions/github-script@') }
script_text = verify ? verify.fetch('with').fetch('script') : ''
# Dispatch-only publication path: the workflow script must drive the
# NEW pure validator module (exact module + helper calls), never old
# inline release-tag expressions.
abort 'missing exact source, tag, ancestry and successful CI verification' unless %w[release_source_validation.cjs getCommit compareCommits requireVerifiedRun validateReleaseTag requireTrustedDispatchRef resolveDispatchDecision releaseTagRef requireTagResolvesTo].all? { |needle| script_text.include?(needle) }
# Dispatch inputs can arrive as strings via github.event.inputs even for
# boolean-typed inputs; the publication decision must be normalized once
# by the pure validator module's resolveDispatchDecision helper.
abort 'validate-source must normalize the dispatch decision through the pure validator\'s resolveDispatchDecision' unless script_text.include?('resolveDispatchDecision(')
# Negative defense: the pure validator module itself must keep the
# publish/release-tag pair guard, called internally by resolveDispatchDecision.
abort 'pure validator module must retain the requirePublishTagPair guard' unless File.read('scripts/release_source_validation.cjs').include?('function requirePublishTagPair') && File.read('scripts/release_source_validation.cjs').include?('requirePublishTagPair,')
checkout = validation.fetch('steps').find { |step| step['uses'].to_s.start_with?('actions/checkout@') }
abort 'validator helper must be checked out from the immutable dispatch event SHA github.sha' unless checkout && checkout.fetch('with').fetch('ref') == '${{ github.sha }}' && checkout.fetch('with').fetch('persist-credentials') == false
release_triggers = release_workflow['on'] || release_workflow[true]
abort 'release must be dispatch-only' unless release_triggers.key?('workflow_dispatch') && !(release_triggers.keys & %w[push pull_request schedule]).any?
dispatch_inputs = release_triggers.fetch('workflow_dispatch').fetch('inputs')
abort 'missing explicit publish boolean input defaulting to false (dry-run by default)' unless dispatch_inputs.fetch('publish').fetch('type') == 'boolean' && dispatch_inputs.fetch('publish').fetch('default') == false && dispatch_inputs.fetch('publish').fetch('required') != true
abort 'missing optional exact release-tag input' unless dispatch_inputs.key?('release-tag') && dispatch_inputs.fetch('release-tag').fetch('required') != true
publish_if = release.fetch('release').fetch('if').to_s
abort 'publication must require the validated publish=true decision from validate-source' unless publish_if.include?("needs.validate-source.outputs.publish == 'true'")
abort 'publication must consume the validated publish output of validate-source, never the raw inputs.publish' unless !publish_if.include?('inputs.publish')
abort 'publication must match the dispatch release-tag input to the validated output' unless publish_if.include?("inputs['release-tag'] == needs.validate-source.outputs.release-tag")
abort 'publication must require the validated nonempty release-tag output' unless publish_if.include?("needs.validate-source.outputs.release-tag != ''")
abort 'publication must consume the validated release-tag output of validate-source, never the raw input' unless !publish_if.include?("inputs['release-tag'] != ''")
abort 'publication job must be pinned to the trusted dispatch ref refs/heads/main' unless publish_if.include?("github.ref == 'refs/heads/main'")
publisher = release.fetch('release').fetch('steps').find { |step| step['uses'].to_s.start_with?('softprops/action-gh-release@') }
abort 'missing GitHub Release publisher' unless publisher
abort 'GitHub Release must be pinned to the exact validated dispatch tag' unless publisher.fetch('with').fetch('tag_name') == '${{ needs.validate-source.outputs.release-tag }}'
abort 'GitHub Release target_commitish must be pinned to the exact validated source SHA' unless publisher.fetch('with').fetch('target_commitish') == '${{ needs.validate-source.outputs.source-ref }}'
release_steps = release.fetch('release').fetch('steps')
publisher_index = release_steps.index(publisher)
recheck = release_steps[publisher_index - 1]
abort 'a github-script tag recheck must run immediately before the publisher (mutable-tag TOCTOU guard)' unless recheck && recheck['uses'].to_s.start_with?('actions/github-script@') && recheck.fetch('with').fetch('script').include?('requireTagResolvesTo') && recheck.fetch('with').fetch('script').include?('releaseTagRef')
# Untrusted values (dispatch tag, validated source SHA, version) must
# cross into the github-script recheck ONLY through step env — never
# interpolated into the JS source — and must be revalidated by the
# pure helper before any API call.
%w[RELEASE_TAG SOURCE_REF LIB_VERSION].each do |variable|
  abort "the pre-publication recheck must pass #{variable} through step env" unless (recheck['env'] || {}).key?(variable)
end
recheck_script_text = recheck.fetch('with').fetch('script')
abort 'the pre-publication recheck script must read the untrusted tag, source SHA and version from env' unless %w[process.env.RELEASE_TAG process.env.SOURCE_REF process.env.LIB_VERSION].all? { |needle| recheck_script_text.include?(needle) }
abort 'no workflow template expression may be interpolated into the pre-publication recheck script source' unless !recheck_script_text.include?('${{')
# The late recheck must load the validator from the SAME immutable
# github.sha event checkout as validate-source (the recheck narrows the
# TOCTOU window only; it does not atomically lock the tag, and no
# tracked file here configures or asserts external tag protection).
release_event_checkout = release_steps.find { |step| (step['with'] || {})['path'] == 'event-sha' }
abort 'the release recheck must check out the immutable github.sha event commit under event-sha' unless release_event_checkout && release_event_checkout['uses'].to_s.start_with?('actions/checkout@') && release_event_checkout.fetch('with').fetch('ref') == '${{ github.sha }}' && release_event_checkout.fetch('with').fetch('persist-credentials') == false
abort 'the pre-publication recheck must load the validator from the immutable github.sha event checkout' unless recheck.fetch('with').fetch('script').include?("event-sha/scripts/release_source_validation.cjs")
abort 'missing Composer ZIP source-tree producer' unless release.fetch('composer-dist').fetch('steps').any? { |step| step['run'].to_s.include?('create_composer_dist.py') }
consumer = release.fetch('composer-consumer')
abort 'Composer dist consumers must require source-bound native producer' unless consumer.fetch('needs').sort == %w[build-native composer-dist validate-source].sort
abort 'missing isolated pure/native Composer dist consumer' unless consumer.fetch('steps').any? { |step| step['run'].to_s.include?('check_composer_dist_consumer.py') }
%w[git SOURCE_REF composer ZIP].each do |role|
  abort "missing Composer tree proof role #{role}" unless File.read('scripts/create_composer_dist.py').include?(role)
end
abort 'Composer consumer lacks FFI-free isolated pure run' unless File.read('scripts/check_composer_dist_consumer.py').include?('php, "-n"') && File.read('scripts/composer_dist_pure_check.php').include?('class_exists(NativeLib::class, false)')
abort 'Composer consumer lacks installed-path proof' unless File.read('scripts/check_composer_dist_consumer.py').include?('autoload resolved outside installed Composer dist')
rehearsal = release.fetch('rehearsal')
abort 'missing non-publishing rehearsal for every dispatch without explicit publish=true' unless rehearsal.fetch('if') == "needs.validate-source.outputs.publish != 'true'" && !rehearsal.fetch('if').include?('inputs.publish') && rehearsal.fetch('steps').any? { |step| step['run'].to_s.include?('check_release_artifacts.py') } && rehearsal.fetch('steps').none? { |step| step['uses'].to_s.start_with?('softprops/action-gh-release@') }
# NO-WRITE late tag check: a supplied release-tag must also be rechecked
# during rehearsal, from the immutable github.sha event checkout and
# without any write permission. It does not atomically lock the tag.
rehearsal_steps = rehearsal.fetch('steps')
rehearsal_event_checkout = rehearsal_steps.find { |step| (step['with'] || {})['path'] == 'event-sha' }
abort 'the rehearsal late tag check must check out the immutable github.sha event commit under event-sha' unless rehearsal_event_checkout && rehearsal_event_checkout['uses'].to_s.start_with?('actions/checkout@') && rehearsal_event_checkout.fetch('with').fetch('ref') == '${{ github.sha }}' && rehearsal_event_checkout.fetch('with').fetch('persist-credentials') == false
rehearsal_recheck = rehearsal_steps.find { |step| (step['with'] || {})['script'].to_s.include?('requireTagResolvesTo') }
abort 'the rehearsal must run a no-write late tag check for a supplied release-tag' unless rehearsal_recheck && rehearsal_recheck.fetch('if') == "needs.validate-source.outputs.release-tag != ''" && rehearsal_recheck.fetch('with').fetch('script').start_with?("const validator = require(process.cwd() + '/event-sha/scripts/release_source_validation.cjs');")
%w[RELEASE_TAG SOURCE_REF LIB_VERSION].each do |variable|
  abort "the rehearsal late tag check must pass #{variable} through step env" unless (rehearsal_recheck['env'] || {}).key?(variable)
end
rehearsal_recheck_script = rehearsal_recheck.fetch('with').fetch('script')
abort 'the rehearsal late tag check script must read the untrusted tag, source SHA and version from env' unless %w[process.env.RELEASE_TAG process.env.SOURCE_REF process.env.LIB_VERSION].all? { |needle| rehearsal_recheck_script.include?(needle) }
abort 'no workflow template expression may be interpolated into the rehearsal late tag check script source' unless !rehearsal_recheck_script.include?('${{')
# Caller checks come AFTER the local release/publication guards so a
# mutated local contract is never masked by an early caller-uses abort.
caller = YAML.load_file('.github/workflows/native-distribution-check.yml').fetch('jobs').fetch('native-distribution')
abort 'wrong native CI caller' unless caller.fetch('uses') == path
# The caller must pass the EXACT binding head (PR head SHA), never a
# stale historical ref such as the retired 0.8.1 head.
abort 'native CI caller must pass the exact PR head as source-ref' unless caller.fetch('with').fetch('source-ref') == '${{ github.event.pull_request.head.sha }}'
steps = job.fetch('steps')
['Prepare locked native notice resource', 'Verify embedded resource and write distribution sidecars', 'Run PHP tests on matching target architecture'].each do |name|
  step = steps.find { |item| item['name'] == name }
  abort "missing mandatory native gate: #{name}" unless step && !step.key?('if') && !step['continue-on-error']
end
upload = steps.find { |step| step['uses'].to_s.start_with?('actions/upload-artifact@') && step.fetch('with').fetch('name').start_with?('native-distribution-') }
abort 'missing native notice sidecars' unless upload && upload.fetch('with').fetch('path').include?('.NOTICE.json') && upload.fetch('with').fetch('path').include?('.NOTICE.manifest.json')
puts 'PHP native source, notice, runtime and publication contracts verified'
