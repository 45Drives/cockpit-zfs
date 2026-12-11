import assert from 'node:assert/strict';
import test from 'node:test';
import { stripTypeScriptTypes } from 'node:module';
import { loadFunction, loadManagerMethod, sourceFor } from './source-loader.mjs';

test('dataset configuration permits unchanged protected mountpoints but rejects newly selected ones', async () => {
    const validation = stripTypeScriptTypes(sourceFor('utils/validation.ts').replace(/^export /gm, ''));
    const isValidMountpoint = new Function(`${validation}\nreturn isValidMountpoint;`)();
    const source = sourceFor('components/file-systems/FileSystemConfigModal.vue');
    const start = source.indexOf('const checkSizes = () => {');
    assert.ok(start >= 0);
    const code = stripTypeScriptTypes(source.slice(start, source.indexOf('\n}', start) + 2));
    for (const original of ['/', '/usr/local', '/tank/data']) {
        const properties = { quota: { raw: '', value: 'none' }, refreservation: { raw: '', value: 'none' }, compression: 'lz4' };
        const props = { filesystem: { mountpoint: original, properties: { ...properties, compression: 'off' } } };
        const config = { mountpoint: original, pool: 'tank', properties };
        const mountpointFeedback = { value: '' };
        const dependencies = {
            fileSystemConfig: { value: config }, props, isValidMountpoint, mountpointFeedback,
            quotaFeedback: { value: '' }, refreservationFeedback: { value: '' },
            pools: { value: [{ name: 'tank' }] },
        };
        const check = new Function(...Object.keys(dependencies), `${code}\nreturn checkSizes;`)(...Object.values(dependencies));
        assert.equal(check(), true, original);
        const updatedProperties = {};
        const changes = loadFunction('components/file-systems/FileSystemConfigModal.vue', 'checkForChanges', {
            props, updatedProperties, newChangesToFileSystem: { value: {} },
        });
        await changes(config);
        assert.equal(updatedProperties.compression, 'lz4');
        assert.ok(!Object.hasOwn(updatedProperties, 'mountpoint'));
        for (const mountpoint of ['/', '/usr/bin', '/tank/../etc', 'relative']) {
            if (mountpoint === original) continue;
            config.mountpoint = mountpoint;
            assert.equal(check(), false, `${original} -> ${mountpoint}`);
            assert.ok(mountpointFeedback.value);
        }
        for (const mountpoint of ['/srv/data', 'none', 'legacy']) {
            config.mountpoint = mountpoint;
            assert.equal(check(), true, mountpoint);
            assert.equal(mountpointFeedback.value, '');
        }
    }
});

const dependencies = {
    validateZfsName: name => assert.ok(name), ValueError: Error, unwrap: result => result,
    Command: class { constructor(argv) { this.argv = argv; } },
};
const reserve = loadManagerMethod('setPoolRefreservation', dependencies);
const create = loadManagerMethod('createPool', dependencies);

test('displayed reservation percentage uses the same usable dataset capacity', () => {
    const percentage = loadFunction('composables/loadData.ts', 'poolRefreservationPercent');
    assert.equal(percentage({ properties: { available: { parsed: 7000 }, used: { parsed: 4000 }, usedbyrefreservation: { parsed: 1000 }, refreservation: { parsed: 1000 } } }), 10);
    assert.equal(percentage(null), 0);
    assert.equal(percentage({ properties: {} }), 0);
});

function fixture(space = 'available\t7000\nused\t4000\nusedbyrefreservation\t1000\n') {
    const calls = [];
    const manager = { commandOptions: {}, formatVDevsArgv: () => ['/dev/fixture'],
        server: { execute: async command => {
            calls.push(command.argv);
            return { getStdout: () => command.argv[1] === 'get' ? space : '' };
        } },
    };
    manager.setPoolRefreservation = reserve.bind(manager);
    return { manager, calls };
}

test('pool creation reserves actual usable space independently of topology and auxiliary disk capacities', async () => {
    for (const type of ['mirror', 'raidz1', 'raidz2', 'raidz3']) {
        const { manager, calls } = fixture();
        await create.call(manager, { name: 'tank', vdevs: [{ type, disks: [{ capacity: '999999 GiB' }] }, { type: 'cache', disks: [{ capacity: '999999 GiB' }] }] }, { refreservationPercent: 10 });
        assert.equal(calls[0][0], 'zpool');
        assert.ok(!calls[0].some(arg => arg.startsWith('refreservation=')));
        assert.deepEqual(calls[1], ['zfs', 'get', '-Hp', '-o', 'property,value', 'available,used,usedbyrefreservation', 'tank']);
        assert.deepEqual(calls[2], ['zfs', 'set', 'refreservation=1000', 'tank']);
    }
});

test('zero reservation disables it without querying space; invalid percentages run no commands', async () => {
    const { manager, calls } = fixture();
    await reserve.call(manager, 'tank', 0);
    assert.deepEqual(calls, [['zfs', 'set', 'refreservation=none', 'tank']]);
    calls.length = 0;
    await assert.rejects(create.call(manager, { name: 'tank' }, { refreservationPercent: NaN }), /Invalid refreservation/);
    assert.deepEqual(calls, []);
});

test('failed post-create reservation warns that the pool exists and never destroys it', async () => {
    const { manager, calls } = fixture('available\tinvalid\n');
    const warnings = [];
    manager.onWarning = message => warnings.push(message);
    await create.call(manager, { name: 'tank', vdevs: [] }, { refreservationPercent: 10 });
    assert.equal(warnings.length, 1);
    assert.match(warnings[0], /Pool 'tank' was created, but the 10% space reservation could not be applied/);
    assert.match(warnings[0], /Invalid usable-space property 'available'/);
    assert.equal(calls.length, 2);
    assert.ok(!calls.some(argv => argv.includes('destroy')));
});
