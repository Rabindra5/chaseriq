// Optional regression checks using only the built-in Node test runner.
const test = require("node:test");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const source = fs.readFileSync(require.resolve("../static/app.js"), "utf8");

function frontend() {
  const elements = {};
  const boxes = [{checked:true}, {checked:true}];
  const document = {
    getElementById: id => elements[id] ??= {},
    querySelectorAll: selector => selector === "[data-review]" ? boxes : [],
    querySelector: () => elements.badge ??= {},
    addEventListener() {}
  };
  const context = vm.createContext({document, FormData, fetch: () => new Promise(() => {})});
  const run = code => vm.runInContext(code, context);
  run(source);
  return {run, elements, boxes};
}

test("edits to an approved subject or body require fresh reviews", () => {
  const {run, elements, boxes} = frontend();
  run(`draftPanel({items:[], warnings:[], cc:[], requesters:["A","B"],
    draft:{valid:true, status:"Approved", reviewed:["A","B"], checks:{}}})`);
  assert.match(elements["draft-panel"].innerHTML, /id="approval-note"/);
  for (const field of ["subject","body"]) {
    boxes.forEach(box => box.checked = true);
    elements[field].oninput();
    assert.ok(boxes.every(box => !box.checked));
    assert.match(elements["approval-note"].textContent, /renewed requester review and approval/);
    assert.equal(elements["review-status"].textContent, "Unsaved changes");
  }
});

test("comparison leaves Firm empty until a valid Firm draft exists", () => {
  const {run, elements} = frontend();
  run(`state={queue:["Friendly","Escalation"].map(stage=>({stage,draft:{valid:true}}))}; comparison()`);
  assert.match(elements.comparison.innerHTML, /Firm draft not generated/);
  assert.doesNotMatch(elements.comparison.innerHTML, /Escalation/);
  run('state.queue.push({stage:"Firm",draft:{valid:true}}); comparison()');
  assert.match(elements.comparison.innerHTML, /badge Firm/);
  assert.match(elements.comparison.innerHTML, /badge Friendly/);
});

test("successful import resets the register before rendering", () => {
  const {run} = frontend();
  run(`filter="all";query="old";stage="Wait";project="old";selected="old";grouping="people";
       render=()=>{};importedWorkspace({})`);
  assert.deepEqual(Array.from(run("[filter,query,stage,project,selected,grouping,view]")),
                   ["overdue","","","",null,"projects","overview"]);
});
