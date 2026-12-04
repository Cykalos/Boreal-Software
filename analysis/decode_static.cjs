// Outil d'analyse uniquement : n'exécute ni l'application du site ni ses appels HID.
// Seules la table de chaînes, sa rotation et son décodeur sont évalués en VM.
const fs = require('node:fs');
const vm = require('node:vm');
const definitions = {
  variable: ['_0x292f', '_0xf6c2'],
  deviceConfig: ['_0x3528', '_0x4745'],
  brandConfig: ['_0x3ba6', '_0x4c7d'],
  wmIndex: ['_0x5ae2', '_0x441b'],
  agreement: ['_0x3cd3', '_0x3ab6'],
  gamePadKey: ['_0xf017', '_0x3fa5'],
  language: ['_0x3418', '_0x4eb4'],
  clearCache: ['_0x340f', '_0x4087'],
};
function extractFunction(source, name) {
  let start = source.indexOf('function ' + name + '(');
  if (start < 0) throw Error('Fonction absente : ' + name);
  if (source.slice(start - 6, start) === 'async ') start -= 6;
  let depth = 0, quote = null, escape = false;
  for (let i = source.indexOf('{', start); i < source.length; i++) {
    const c = source[i];
    if (quote) {
      if (escape) escape = false;
      else if (c === '\\') escape = true;
      else if (c === quote) quote = null;
    } else if (c === "'" || c === '"' || c === '`') quote = c;
    else if (c === '{') depth++;
    else if (c === '}' && --depth === 0) return source.slice(start, i + 1);
  }
  throw Error('Fonction incomplète');
}
if (require.main === module) for (const [file, [decoder, table]] of Object.entries(definitions)) {
  const source = fs.readFileSync(`${__dirname}/site/${file}.min.js`, 'utf8');
  const rotate = source.match(new RegExp('\\(function\\([\\s\\S]*?\\}\\(' + table + ',0x[0-9a-f]+\\)'));
  if (!rotate) throw Error('Rotation absente : ' + file);
  const context = vm.createContext(Object.create(null), {codeGeneration: {strings: false, wasm: false}});
  vm.runInContext(extractFunction(source, decoder) + ';' + extractFunction(source, table) + ';' + rotate[0] + ')', context, {timeout: 3000});
  const aliases = new Set([decoder]);
  const assignments = [...source.matchAll(/(_0x[0-9a-f]+)\s*=\s*(_0x[0-9a-f]+)\b/g)];
  let changed;
  do {
    changed = false;
    for (const [, target, origin] of assignments) if (aliases.has(origin) && !aliases.has(target)) {
      aliases.add(target); changed = true;
    }
  } while (changed);
  let decoded = source.replace(/\b(_0x[0-9a-f]+)\((0x[0-9a-f]+)\)/g, (original, name, value) => {
    if (!aliases.has(name)) return original;
    return JSON.stringify(vm.runInContext(`${decoder}(${value})`, context, {timeout: 100}));
  });
  // Décodage littéral des échappements ASCII, sans évaluer de code du site.
  decoded = decoded.replace(/'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"/g, literal => {
    if (!literal.includes('\\x')) return literal;
    return JSON.stringify(vm.runInContext(literal, context, {timeout: 100}));
  });
  fs.writeFileSync(`${__dirname}/site/${file}.decoded.js`, decoded);
  console.log(file, 'aliases:', aliases.size, 'taille:', decoded.length);
}
module.exports = {extractFunction};
