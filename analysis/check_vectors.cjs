// Vérification des fonctions du site dans une VM isolée avec transport fictif.
// Aucune bibliothèque HID, aucun accès réseau et aucun périphérique réel.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const {extractFunction} = require('./decode_static.cjs');
const source = fs.readFileSync(`${__dirname}/site/agreement.decoded.js`, 'utf8');
const names = ['initInfo', 'initKeyValue', 'setKeyValue', 'setFnKeyValue', 'initPresetProfileIndex'];
const context = vm.createContext(Object.create(null), {codeGeneration: {strings: false, wasm: false}});
vm.runInContext(`
const _0x420f12 = () => undefined;
const console = {log() {}};
let frames = [], waitCount = 0, isInitInfo = false, isInitKeyValue = false;
let curDevice = {keys: [], product: 'SYNTHETIQUE', pid: 0xc365};
let recKeys = new Map(), fnKeys = new Map(), defUsedMacro = new Map(), fnUsedMacro = new Map();
let cacheRecKeys, cacheFnKeys, hasRotaryKnob = false;
const getKnobSlotKeys = () => [];
const findFixedKey = () => null;
const hidDevice = {async sendReport(reportId, data) {
  frames.push({reportId, payload: Array.from(data)});
  isInitInfo = true; isInitKeyValue = true;
}};
` + names.map(name => extractFunction(source, name)).join('\n'), context, {timeout: 1000});
async function invoke(expression) {
  vm.runInContext('frames = [];', context);
  await vm.runInContext(expression, context, {timeout: 1000});
  return JSON.parse(vm.runInContext('JSON.stringify(frames)', context));
}
(async () => {
  const vectors = {};
  for (const [name, call, prefix] of [
    ['capabilities', 'initInfo()', [1]],
    ['read_default', 'initKeyValue("default")', [0x18, 0x80]],
    ['read_fn', 'initKeyValue("fn")', [0x18, 0x82]],
    ['read_preset', 'initPresetProfileIndex()', [0x21, 0, 0, 0, 0, 0x11]],
  ]) {
    const result = await invoke(call);
    assert.equal(result.length, 1);
    assert.equal(result[0].reportId, 1);
    assert.equal(result[0].payload.length, 63);
    assert.deepEqual(result[0].payload.slice(0, prefix.length), prefix);
    assert.ok(result[0].payload.slice(prefix.length).every(byte => byte === 0));
    vectors[name] = result;
  }
  vm.runInContext(`
    curDevice.keys = [{index: 50, code: 'KeyA', name: 'A', code1: 0, hidCode: 4, code3: 0, code4: 0}];
    recKeys.set(50, {code1: 0, hidCode: 5, code3: 0, code4: 0});
    fnKeys.set(50, {code1: 0, hidCode: 6, code3: 0, code4: 0});
  `, context);
  for (const [name, call, layer, usage] of [
    ['write_default_synthetic', 'setKeyValue()', 0, 5],
    ['write_fn_synthetic', 'setFnKeyValue()', 2, 6],
  ]) {
    const result = await invoke(call);
    assert.equal(result.length, 10);
    const table = [];
    for (const [page, frame] of result.entries()) {
      assert.equal(frame.reportId, 1);
      assert.equal(frame.payload.length, 63);
      const length = page < 9 ? 56 : 24;
      assert.deepEqual(frame.payload.slice(0, 5), [0x18, layer, 0, page, length]);
      assert.ok(frame.payload.slice(5 + length).every(byte => byte === 0));
      table.push(...frame.payload.slice(5, 5 + length));
    }
    assert.equal(table.length, 528);
    assert.equal(table[4 * 50 + 1], usage);
    assert.equal(table.filter(byte => byte !== 0).length, 1);
    vectors[name] = result;
  }
  fs.writeFileSync(`${__dirname}/synthetic_vectors.json`, JSON.stringify({
    provenance: 'Fonctions du site avec transport fictif. Ni capture USB, ni configuration du clavier réel.',
    vectors,
  }, null, 2) + '\n');
  process.stdout.write('6 scénarios vérifiés, dont 2 tables de 10 trames. Aucun accès HID.\n');
})().catch(error => {console.error(error); process.exitCode = 1;});
