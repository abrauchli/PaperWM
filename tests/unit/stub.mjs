// Permissive stand-ins for GNOME Shell APIs (gi:// typelibs, resource:// shell
// modules, the `global` object) so PaperWM's modules can be imported under Node.
//
// stub(path) returns a cached Proxy for each property path: any property read
// gives another stub, calls and `new` work, classes can extend it, and the same
// path always yields the same object, so enum comparisons such as
// `w.window_type === Meta.WindowType.NORMAL` behave. Tests set real values on a
// stub (`display.get_tab_list = () => []`); those overrides win over the default.

const cache = new Map();

export function stub(path, overrides = {}) {
    if (cache.has(path)) {
        const existing = cache.get(path);
        Object.assign(existing.__overrides, overrides);
        return existing.proxy;
    }
    const values = new Map(Object.entries(overrides));
    const target = function () {};
    target.prototype = {};
    const proxy = new Proxy(target, {
        get(t, key) {
            if (key === '__overrides')
                return overridesView;
            if (values.has(key))
                return values.get(key);
            if (key === 'prototype')
                return t.prototype;
            if (key === 'then')
                return undefined; // not a thenable: `await stub` must not hang
            if (key === Symbol.toPrimitive)
                return hint => hint === 'number' ? 0 : `[stub ${path}]`;
            if (typeof key === 'symbol')
                return t[key];
            return stub(`${path}.${key}`);
        },
        set(t, key, value) {
            values.set(key, value);
            return true;
        },
        deleteProperty(t, key) {
            values.delete(key);
            return true;
        },
        apply() {
            return stub(`${path}()`);
        },
        construct(t, args, newTarget) {
            // keep the subclass prototype chain (class Foo extends St.Widget)
            return Reflect.construct(t, [], newTarget);
        },
    });
    const overridesView = new Proxy({}, {
        set(_, key, value) {
            values.set(key, value);
            return true;
        },
    });
    cache.set(path, { proxy, __overrides: overridesView });
    return proxy;
}

// Behaviour some modules rely on at import time
stub('gi://GObject', {
    // GObject.registerClass([meta,] klass) must return the class itself
    registerClass: (a, b) => b ?? a,
});
