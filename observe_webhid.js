/* À coller dans DevTools AVANT « Autoriser l'accès ». Observation uniquement. */
(() => {
  "use strict";
  if (globalThis.tryhardHidCapture) {
    throw new Error("Observateur déjà présent : exportez d'abord son journal. Ne pas réinstaller.");
  }
  if (!globalThis.HIDDevice || !navigator.hid) {
    throw new Error("WebHID absent de ce contexte : choisir la console de la page Tryhard (Chrome/Edge).");
  }
  const proto = HIDDevice.prototype;
  const began = performance.now();
  const created = new Date().toISOString();
  const events = [], devices = new Map(), listeners = new Map(), patches = [];
  let active = true, pending = 0, loggerErrors = 0, stoppedAt = null, hooksAtStop = null;
  const elapsed = () => Math.round((performance.now() - began) * 1000) / 1000;
  const hex = bytes => Array.from(bytes, b => b.toString(16).padStart(2, "0").toUpperCase()).join(" ");
  const safe = fn => { try { return fn(); } catch (_) { loggerErrors++; return null; } };
  const append = (kind, fields = {}) => {
    if (!active) return null;
    const entry = {seq: events.length + 1, utc: new Date().toISOString(), t_ms: elapsed(), kind, ...fields};
    events.push(entry);
    return entry;
  };
  function bytesOf(data) {
    // Respecte l'offset d'un DataView/TypedArray ; aucune modification du buffer.
    if (ArrayBuffer.isView(data)) return new Uint8Array(data.buffer, data.byteOffset, data.byteLength).slice();
    if (data instanceof ArrayBuffer) return new Uint8Array(data).slice();
    throw new TypeError("BufferSource non reconnu par l'observateur.");
  }
  function collectionInfo(list) {
    return Array.from(list || [], c => ({usagePage: c.usagePage, usage: c.usage,
      inputReportIds: Array.from(c.inputReports || [], r => r.reportId),
      outputReportIds: Array.from(c.outputReports || [], r => r.reportId),
      featureReportIds: Array.from(c.featureReports || [], r => r.reportId),
      children: collectionInfo(c.children)}));
  }
  function attach(device) {
    if (!active || !device || listeners.has(device)) return devices.get(device)?.id ?? null;
    const info = {id: devices.size + 1, vendorId: device.vendorId, productId: device.productId,
      productName: device.productName, openedWhenAttached: device.opened,
      collections: collectionInfo(device.collections)};
    devices.set(device, info);
    const onInput = event => safe(() => report(device, "IN", "inputreport", event.reportId, event.data));
    // Listener indépendant, conservé même si le site remplace oninputreport.
    device.addEventListener("inputreport", onInput, true);
    listeners.set(device, onInput);
    append("device_observed", {device: info.id});
    return info.id;
  }
  function report(device, direction, method, reportId, data, featureRaw = false) {
    const id = attach(device);
    const bytes = bytesOf(data);
    const validId = Number.isInteger(reportId) && reportId >= 0 && reportId <= 255;
    const payloadHex = hex(bytes);
    return append("report", {device: id, direction, method, reportId: validId ? reportId : null,
      payloadLength: bytes.length, payloadHex,
      // inputreport et send* excluent l'ID. Le retour GET_FEATURE est laissé brut.
      reportIdPrefixedHex: featureRaw || !validId ? null : (reportId ? hex([reportId]) + (payloadHex ? " " : "") : "") + payloadHex,
      dataConvention: featureRaw ? "raw_get_feature_result_id_may_be_present" : "webhid_payload_excludes_report_id"});
  }
  function patch(name, mode) {
    const descriptor = Object.getOwnPropertyDescriptor(proto, name);
    if (!descriptor || typeof descriptor.value !== "function") throw new Error(`Méthode WebHID absente : ${name}`);
    const original = descriptor.value;
    const wrapper = function (...args) {
      if (!active) return Reflect.apply(original, this, args);
      const receiver = this;
      const entry = safe(() => {
        const id = attach(receiver);
        return mode === "out" ? report(receiver, "OUT", name, args[0], args[1])
          : append("api_call", {device: id, method: name, requestedReportId: mode === "feature_in" ? args[0] : null});
      });
      if (entry) entry.outcome = "pending";
      let result;
      try {
        // Un seul appel, uniquement quand le SITE appelle cette méthode, mêmes this/arguments.
        result = Reflect.apply(original, receiver, args);
      } catch (error) {
        safe(() => { if (entry) Object.assign(entry, {outcome: "threw", settled_t_ms: elapsed(),
          error: {name: error.name, message: error.message}}); });
        throw error;
      }
      pending++;
      const finish = (outcome, value) => {
        pending--;
        safe(() => {
          if (entry) Object.assign(entry, {outcome, settled_t_ms: elapsed()});
          if (outcome === "fulfilled" && mode === "feature_in" && active) {
            report(receiver, "IN_FEATURE", name, args[0], value, true);
          } else if (outcome === "rejected" && entry) {
            entry.error = {name: value?.name, message: value?.message};
          }
        });
      };
      // Retourne la promesse originale ; aucune attente ajoutée avant l'appel natif.
      try { Promise.prototype.then.call(result, v => finish("fulfilled", v), e => finish("rejected", e)); }
      catch (_) { pending--; loggerErrors++; }
      return result;
    };
    Object.defineProperty(proto, name, {...descriptor, value: wrapper});
    patches.push({name, descriptor, wrapper});
  }
  const hooksIntact = () => patches.every(p => proto[p.name] === p.wrapper);
  const mark = label => append("marker", {label: String(label)});
  const onConnection = event => safe(() => {
    const id = attach(event.device);
    append("connection_event", {event: event.type, device: id});
  });
  const onClick = event => safe(() => {
    const target = event.target?.closest?.("#btnSearch, #btnApplyKey");
    if (target) mark(target.id === "btnSearch" ? "AUTORISER_CLIC" : "APPLIQUER_CLIC");
  });
  const api = {
    mark,
    status() {
      return {active, events: events.length, reports: events.filter(e => e.kind === "report").length,
        devices: devices.size, pendingCalls: pending, loggerErrors, hooksIntact: active ? hooksIntact() : hooksAtStop};
    },
    stop() {
      if (!active) return this.status();
      hooksAtStop = hooksIntact();
      mark("ARRET_CAPTURE");
      stoppedAt = new Date().toISOString();
      active = false;
      for (const [device, listener] of listeners) device.removeEventListener("inputreport", listener, true);
      navigator.hid.removeEventListener("connect", onConnection);
      navigator.hid.removeEventListener("disconnect", onConnection);
      document.removeEventListener("click", onClick, true);
      for (const p of patches) {
        if (proto[p.name] === p.wrapper) Object.defineProperty(proto, p.name, p.descriptor);
      }
      return this.status();
    },
    export() {
      return JSON.stringify({schema_version: 1, artifact_kind: "tryhard_webhid_observation", tool_version: "0.1.0",
        created_at_utc: created, stopped_at_utc: stoppedAt, exported_at_utc: new Date().toISOString(),
        page: location.origin + location.pathname, time_origin_ms: performance.timeOrigin,
        scripts: Array.from(document.scripts || [], s => s.src).filter(s => /wmIndex|agreement/.test(s)),
        status: this.status(), devices: Array.from(devices.values()), events,
        limits: ["Contexte JavaScript courant uniquement ; pas les autres frames, workers, onglets ou logiciels.",
          "Pas d'événements antérieurs à l'installation, d'URB ni de preuve de stockage permanent.",
          "OUT = appel du site, outcome = résultat API ; fulfilled n'est pas un ACK HID ni un commit.",
          "Instrumentation susceptible d'ajouter un faible coût et des microtâches d'observation.",
          "Aucun filtrage par opcode, report ID ou VID/PID ; aucun envoi spontané ni répétition.",
          "receiveFeatureReport n'est jamais déclenché ici ; seul un éventuel appel du site est observé."]}, null, 2);
    }
  };
  try {
    patch("open", "open");
    patch("sendReport", "out");
    patch("sendFeatureReport", "out");
    patch("receiveFeatureReport", "feature_in");
    navigator.hid.addEventListener("connect", onConnection);
    navigator.hid.addEventListener("disconnect", onConnection);
    document.addEventListener("click", onClick, true);
    Object.defineProperty(globalThis, "tryhardHidCapture", {value: api, configurable: true});
    mark("INSTALLE_AVANT_AUTORISATION");
    console.info("Observateur WebHID installé : aucun appareil ouvert, aucun rapport envoyé. Ne rechargez pas la page.");
  } catch (error) {
    api.stop();
    throw error;
  }
})();
