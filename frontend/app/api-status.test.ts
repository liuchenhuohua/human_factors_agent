import assert from "node:assert/strict";
import test from "node:test";

import { checkApiHealth, describeApiError } from "./api-status.ts";


test("a browser fetch failure explains how to restore the local backend connection", () => {
  const message = describeApiError(
    new TypeError("Failed to fetch"),
    "http://localhost:8000",
    "登录失败，请检查输入。",
  );

  assert.equal(
    message,
    "无法连接后端 http://localhost:8000。请确认后端已经启动，然后重新加载页面。",
  );
});


test("the health probe reports an available backend", async () => {
  let requestedUrl = "";
  const status = await checkApiHealth(
    "http://localhost:8000",
    async (url) => {
      requestedUrl = String(url);
      return { ok: true };
    },
  );

  assert.equal(requestedUrl, "http://localhost:8000/api/health");
  assert.equal(status, "online");
});


test("the health probe reports a backend that cannot be reached", async () => {
  const status = await checkApiHealth(
    "http://localhost:8000",
    async () => {
      throw new TypeError("Failed to fetch");
    },
  );

  assert.equal(status, "offline");
});
