// ESM loader hooks: resolve gi:// and resource:// imports to generated stub
// modules (see stub.mjs). Named exports of a resource:// module are found by
// scanning PaperWM's sources for what they use from it, so new uses need no
// manual stub list.
import { readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const repo = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const names = new Map(); // module URL -> Set of export names

for (const file of readdirSync(repo).filter(f => f.endsWith('.js'))) {
    const src = readFileSync(join(repo, file), 'utf8');
    for (const [, alias, url] of src.matchAll(/import\s+\*\s+as\s+(\w+)\s+from\s+'([^']+)'/g)) {
        const set = names.get(url) ?? new Set();
        for (const [, n] of src.matchAll(new RegExp(`\\b${alias}\\.(\\w+)`, 'g')))
            set.add(n);
        names.set(url, set);
    }
    for (const [, list, url] of src.matchAll(/import\s*\{([^}]+)\}\s*from\s*'([^']+)'/g)) {
        const set = names.get(url) ?? new Set();
        for (const part of list.split(',')) {
            const n = part.trim().split(/\s+as\s+/)[0];
            if (n)
                set.add(n);
        }
        names.set(url, set);
    }
}

const isStub = s => s.startsWith('gi://') || s.startsWith('resource://');

export function resolve(specifier, context, next) {
    if (isStub(specifier))
        return { url: `pwstub:${specifier}`, shortCircuit: true };
    return next(specifier, context);
}

export function load(url, context, next) {
    if (!url.startsWith('pwstub:'))
        return next(url, context);
    const spec = url.slice('pwstub:'.length);
    const exports = [...(names.get(spec) ?? [])].filter(n => n !== 'default' && /^[A-Za-z_$][\w$]*$/.test(n));
    const source = [
        `const S = globalThis.__pwStub(${JSON.stringify(spec)});`,
        'export default S;',
        ...exports.map(n => `export const ${n} = S.${n};`),
    ].join('\n');
    return { format: 'module', source, shortCircuit: true };
}
