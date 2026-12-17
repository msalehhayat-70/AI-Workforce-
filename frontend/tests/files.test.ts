import assert from "node:assert/strict";
import { beforeEach, test } from "node:test";

import { resetClientForTests, setAccessToken } from "../src/api/client";
import { checkCsvFile, deleteFile, formatBytes, MAX_UPLOAD_BYTES, uploadFile } from "../src/api/files";

let calls: { url: string; init: RequestInit }[] = [];
beforeEach(() => {
  calls = [];
  resetClientForTests();
  setAccessToken("tok");
  globalThis.fetch = (async (url: string, init: RequestInit = {}) => {
    calls.push({ url: String(url), init });
    return new Response(init.method === "DELETE" ? null : JSON.stringify({ id: "f1" }), { status: init.method === "DELETE" ? 204 : 201, headers: { "content-type": "application/json" } });
  }) as typeof fetch;
});

test("checkCsvFile accepts csv and explains every rejection", () => {
  assert.equal(checkCsvFile("sales.csv", 100), null);
  assert.equal(checkCsvFile("SALES.CSV", 100), null);
  assert.match(checkCsvFile("sales.xlsx", 100)!, /\.csv/);
  assert.match(checkCsvFile("sales", 100)!, /\.csv/);
  assert.match(checkCsvFile("a.csv", 0)!, /empty/);
  assert.match(checkCsvFile("a.csv", MAX_UPLOAD_BYTES + 1)!, /2 MB/);
  assert.equal(checkCsvFile("a.csv", MAX_UPLOAD_BYTES), null);
});

test("uploadFile posts filename and content as JSON with the token", async () => {
  await uploadFile("sales.csv", "a,b\n1,2\n");
  assert.equal(calls[0]!.url, "/api/v1/files");
  assert.equal(calls[0]!.init.method, "POST");
  assert.deepEqual(JSON.parse(String(calls[0]!.init.body)), { filename: "sales.csv", content: "a,b\n1,2\n" });
  assert.equal(new Headers(calls[0]!.init.headers).get("Authorization"), "Bearer tok");
});

test("deleteFile encodes the id, uses DELETE and tolerates 204", async () => {
  assert.equal(await deleteFile("a/b"), undefined);
  assert.equal(calls[0]!.url, "/api/v1/files/a%2Fb");
  assert.equal(calls[0]!.init.method, "DELETE");
});

test("formatBytes is human readable", () => {
  assert.equal(formatBytes(512), "512 B");
  assert.equal(formatBytes(1500), "1.5 KB");
  assert.equal(formatBytes(48_000), "48 KB");
  assert.equal(formatBytes(1_900_000), "1.9 MB");
});
