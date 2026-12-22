// Execute the actual dashboard script against the local API with a tiny DOM adapter.
// Use tests/test_ui.py for layout, real input controls and browser behaviour.
import assert from "node:assert/strict";
import vm from "node:vm";
import { readFileSync } from "node:fs";

const url = process.argv[2];
if (!/^http:\/\/127\.0\.0\.1:[0-9]+$/.test(url)) throw Error("Pass an isolated local test server URL");
const nodes = {};
const $ = key => nodes[key] ??= { value: "" };
const rows = [];
$("tbody").replaceChildren = () => { rows.length = 0; };
$("tbody").insertRow = () => {
  const cells = [];
  rows.push(cells);
  return {insertCell(){this.lastChild={};cells.push(this.lastChild);return this.lastChild;}};
};
const html = readFileSync(new URL("../index.html",import.meta.url), "utf8");
const ctx = {document: {querySelector: $}, fetch: (path,args) => fetch(url+path,args),
             FormData: class { constructor(form){return Object.entries(form);} }};
await vm.runInNewContext(html.match(/<script>([\s\S]+?)<\/script>/)[1], ctx);
assert.equal(rows.length,13);
assert.equal($("#released").textContent,10);
$("select").value = "HOLD";
$("select").onchange();
assert.equal(rows.length,3);
assert.equal(rows[0][6].textContent,"Rail + Idle");
const target = Object.fromEntries([...html.matchAll(/name="(\w+)" value="([^"]+)"/g)].map(m=>m.slice(1)));
const submit = ()=>$("form").onsubmit({target, preventDefault(){}});
await submit();
assert.equal($("#released").textContent,11);
assert.equal($("#held").textContent,1);
assert.equal($("#yield").textContent,"75%");
await submit();
assert.match($("output").textContent,/Replay ignored/);
target.idle_ma="25";
await submit();
assert.match($("output").textContent,/different measurement/);
assert.equal($("#tests").textContent,"14 test events");
console.log("Dashboard logic, history, retest, replay and conflict checks passed.");
