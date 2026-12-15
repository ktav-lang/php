<?php

declare(strict_types=1);

use Ktav\KtavException;
use Ktav\PureBackend as Pure;
use Ktav\WireJson;

require dirname(__DIR__) . '/vendor/autoload.php';

function same09($expected, $actual): void
{
    if ($expected !== $actual) {
        throw new RuntimeException(var_export([$expected, $actual], true));
    }
}

function rejects09(callable $action): KtavException
{
    try {
        $action();
    } catch (KtavException $error) {
        return $error;
    }
    throw new RuntimeException('Expected KtavException');
}

function portable09(array $row): void
{
    [$op, $src, $path, $wire, $want, $keys] = $row;
    $arg = WireJson::decode($wire);
    switch ($op) {
        case 'edit':
            same09($want, Pure::editValue($src, $path, $arg));
            same09($want, Pure::editValueSegments($src, $keys, $arg));
            break;
        case 'insert':
            same09($want, Pure::insertValue($src, $path, $arg));
            same09($want, Pure::insertValueSegments($src, $keys, $arg));
            break;
        case 'remove':
            same09($want, Pure::removeValue($src, $path));
            same09($want, Pure::removeValueSegments($src, $keys));
            break;
        case 'rename':
            same09($want, Pure::renameKey($src, $path, $arg));
            same09($want, Pure::renameKeySegments($src, $keys, $arg));
            break;
        case 'transition':
        case 'expand':
            $got = Pure::editValue($src, $path, $arg);
            same09(Pure::loads($want), Pure::loads($got));
            if ($op === 'expand') {
                same09(true, strpos($got, "cfg: {\n") !== false);
            } else {
                same09(0, strpos($got, $keys[0]));
                same09($keys[1], substr($got, -strlen($keys[1])));
                if ($src === $want) {
                    same09($src, $got);
                }
            }
            break;
        case 'unsupported':
            same09('EditUnsupported', rejects09(fn() => Pure::editValue($src, $path, $arg))->getError());
            break;
        case 'escape':
            $error = rejects09(fn() => Pure::loads($src));
            same09('BadEscapeSequence', $error->getError());
            same09(['start' => (int) $path, 'end' => (int) $want], $error->getSpan());
            break;
        case 'writer':
            $error = rejects09(fn() => Pure::dumps($arg));
            same09($path, $error->getReason());
            same09($keys, $error->getPath());
            break;
        case 'format':
            same09($want, Pure::format($src));
            break;
        case 'trivia':
            same09($want === 'true', Pure::format($src) !== Pure::canonicalFromSource($src));
            break;
        case 'utf8':
            same09('InvalidUtf8', rejects09(fn() => Pure::loads(pack('C*', ...$arg)))->getError());
            break;
        case 'invalid':
            rejects09(fn() => Pure::loads($src));
            break;
        case 'value':
            same09($arg, Pure::loads($src));
            break;
        case 'document':
        case 'roundtrip':
            $value = $op === 'document' ? Pure::loads($src) : $arg;
            same09($value, Pure::loads(Pure::dumps($value)));
            break;
        default:
            throw new RuntimeException($op);
    }
}

$rows = json_decode(file_get_contents($argv[1]), true, 512, JSON_THROW_ON_ERROR);
same09(1577, count($rows));
$errors = 0;
foreach ($rows as $i => $row) {
    try {
        portable09($row);
    } catch (Throwable $error) {
        ++$errors;
        fwrite(STDERR, "case $i " . json_encode($row) . ': ' . $error->getMessage() . "\n");
    }
}
same09(0, $errors);
