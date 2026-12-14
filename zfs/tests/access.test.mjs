import assert from 'node:assert/strict';
import test from 'node:test';
import { readFileSync } from 'node:fs';
import { compileScript, parse } from '@vue/compiler-sfc';
import ts from 'typescript';
import * as Vue from 'vue';

function mountApp(permission) {
    let storageMounts = 0;
    let notificationLoads = 0;
    const slot = { render() { return this.$slots.default?.(); } };
    const modules = {
        vue: Vue,
        '@45drives/houston-common-ui': { HoustonAppContainer: slot },
        './components/common/Navigation.vue': slot,
        './views/ZFS.vue': { mounted() { storageMounts++; }, render: () => Vue.h('div', 'Storage loaded') },
        './store/notification': { notificationStore: {
            countMissedNotifications: async () => { notificationLoads++; },
            fetchMissedNotifications: async () => {},
        } },
        './components/notification/Notification.vue': slot,
    };
    const source = readFileSync(new URL('../src/App.vue', import.meta.url), 'utf8');
    const { descriptor } = parse(source);
    const compiled = compileScript(descriptor, { id: 'access-test', inlineTemplate: true });
    const code = ts.transpileModule(compiled.content, {
        compilerOptions: { module: ts.ModuleKind.CommonJS, esModuleInterop: true },
    }).outputText;
    const exports = {};
    new Function('require', 'exports', 'cockpit', '__APP_VERSION__', code)(
        name => { assert.ok(name in modules, name); return modules[name]; }, exports,
        { permission: () => permission }, 'test',
    );
    const node = (type, text = '') => ({ type, text, children: [], parent: null });
    const renderer = Vue.createRenderer({
        createElement: node, createText: text => node('text', text), createComment: text => node('comment', text),
        setText: (node, text) => { node.text = text; },
        setElementText: (node, text) => { node.text = text; node.children = []; },
        patchProp() {}, parentNode: node => node.parent,
        nextSibling: node => node.parent?.children[node.parent.children.indexOf(node) + 1],
        insert(node, parent, anchor) {
            if (node.parent) node.parent.children.splice(node.parent.children.indexOf(node), 1);
            node.parent = parent;
            const index = anchor ? parent.children.indexOf(anchor) : -1;
            parent.children.splice(index < 0 ? parent.children.length : index, 0, node);
        },
        remove(node) { node.parent.children.splice(node.parent.children.indexOf(node), 1); node.parent = null; },
    });
    const root = node('root');
    const app = renderer.createApp(exports.default);
    app.mount(root);
    const text = node => (node.type === 'comment' ? '' : node.text) + node.children.map(text).join('');
    return { app, text: () => text(root), mounts: () => storageMounts, notifications: () => notificationLoads };
}

test('real app gates ZFS and notifications on resolved Cockpit permission, not admin group membership', async () => {
    const listeners = new Set();
    const permission = {
        allowed: null,
        addEventListener(event, callback) { assert.equal(event, 'changed'); listeners.add(callback); },
        removeEventListener(event, callback) { assert.equal(event, 'changed'); listeners.delete(callback); },
    };
    const app = mountApp(permission);
    try {
        assert.match(app.text(), /Checking administrative access/);
        const change = async allowed => {
            permission.allowed = allowed;
            listeners.forEach(callback => callback());
            await Vue.nextTick();
        };
        await change(false);
        assert.match(app.text(), /Administrative access required/);
        assert.equal(app.mounts(), 0);
        assert.equal(app.notifications(), 0);
        await change(true);
        assert.match(app.text(), /Storage loaded/);
        assert.equal(app.mounts(), 1);
        assert.equal(app.notifications(), 1);
        await change(false);
        assert.match(app.text(), /Administrative access required/);
        assert.doesNotMatch(app.text(), /Storage loaded/);
    } finally {
        app.app.unmount();
    }
    assert.equal(listeners.size, 0);
});
