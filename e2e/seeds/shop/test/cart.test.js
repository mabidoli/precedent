const test = require('node:test');
const assert = require('node:assert');
const { total } = require('../src/checkout/cart');
test('total', () => assert.strictEqual(total([{ cents: 250, qty: 2 }]), 500));
