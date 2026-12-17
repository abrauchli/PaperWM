import GLib from 'gi://GLib';

// own branch only (not for PRs): the git state of the checkout this code was
// loaded from. The installed extension is a symlink to the checkout, so the
// code that runs is whatever HEAD was when gnome-shell imported the modules;
// read it once, at that import, not at enable() (which a lock screen repeats).

function read() {
    try {
        const dir = GLib.path_get_dirname(GLib.filename_from_uri(import.meta.url)[0]);
        const [, out, , status] = GLib.spawn_sync(dir,
            ['git', 'status', '--porcelain=v2', '--branch', '--untracked-files=no'],
            null, GLib.SpawnFlags.SEARCH_PATH, null);
        if (status !== 0)
            return null;
        const lines = new TextDecoder().decode(out).split('\n').filter(l => l);
        const header = key => lines.find(l => l.startsWith(`# branch.${key} `))
            ?.slice(`# branch.${key} `.length);
        return {
            commit: header('oid'),
            branch: header('head'),
            // tracked files that differ from the commit were loaded too
            dirty: lines.some(l => !l.startsWith('#')),
        };
    } catch (e) {
        return null;
    }
}

export const gitVersion = read();

export function describe() {
    const v = gitVersion;
    if (!v?.commit)
        return 'git version unknown';
    return `${v.branch} @ ${v.commit}${v.dirty ? ' (dirty)' : ''}`;
}
