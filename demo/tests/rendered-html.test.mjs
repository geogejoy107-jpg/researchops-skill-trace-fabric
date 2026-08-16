import assert from "node:assert/strict";
import test from "node:test";

async function render() {
  const workerUrl = new URL("../dist/server/index.js", import.meta.url);
  workerUrl.searchParams.set("test", `${process.pid}-${Date.now()}`);
  const { default: worker } = await import(workerUrl.href);

  return worker.fetch(
    new Request("http://localhost/", { headers: { accept: "text/html" } }),
    { ASSETS: { fetch: async () => new Response("Not found", { status: 404 }) } },
    { waitUntil() {}, passThroughOnException() {} },
  );
}

test("server-renders the ResearchOps showcase", async () => {
  const response = await render();
  assert.equal(response.status, 200);
  assert.match(response.headers.get("content-type") ?? "", /^text\/html\b/i);

  const html = await response.text();
  assert.match(html, /ResearchOps/);
  assert.match(html, /Skill &amp; Trace Fabric|Skill & Trace Fabric/);
  assert.match(html, /Governable/);
  assert.match(html, /Replayable/);
  assert.match(html, /semantic attacks rejected/i);
  assert.match(html, /stable trace rebuilds/i);
  assert.match(html, /replay writes/i);
  assert.doesNotMatch(html, /site is taking shape/i);
});
