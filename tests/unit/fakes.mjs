// Fake Meta objects for unit tests: plain JS with just what the code under test reads.
import Meta from 'gi://Meta';
import { PaperWM } from './paperwm.mjs';

const { Tiling } = PaperWM;

export class FakeWorkspace {
    constructor(index, windows = []) {
        this._index = index;
        this.windows = windows;
    }

    index() {
        return this._index;
    }

    list_windows() {
        return this.windows;
    }
}

let seq = 0;
export function fakeWindow(props = {}) {
    const w = {
        title: `win${++seq}`,
        window_type: Meta.WindowType.NORMAL,
        workspace: null,
        sticky: false,
        above: false,
        minimized: false,
        fullscreen: false,
        closed: false,
        calls: [],
        get_workspace() {
            return this.workspace;
        },
        is_on_all_workspaces() {
            return this.sticky;
        },
        get_compositor_private() {
            return this.closed ? null : {};
        },
        get_transient_for() {
            return null;
        },
        is_above() {
            return this.above;
        },
        make_above() {
            this.above = true;
            this.calls.push('make_above');
        },
        unmake_above() {
            this.above = false;
            this.calls.push('unmake_above');
        },
        get_frame_rect() {
            return { x: 0, y: 0, width: 400, height: this.height ?? 300 };
        },
        ...props,
    };
    return w;
}

/** A real Tiling.Space (prototype and Array behaviour) without its GNOME constructor. */
export function fakeSpace(workspace, columns = [], props = {}) {
    const space = Reflect.construct(Array, [], Tiling.Space);
    columns.forEach(c => space.push(c));
    space._floating = [];
    space.workspace = workspace;
    space.width = 1920;
    space.added = [];
    // Record instead of building clones and signals
    space.addWindow = function (w, index, row) {
        this.added.push([w, index, row]);
        if (row !== undefined && this[index])
            this[index].splice(row, 0, w);
        else
            this.splice(index, 0, [w]);
        return true;
    };
    return Object.assign(space, props);
}

/** A real Tiling.Spaces map without its constructor. */
export function fakeSpaces(...spaceList) {
    const spaces = Reflect.construct(Map, [], Tiling.Spaces);
    spaceList.forEach(s => spaces.set(s.workspace, s));
    return spaces;
}
