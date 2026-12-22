const assert = require('node:assert/strict');
const fs = require('node:fs');
const yaml = require('../web/node_modules/js-yaml'); // resolved by the locked web install

const workflow = yaml.load(fs.readFileSync('.github/workflows/private-native.yml', 'utf8'));
assert.deepEqual(Object.keys(workflow.on), ['workflow_dispatch']);
assert.deepEqual(workflow.permissions, { contents: 'read' });
assert.equal(workflow.concurrency['cancel-in-progress'], true);
assert.deepEqual(Object.keys(workflow.jobs).sort(), ['browser', 'python']);
for (const job of Object.values(workflow.jobs)) {
  assert.equal(job.if, '${{ false }}');
  assert.deepEqual(job['runs-on'], ['self-hosted', 'Windows', 'X64', 'relayledger-zero-cost']);
  assert.equal(job['timeout-minutes'], 35);
  assert.equal(job.steps[0].uses, 'actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683');
  assert.equal(job.steps[0].with['persist-credentials'], false);
  assert.equal(job.steps[1].id, 'setup');
  assert.match(job.steps[1].run, /setup_native\.ps1/);
  assert.match(job.steps.at(-1).run, /stop_native_db\.ps1/);
  assert.match(job.steps.at(-1).if, /steps\.setup\.outputs\.cluster_started/);
}
console.log('Manual private workflow parsed; both jobs deliberately dormant and self-hosted only.');
