import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';

const root = process.cwd();
const schemasDir = path.join(root, 'packages/contracts/schemas');
const fixturesPath = path.join(root, 'packages/contracts/fixtures/valid_samples.json');

// 1. Verify generated contracts are completely in sync with schemas.
execFileSync('node', ['packages/contracts/generate_contracts.mjs', '--check'], { stdio: 'inherit' });

// 2. Load schemas indexed by title.
const schemasByTitle = new Map();
for (const file of fs.readdirSync(schemasDir).filter((f) => f.endsWith('.schema.json'))) {
  const schema = JSON.parse(fs.readFileSync(path.join(schemasDir, file), 'utf8'));
  schemasByTitle.set(schema.title, schema);
}

// 3. Minimal strict schema validator covering all keywords used in LaserCalc contracts.
function validate(schema, value, label) {
  assert.equal(typeof value, 'object', `${label}: expected object`);
  assert.notEqual(value, null, `${label}: expected non-null object`);

  for (const key of schema.required ?? []) {
    assert.ok(Object.hasOwn(value, key), `${label}: missing required field '${key}'`);
  }

  const props = schema.properties ?? {};
  if (schema.additionalProperties === false) {
    for (const key of Object.keys(value)) {
      assert.ok(Object.hasOwn(props, key), `${label}: unexpected property '${key}'`);
    }
  }

  for (const [key, propVal] of Object.entries(value)) {
    const spec = props[key];
    if (!spec) continue;
    if ('const' in spec) {
      assert.equal(propVal, spec.const, `${label}.${key}: must equal ${JSON.stringify(spec.const)}`);
    }
    if (Array.isArray(spec.enum)) {
      assert.ok(spec.enum.includes(propVal), `${label}.${key}: must be one of ${JSON.stringify(spec.enum)}`);
    }
    if (spec.pattern && typeof propVal === 'string') {
      assert.match(propVal, new RegExp(spec.pattern), `${label}.${key}: failed pattern ${spec.pattern}`);
    }
    if (typeof spec.minimum === 'number') {
      assert.ok(propVal >= spec.minimum, `${label}.${key}: below minimum ${spec.minimum}`);
    }
    if (typeof spec.maximum === 'number') {
      assert.ok(propVal <= spec.maximum, `${label}.${key}: above maximum ${spec.maximum}`);
    }
    if (spec.type === 'integer') {
      assert.ok(Number.isInteger(propVal), `${label}.${key}: expected integer`);
    }
    if (spec.type === 'array') {
      assert.ok(Array.isArray(propVal), `${label}.${key}: expected array`);
    }
    if (spec.type === 'string') {
      assert.equal(typeof propVal, 'string', `${label}.${key}: expected string`);
    }
    if (spec.type === 'boolean') {
      assert.equal(typeof propVal, 'boolean', `${label}.${key}: expected boolean`);
    }
  }
}

const fixtures = JSON.parse(fs.readFileSync(fixturesPath, 'utf8'));
let totalChecks = 0;

for (const [title, samples] of Object.entries(fixtures)) {
  const schema = schemasByTitle.get(title);
  assert.ok(schema, `Missing schema for fixture group '${title}'`);
  samples.forEach((sample, idx) => {
    validate(schema, sample, `${title}[${idx}]`);
    totalChecks += 1;
  });
}

// 4. Negative check: Python sidecar ping MUST reject financial_math_enabled: true
assert.throws(() => {
  validate(
    schemasByTitle.get('SidecarPingResult'),
    {
      engine_version: '0.1.0',
      protocol_version: '1.0',
      python_version: '3.11.2',
      capabilities: ['rpc.ping'],
      financial_math_enabled: true,
    },
    'NegativePing',
  );
});

// 5. Negative check: MoneyAmount MUST reject floating-point strings
assert.throws(() => {
  validate(
    schemasByTitle.get('MoneyAmount'),
    { amount_rial_i64: '1234.56', entry_currency: 'IRT' },
    'NegativeMoneyFloat',
  );
});

console.log(`Contract tests passed: ${totalChecks} fixture validations + 2 negative checks.`);
