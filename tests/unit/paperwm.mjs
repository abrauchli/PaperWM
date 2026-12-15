// Import PaperWM as the extension does (through imports.js, avoiding cycle-order
// differences) and enable Settings with the schema's default values.
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const repo = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
export const PaperWM = await import(join(repo, 'imports.js'));

// Minimal Gio.Settings stand-in serving <default> values from the gschema XML
function schemaDefaults() {
    const xml = readFileSync(join(repo, 'schemas', 'org.gnome.shell.extensions.paperwm.gschema.xml'), 'utf8');
    const defaults = {};
    for (const [, attrs, body] of xml.matchAll(/<key([^>]*)>([\s\S]*?)<\/key>/g)) {
        const name = attrs.match(/name="([^"]+)"/)?.[1];
        const def = body.match(/<default>([\s\S]*?)<\/default>/)?.[1];
        if (name && def !== undefined)
            defaults[name] = parseGVariantText(def.trim().replace(/^<!\[CDATA\[([\s\S]*)\]\]>$/, '$1'));
    }
    return defaults;
}

function parseGVariantText(text) {
    const t = text.replace(/^@\w+\s+/, '');
    if (t === 'true' || t === 'false')
        return t === 'true';
    // single-quoted strings -> JSON strings
    const json = t.replace(/'((?:[^'\\]|\\.)*)'/g, (_, s) => JSON.stringify(s.replace(/\\'/g, "'")));
    try {
        return JSON.parse(json);
    } catch {
        return t;
    }
}

export function fakeSettings(overrides = {}) {
    const values = { ...schemaDefaults(), ...overrides };
    return {
        get_value: key => ({ deep_unpack: () => values[key], unpack: () => values[key] }),
        connect: () => 0,
        disconnect: () => {},
        values,
    };
}

export function enableSettings(overrides = {}) {
    const settings = fakeSettings(overrides);
    PaperWM.Settings.enable({ getSettings: () => settings });
    return settings;
}
