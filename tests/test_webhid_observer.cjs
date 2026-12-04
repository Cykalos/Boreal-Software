/* Tests dans des contextes JavaScript fictifs : jamais de navigateur ou clavier. */
const {test} = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const source = fs.readFileSync(path.join(__dirname, "..", "observe_webhid.js"), "utf8");

function realm() {
  let ticks = 0;
  const ctx = vm.createContext({console: {info() {}}, performance: {timeOrigin: 1000, now: () => ++ticks / 10}});
  vm.runInContext(`
    class FakeTarget {
      constructor() { this.listeners = new Map(); }
      addEventListener(type, fn) {
        if (!this.listeners.has(type)) this.listeners.set(type, new Set());
        this.listeners.get(type).add(fn);
      }
      removeEventListener(type, fn) { this.listeners.get(type)?.delete(fn); }
      emit(type, fields = {}) {
        const event = {type, ...fields};
        for (const fn of this.listeners.get(type) || []) fn.call(this, event);
        this["on"+type]?.call(this, event);
      }
    }
    globalThis.calls = [];
    class HIDDevice extends FakeTarget {
      constructor() {
        super(); this.vendorId = 0x2e3c; this.productId = 0xc365;
        this.productName = "Gaming Keyboard"; this.opened = false;
        this.collections = [{usagePage: 0xff1b, usage: 0x91,
          inputReports: [{reportId: 1}], outputReports: [{reportId: 1}], featureReports: [], children: []}];
      }
      open(...args) {
        calls.push({name: "open", receiver: this, args}); this.opened = true;
        if (this.earlyInput) this.emit("inputreport", {device: this, reportId: 1, data: new DataView(Uint8Array.of(0x0d).buffer)});
        return this.lastPromise = Promise.resolve();
      }
      sendReport(...args) {
        calls.push({name: "sendReport", receiver: this, args});
        if (this.throwError) throw this.throwError;
        return this.lastPromise = this.rejectError ? Promise.reject(this.rejectError) : Promise.resolve();
      }
      sendFeatureReport(...args) {
        calls.push({name: "sendFeatureReport", receiver: this, args});
        return this.lastPromise = Promise.resolve();
      }
      receiveFeatureReport(...args) {
        calls.push({name: "receiveFeatureReport", receiver: this, args});
        return this.lastPromise = Promise.resolve(new DataView(Uint8Array.of(1, 0xaa, 0xbb).buffer));
      }
      close() { calls.push({name: "close"}); }
      forget() { calls.push({name: "forget"}); }
    }
    globalThis.HIDDevice = HIDDevice;
    globalThis.originals = Object.fromEntries(["open","sendReport","sendFeatureReport","receiveFeatureReport"]
      .map(name => [name, Object.getOwnPropertyDescriptor(HIDDevice.prototype, name)]));
    globalThis.navigator = {hid: new FakeTarget()};
    navigator.hid.requestDevice = () => { throw new Error("Demande autonome interdite dans ce test"); };
    navigator.hid.getDevices = () => { throw new Error("Énumération autonome interdite dans ce test"); };
    globalThis.document = new FakeTarget();
    document.scripts = [{src: "https://tryhard-software.com/js/wmIndex.min.js?v=1"}];
    globalThis.location = {origin: "https://tryhard-software.com", pathname: "/"};
    globalThis.device = new HIDDevice();
  `, ctx);
  vm.runInContext(source, ctx);
  return {ctx, run: code => vm.runInContext(code, ctx), data: () => JSON.parse(ctx.tryhardHidCapture.export())};
}

test("installation, marqueurs, export et arrêt n'effectuent aucun appel HID", () => {
  const h = realm();
  h.ctx.tryhardHidCapture.mark("TEST_LOCAL");
  assert.equal(h.ctx.calls.length, 0);
  const before = h.data();
  assert.equal(before.events[0].label, "INSTALLE_AVANT_AUTORISATION");
  assert.equal(before.status.hooksIntact, true);
  h.ctx.tryhardHidCapture.stop();
  h.ctx.tryhardHidCapture.stop();
  assert.equal(h.ctx.calls.length, 0);
  assert.equal(h.data().status.active, false);
});

test("sendReport délègue exactement une fois, mêmes this et buffer, même promesse", async () => {
  const h = realm();
  const p = h.run(`globalThis.buffer = Uint8Array.of(0x18, 0, 0, 7);
    device.sendReport(1, buffer)`);
  assert.equal(p, h.ctx.device.lastPromise);
  assert.equal(h.ctx.calls.length, 1);
  assert.equal(h.ctx.calls[0].receiver, h.ctx.device);
  assert.equal(h.ctx.calls[0].args[1], h.ctx.buffer);
  await p;
  const row = h.data().events.find(e => e.kind === "report");
  assert.equal(row.payloadHex, "18 00 00 07");
  assert.equal(row.reportIdPrefixedHex, "01 18 00 00 07");
  assert.equal(row.outcome, "fulfilled");
  assert.ok(row.utc.endsWith("Z"));
  assert.equal(typeof row.t_ms, "number");
  assert.equal(row.direction, "OUT");
  assert.equal(row.reportId, 1);
  assert.equal(h.data().status.pendingCalls, 0);
  assert.equal(h.data().status.loggerErrors, 0);
});

test("copie les offsets DataView et les buffers avant mutation", async () => {
  const h = realm();
  await h.run(`globalThis.raw = Uint8Array.of(0xee, 0x18, 0x02, 0x03, 0xff);
    globalThis.view = new DataView(raw.buffer, 1, 3); device.sendReport(1, view)`);
  h.ctx.raw.fill(0);
  assert.equal(h.data().events.find(e => e.kind === "report").payloadHex, "18 02 03");
  await h.run(`device.sendReport(1, Uint8Array.of(0xaa, 0xbb).buffer)`);
  assert.equal(h.data().events.filter(e => e.kind === "report")[1].payloadHex, "AA BB");
});

test("écoute les premiers IN dès open et résiste au remplacement de oninputreport", async () => {
  const h = realm();
  await h.run(`device.earlyInput = true; device.open()`);
  h.run(`globalThis.pageInputs = 0; device.oninputreport = () => { pageInputs++; };
    device.oninputreport = () => { pageInputs += 2; };
    device.emit("inputreport", {device, reportId: 1, data: new DataView(Uint8Array.of(0x18, 0x80).buffer)});`);
  assert.equal(h.ctx.pageInputs, 2);
  const rows = h.data().events.filter(e => e.kind === "report");
  assert.equal(rows.length, 2);
  assert.equal(rows[0].payloadHex, "0D");
  assert.equal(rows[1].payloadHex, "18 80");
  assert.ok(rows.every(e => e.direction === "IN"));
});

test("inputreport est capturé une fois, même après plusieurs appels sortants", async () => {
  const h = realm();
  await h.run(`device.open()`);
  await h.run(`device.sendReport(1, Uint8Array.of(0x18))`);
  await h.run(`device.sendReport(1, Uint8Array.of(0x18))`);
  h.run(`device.emit("inputreport", {device, reportId: 1, data: new DataView(Uint8Array.of(0x18).buffer)})`);
  assert.equal(h.data().events.filter(e => e.direction === "IN").length, 1);
  assert.equal(h.data().events.filter(e => e.direction === "OUT").length, 2);
});

test("sendFeatureReport et GET_FEATURE ne sont déclenchés que par le site simulé", async () => {
  const h = realm();
  const send = h.run(`device.sendFeatureReport(1, Uint8Array.of(0x41))`);
  assert.equal(send, h.ctx.device.lastPromise);
  await send;
  const get = h.run(`device.receiveFeatureReport(1)`);
  assert.equal(get, h.ctx.device.lastPromise);
  await get;
  const rows = h.data().events.filter(e => e.kind === "report");
  assert.equal(rows[0].method, "sendFeatureReport");
  assert.equal(rows[0].direction, "OUT");
  assert.equal(rows[1].direction, "IN_FEATURE");
  assert.equal(rows[1].payloadHex, "01 AA BB");
  assert.equal(rows[1].reportIdPrefixedHex, null);
  assert.equal(h.ctx.calls.length, 2);
});

test("conserve les erreurs natives synchrones et les rejets, sans reprise", async () => {
  const h = realm();
  h.run(`device.throwError = new Error("synchrone")`);
  assert.throws(() => h.run(`device.sendReport(1, Uint8Array.of(0x18))`), e => e === h.ctx.device.throwError);
  h.run(`device.throwError = null; device.rejectError = new Error("rejet")`);
  const p = h.run(`device.sendReport(1, Uint8Array.of(0x18))`);
  await assert.rejects(p, e => e === h.ctx.device.rejectError);
  const rows = h.data().events.filter(e => e.kind === "report");
  assert.deepEqual(rows.map(e => e.outcome), ["threw", "rejected"]);
  assert.equal(h.ctx.calls.length, 2);
});

test("marque les vrais clics sans les déclencher et restaure les prototypes à stop", async () => {
  const h = realm();
  h.run(`document.emit("click", {target: {closest: () => ({id: "btnApplyKey"})}})`);
  await h.run(`device.sendReport(1, Uint8Array.of(0x18))`);
  const oldLength = h.data().events.length;
  assert.ok(h.data().events.findIndex(e => e.label === "APPLIQUER_CLIC") <
            h.data().events.findIndex(e => e.kind === "report"));
  h.ctx.tryhardHidCapture.stop();
  for (const [name, descriptor] of Object.entries(h.ctx.originals)) {
    assert.equal(h.ctx.HIDDevice.prototype[name], descriptor.value);
  }
  await h.run(`device.sendReport(1, Uint8Array.of(0x18))`);
  h.run(`device.emit("inputreport", {device, reportId: 1, data: new DataView(Uint8Array.of(0x18).buffer)})`);
  assert.equal(h.data().events.length, oldLength+1); // Seulement le marqueur d'arrêt.
  assert.equal(h.ctx.calls.length, 2);
});

test("une réinstallation est refusée et ne détruit pas le journal", () => {
  const h = realm();
  const before = h.data().events.length;
  assert.throws(() => vm.runInContext(source, h.ctx), /déjà présent/);
  assert.equal(h.data().events.length, before);
  assert.equal(h.ctx.calls.length, 0);
});

test("aucun filtre de PID, opcode ou report ID et ID zéro sans préfixe inventé", async () => {
  const h = realm();
  await h.run(`device.vendorId = 1; device.productId = 2; device.sendReport(0, Uint8Array.of(0x55))`);
  const row = h.data().events.find(e => e.kind === "report");
  assert.equal(row.reportId, 0);
  assert.equal(row.payloadHex, "55");
  assert.equal(row.reportIdPrefixedHex, "55");
  assert.equal(h.data().devices[0].productId, 2);
});

test("une erreur de copie du journal n'empêche pas la délégation native unique", async () => {
  const h = realm();
  await h.run(`globalThis.invalidBuffer = {}; device.sendReport(1, invalidBuffer)`);
  assert.equal(h.ctx.calls.length, 1);
  assert.equal(h.ctx.calls[0].args[1], h.ctx.invalidBuffer);
  assert.equal(h.data().status.loggerErrors, 1);
  assert.equal(h.data().status.pendingCalls, 0);
});

test("un prototype changé par un tiers est signalé et n'est pas écrasé à l'arrêt", () => {
  const h = realm();
  h.run(`globalThis.thirdParty = function() {}; HIDDevice.prototype.sendReport = thirdParty;`);
  assert.equal(h.data().status.hooksIntact, false);
  h.ctx.tryhardHidCapture.stop();
  assert.equal(h.ctx.HIDDevice.prototype.sendReport, h.ctx.thirdParty);
  assert.equal(h.data().status.hooksIntact, false);
});
