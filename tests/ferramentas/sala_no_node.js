// A SALA DE CONTROLE INTEIRA NO NODE, COM UM NAVEGADOR DE MENTIRA (27/12/2026).
//
// Os testes de antes recortam uma função do template e dublam o resto: provam a regra, não a ligação. A aba Ocorrências da
// usina passou a ser feita com as peças do feed da visão geral, e o que podia dar errado era justamente a ligação (o clique
// que não acha a linha, a lista da usina que contamina a do feed, o botão no lugar errado). Aqui roda o script todo, na
// ordem em que a página o carrega, e o roteiro do teste clica no que a tela desenhou.
//
// uso: node sala_no_node.js <entrada.json>
//   {pagina: a página montada pelo Jinja, com os includes dela; agora: "2026-12-27T16:00:00"; grava: true|false (o
//    window.gcEu); rotas: {"/api/entrada/tempo-real": corpo, ...} (vale a chave mais comprida contida no endereço);
//    roteiro: "js"}
// O roteiro roda DENTRO da página (enxerga SEL, ABA, abrirUsina...) e devolve o que quer provar, em JSON. Tem à mão:
// acha(seletor, quadro), clica(seletor, i, quadro), espera(ms), texto(quadro), PEDIDOS (tudo o que a tela pediu, com o
// corpo) e ROTAS (troca a resposta no meio do roteiro; a função recebe endereço, corpo e método e pode ser uma promessa, a
// fonte lenta). Nenhum pedido sai da máquina: o endereço sem rota responde 404.
"use strict";
const vm = require("vm"), fs = require("fs");
const E = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));

const camelo = s => s.replace(/-([a-z])/g, (m, c) => c.toUpperCase());
const limpa = s => s.replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
const VAZIAS = new Set(["input", "br", "img", "hr", "path", "line", "circle", "rect", "polyline", "use"]);

// um seletor simples (tag, #id, .classe, [atributo], [atributo="valor"]), com vírgula; o que tem combinador não casa
function casa(no, sel) {
  return sel.split(",").some(p => { p = p.trim();
    if (!p || /[\s>+~:]/.test(p.replace(/\[[^\]]*\]/g, ""))) return false;
    const tag = /^[a-z][\w-]*/i.exec(p); if (tag && tag[0].toLowerCase() !== no.tagName.toLowerCase()) return false;
    const semAt = p.replace(/\[[^\]]*\]/g, ""), id = /#([\w-]+)/.exec(semAt); if (id && id[1] !== no.id) return false;
    if (![...semAt.matchAll(/\.([\w-]+)/g)].every(m => no.classes.includes(m[1]))) return false;
    return [...p.matchAll(/\[([\w-]+)(?:="([^"]*)")?\]/g)].every(m => m[1] in no.atrib && (m[2] === undefined || no.atrib[m[1]] === m[2])); }); }
function novoNo(tag, atrib, pai) {
  const no = {tagName: tag.toUpperCase(), atrib, pai, filhos: [], id: atrib.id || "", classes: (atrib.class || "").split(/\s+/).filter(Boolean), dataset: {}, style: {}, disabled: "disabled" in atrib, value: atrib.value || ""};
  Object.keys(atrib).forEach(k => { if (k.startsWith("data-")) no.dataset[camelo(k.slice(5))] = atrib[k]; });
  no.matches = s => casa(no, s); no.closest = s => { for (let n = no; n; n = n.pai) if (casa(n, s)) return n; return null; };
  no.classList = {contains: c => no.classes.includes(c), add() {}, remove() {}, toggle() {}};
  no.getAttribute = k => k in no.atrib ? no.atrib[k] : null; no.contains = n => { for (; n; n = n.pai) if (n === no) return true; return false; };
  Object.defineProperty(no, "texto", {get: () => no.filhos.map(f => typeof f === "string" ? f : f.texto).join("")});
  Object.defineProperty(no, "parentNode", {get: () => no.pai});
  ["focus", "blur", "select", "scrollIntoView", "setAttribute", "removeAttribute", "addEventListener", "setSelectionRange"].forEach(k => { no[k] = () => {}; });
  no.querySelector = s => todos(no, s)[0] || null; no.querySelectorAll = s => todos(no, s);
  return no; }
function todos(no, sel) { const out = []; no.filhos.forEach(f => { if (typeof f === "string") return; if (casa(f, sel)) out.push(f); out.push(...todos(f, sel)); }); return out; }
function leHtml(html, raiz) { let at = raiz;
  const rx = /<!--[\s\S]*?-->|<\/([a-zA-Z][\w-]*)\s*>|<([a-zA-Z][\w-]*)((?:"[^"]*"|'[^']*'|[^"'>])*)>|([^<]+)|</g;
  for (const m of String(html).matchAll(rx)) {
    if (m[1]) { let n = at; while (n && n !== raiz && n.tagName !== m[1].toUpperCase()) n = n.pai; if (n && n !== raiz) at = n.pai; continue; }
    if (m[2]) { const atrib = {}; for (const a of m[3].matchAll(/([^\s=\/]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g)) atrib[a[1].toLowerCase()] = limpa(a[2] ?? a[3] ?? a[4] ?? "");
      const n = novoNo(m[2], atrib, at); at.filhos.push(n); if (!VAZIAS.has(m[2].toLowerCase()) && !/\/$/.test(m[3])) at = n; continue; }
    if (m[4]) at.filhos.push(limpa(m[4])); }
  return raiz; }

// os elementos que a página já traz prontos (os `id` do HTML dela): quem não está lá é null, como no navegador
const corpoHtml = E.pagina.slice(E.pagina.indexOf("<body"));
const ELS = {};
function elemento(id) { const n = novoNo("div", {id}, null); n.innerHTML = ""; n.textContent = ""; n.children = n.childNodes = []; n.hidden = false; n.offsetHeight = n.offsetWidth = 0;
  n.style = {setProperty() {}, removeProperty() {}}; n.contentWindow = {postMessage() {}}; n.firstChild = null;
  n.querySelector = () => null; n.querySelectorAll = () => []; n.appendChild = n.insertBefore = n.remove = n.click = () => {};
  n.insertAdjacentHTML = (onde, h) => { n.innerHTML = onde === "afterbegin" ? h + n.innerHTML : n.innerHTML + h; };
  n.getBoundingClientRect = () => ({top: 0, left: 0, width: 0, height: 0, right: 0, bottom: 0});
  return n; }
corpoHtml.replace(/<script>[\s\S]*?<\/script>/g, "").replace(/\sid="([\w-]+)"/g, (m, id) => { ELS[id] = ELS[id] || elemento(id); return m; });

const OUVE = {}, PEDIDOS = [], ouvir = (t, f) => { (OUVE[t] = OUVE[t] || []).push(f); };
const pagina = id => leHtml(ELS[id].innerHTML, novoNo("div", {id}, null));
const doc = Object.assign(elemento("documento"), {getElementById: id => ELS[id] || null, addEventListener: ouvir, activeElement: null, hidden: false, cookie: "",
  documentElement: elemento("html"), body: elemento("body"), createElement: () => elemento(""),
  querySelector: s => acha(s)[0] || null, querySelectorAll: s => acha(s)});
// o que a tela desenhou, no quadro `id` (ou em todos)
const acha = (sel, id) => (id ? [id] : Object.keys(ELS)).flatMap(k => todos(pagina(k), sel));
const evento = (tipo, alvo) => { const e = {target: alvo, preventDefault() {}, stopPropagation() {}, key: "", clientX: 0, clientY: 0}; (OUVE[tipo] || []).forEach(f => f(e)); };
const clica = (sel, i, id) => { const n = acha(sel, id)[i || 0]; if (!n) throw new Error("não achei para clicar: " + sel); evento("click", n); };
const espera = ms => new Promise(r => setTimeout(r, ms || 0));

// o relógio fica parado em `agora`; as voltas de minutos da tela não rodam, só as esperas curtas (a que aguarda uma leitura)
const T0 = new Date(E.agora).getTime();
class Dia extends Date { constructor(...a) { if (a.length) super(...a); else super(T0); } static now() { return T0; } }
const ROTAS = Object.assign({}, E.rotas), rota = url => Object.keys(ROTAS).filter(k => url.includes(k)).sort((a, b) => b.length - a.length)[0];
const fetch = async (url, op) => { url = String(url); const corpo = op && op.body ? JSON.parse(op.body) : null; PEDIDOS.push([(op && op.method) || "GET", url, corpo]);
  const k = rota(url), v = k === undefined ? null : typeof ROTAS[k] === "function" ? await ROTAS[k](url, corpo, (op && op.method) || "GET") : ROTAS[k];
  const j = v == null ? {ok: false, motivo: "sem rota no teste: " + url} : v, st = v == null ? 404 : 200;
  return {ok: st < 400, status: st, redirected: false, url, headers: {get: () => "application/json"}, json: async () => JSON.parse(JSON.stringify(j)), text: async () => JSON.stringify(j), blob: async () => ({})}; };
const guarda = {getItem: () => null, setItem() {}, removeItem() {}};
const ctx = {document: doc, console, fetch, setTimeout, clearTimeout, setInterval: (f, ms) => ms < 5000 ? setInterval(f, ms) : 0, clearInterval, AbortController, URL: Object.assign(function () {}, {createObjectURL: () => "blob:teste", revokeObjectURL() {}}),
  URLSearchParams, Date: Dia, localStorage: guarda, sessionStorage: guarda, location: {origin: "http://teste", search: "", pathname: "/sala", href: "http://teste/sala", hash: ""}, navigator: {},
  innerWidth: 1600, innerHeight: 900, scrollX: 0, scrollY: 0, scrollTo() {}, addEventListener: () => {}, removeEventListener() {}, matchMedia: () => ({matches: false, addEventListener() {}}), CSS: {escape: s => s},
  requestAnimationFrame: f => setTimeout(f, 0), getComputedStyle: () => ({getPropertyValue: () => ""}), gcEu: {grava: !!E.grava, nome: "Teste"}, alert() {}, confirm: () => true, open: () => null,
  acha, clica, espera, evento, texto: id => pagina(id).texto.replace(/\s+/g, " ").trim(), ELS, PEDIDOS, ROTAS};
ctx.window = ctx.self = ctx.globalThis = ctx; ctx.parent = ctx;
vm.createContext(ctx);
[...corpoHtml.matchAll(/<script>([\s\S]*?)<\/script>/g)].forEach((m, i) => vm.runInContext(m[1], ctx, {filename: "script" + (i + 1) + ".js"}));

(async () => {
  // a 1ª leitura (tempo real + pacote de falhas) e os desenhos que ela pede
  for (let i = 0; i < 40 && !vm.runInContext("!!D", ctx); i++) await espera(5);
  await espera(20);
  const r = await vm.runInContext("(async () => {" + E.roteiro + "\n})()", ctx, {filename: "roteiro.js"});
  process.stdout.write(JSON.stringify(r === undefined ? null : r), () => process.exit(0));
})().catch(e => { console.error(e && e.stack || e); process.exit(1); });
