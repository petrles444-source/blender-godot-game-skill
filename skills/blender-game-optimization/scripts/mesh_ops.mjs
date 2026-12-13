// Isolated bridge to the pinned meshoptimizer WASM package. No network or GLB writes.
import fs from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';

const [folder, action] = process.argv.slice(2);
const pkg = join(homedir(), '.local', 'share', 'tripo-tools', 'node_modules', 'meshoptimizer');
const read = file => fs.readFileSync(join(folder, file));
const write = (file, bytes) => fs.writeFileSync(join(folder, file), bytes, {flag: 'wx'});
if (JSON.parse(fs.readFileSync(join(pkg, 'package.json'))).version !== '1.3.0') throw Error('Check meshoptimizer version');
const {MeshoptDecoder: dec, MeshoptSimplifier: sim} = await import(pathToFileURL(join(pkg, 'index.js')).href);
if (action === 'decode') {
    await dec.ready;
    for (const [i, spec] of JSON.parse(read('views.json')).entries()) {
        const bytes = new Uint8Array(spec.count * spec.byteStride);
        dec.decodeGltfBuffer(bytes, spec.count, spec.byteStride, read(i+'.src'), spec.mode, spec.filter);
        write(i+'.raw', bytes);
    }
} else if (action === 'reduce') {
    await sim.ready;
    const input = JSON.parse(read('request.json'));
    const array = (name, Type) => {
        const data = read(name);
        return new Type(data.buffer, data.byteOffset, data.byteLength / Type.BYTES_PER_ELEMENT);
    };
    const [indices, error] = sim.simplifyWithAttributes(
        array('tri', Uint32Array), array('xyz', Float32Array), 3,
        array('attrs', Float32Array), input.weights.length, input.weights, array('lock', Uint8Array),
        input.count, input.error, ['LockBorder', 'PreserveFolds']);
    write('reduced', indices);
    write('cost', JSON.stringify(error));
} else throw Error('Unknown action');
