<?php

// Test helper for the no-FFI Composer ZIP consumer. Require this file to
// live in the project directory so no repository test path is consulted.

use Ktav\Ktav;
use Ktav\KtavException;
use Ktav\NativeLib;
use Ktav\NativeLoader;
use Ktav\PureBackend;

function checkDistPure(bool $condition, string $message): void
{
    if (!$condition) {
        throw new RuntimeException($message);
    }
}

// Load ONLY through the installed Composer autoloader: if the package
// were not installed as a real dist copy, class loading would fail here
// rather than silently resolving to a repository test path.
$autoload = __DIR__ . '/vendor/autoload.php';
checkDistPure(is_file($autoload) && !is_link($autoload), 'installed Composer autoloader is missing');
require $autoload;

$project = realpath(__DIR__);
$packageRoot = realpath(__DIR__ . '/vendor/ktav-lang/ktav');
checkDistPure($project !== false && $packageRoot !== false, 'consumer project or installed package is missing');
checkDistPure(!is_link(__DIR__ . '/vendor/ktav-lang/ktav'), 'dist package must be copied, not symlinked');
checkDistPure(strpos($packageRoot, $project . DIRECTORY_SEPARATOR) === 0, 'installed package escaped isolated project');

// Prove via reflection that PureBackend was autoloaded FROM the installed
// dist ZIP copy, not from any repository or dev checkout path.
checkDistPure(class_exists(PureBackend::class), 'PureBackend was not autoloaded from the installed dist package');
$pureFile = (new ReflectionClass(PureBackend::class))->getFileName();
checkDistPure(is_string($pureFile), 'PureBackend has no source file');
$pureReal = realpath($pureFile);
$expectedPure = $packageRoot . DIRECTORY_SEPARATOR . 'src' . DIRECTORY_SEPARATOR . 'PureBackend.php';
checkDistPure($pureReal !== false && $pureReal === realpath($expectedPure), 'PureBackend does not resolve to the installed dist copy');

$installed = json_decode((string) file_get_contents($packageRoot . '/composer.json'), true);
checkDistPure(is_array($installed), 'installed composer.json is invalid');
$requirements = array_keys($installed['require'] ?? []);
sort($requirements, SORT_STRING);
checkDistPure($requirements === ['ext-json', 'php'], 'runtime requirements must be exactly ext-json and php');
checkDistPure(isset($installed['suggest']['ext-ffi']) && !isset($installed['require']['ext-ffi']), 'FFI must remain optional');
checkDistPure(empty($installed['autoload']['files']), 'package must not eagerly load native code');

$installedJson = json_decode((string) file_get_contents(__DIR__ . '/vendor/composer/installed.json'), true);
$packages = is_array($installedJson) && isset($installedJson['packages']) ? $installedJson['packages'] : $installedJson;
checkDistPure(is_array($packages), 'Composer installed metadata is invalid');
$names = [];
foreach ($packages as $package) {
    checkDistPure(is_array($package) && isset($package['name']), 'Composer package metadata entry is malformed');
    $names[] = $package['name'];
}
sort($names, SORT_STRING);
checkDistPure($names === ['ktav-lang/ktav'], 'consumer must install only ktav-lang/ktav');

$nativePath = getenv('KTAV_LIB_PATH');
checkDistPure($nativePath !== false && $nativePath !== '' && !file_exists($nativePath), 'native guard path must remain absent');
checkDistPure(extension_loaded('json') && !extension_loaded('ffi'), 'pure test requires JSON and no FFI');
checkDistPure(!extension_loaded('mbstring'), 'pure mode must not require mbstring');
checkDistPure(PureBackend::isAvailable() && PureBackend::version() === 'pure-0.9.0', 'pure version or availability mismatch');
checkDistPure(PureBackend::loads("ключ: value\ncount: 7\n") === ['ключ' => 'value', 'count' => 7], 'UTF-8 parse failed');
checkDistPure(PureBackend::loadsStrict("count: 7\n") === ['count' => 7], 'strict parse failed');
$value = ['name' => 'demo', 'count' => 7];
checkDistPure(PureBackend::dumps($value) === "name: demo\ncount: 7\n", 'pure rendering failed');
checkDistPure(PureBackend::emitCanonical($value) === "name: demo\ncount: 7\n", 'canonical rendering failed');
checkDistPure(PureBackend::loads("ratio: 1.25\n") === ['ratio' => 1.25], 'pure float parsing failed');
checkDistPure(PureBackend::loads(PureBackend::dumpsForceStrings($value)) === ['name' => 'demo', 'count' => '7'], 'force-string round-trip failed');
checkDistPure(PureBackend::format("## keep\na: 1\n\n\n## end\n") === "## keep\na: 1\n\n## end\n", 'pure formatting failed');
checkDistPure(PureBackend::canonicalFromSource("empty: {}\nlist: []\n") === "empty: {}\nlist: []\n", 'empty compound identity failed');
foreach (["bad: \xFF\n", "version: 1.10\n"] as $index => $source) {
    try {
        $index === 0 ? PureBackend::loads($source) : PureBackend::loadsStrict($source);
        throw new RuntimeException('invalid input unexpectedly succeeded');
    } catch (KtavException $exception) {
        checkDistPure($exception->getError() === ($index === 0 ? 'InvalidUtf8' : 'LossyScalar'), 'unexpected error category');
    }
}
checkDistPure(!class_exists(NativeLib::class, false) && !class_exists(NativeLoader::class, false) && !class_exists(Ktav::class, false), 'pure operation initialized native classes');
echo "Composer dist pure consumer passed\n";
