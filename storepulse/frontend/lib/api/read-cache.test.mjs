import test from "node:test";
import assert from "node:assert/strict";
import { ReadCache } from "./read-cache.ts";

test("concurrent views and warm visits share a single read", async () => {
  const cache = new ReadCache();
  let calls = 0;
  const read = () => cache.read("one", "overview", async () => ++calls);
  assert.deepEqual(await Promise.all([read(), read(), read()]), [1, 1, 1]);
  assert.equal(await read(), 1);
  cache.reset();
  assert.equal(await read(), 2);
});
test("account changes and failed requests never reuse prior results", async () => {
  const cache = new ReadCache();
  await cache.read("one", "profile", async () => 1);
  assert.equal(await cache.read("two", "profile", async () => 2), 2);
  await assert.rejects(
    cache.read("two", "stores", async () => {
      throw Error("offline");
    }),
  );
  assert.equal(await cache.read("two", "stores", async () => 3), 3);
});
test("expired results refresh", async (t) => {
  t.mock.timers.enable({ apis: ["Date"], now: 1000 });
  const cache = new ReadCache();
  await cache.read("one", "overview", async () => 1);
  t.mock.timers.tick(30001);
  assert.equal(await cache.read("one", "overview", async () => 2), 2);
});
