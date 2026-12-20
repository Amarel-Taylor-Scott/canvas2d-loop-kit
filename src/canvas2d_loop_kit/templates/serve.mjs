/**
 * Zero-dependency localhost HTTP static server for canvas2d-loop-kit.
 * Binds strictly to 127.0.0.1 (or explicit HOST env) with path-traversal guards.
 */

import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";

const MIME_TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".txt": "text/plain; charset=utf-8",
};

function readDefaultPort(rootDir) {
  const gridPath = path.join(rootDir, "simulation_2d_grid.json");
  if (!fs.existsSync(gridPath)) {
    return 4173;
  }
  try {
    const parsed = JSON.parse(fs.readFileSync(gridPath, "utf8"));
    const val = parsed?.parameters?.server_port?.active;
    if (Number.isInteger(val) && val > 0 && val <= 65535) {
      return val;
    }
  } catch (_err) {
    // Fall back to default port when grid file cannot be parsed.
  }
  return 4173;
}

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const staticRoot = path.resolve(process.env.STATIC_ROOT || scriptDir);
const host = process.env.HOST || "127.0.0.1";
const envPort = process.env.PORT !== undefined ? Number(process.env.PORT) : null;
const port = envPort !== null && Number.isFinite(envPort) ? envPort : readDefaultPort(staticRoot);

function safeResolve(urlPath) {
  let clean;
  try {
    clean = decodeURIComponent(urlPath.split("?")[0].split("#")[0]);
  } catch {
    return null;
  }
  const rel = clean === "/" ? "index.html" : clean.replace(/^\/+/, "");
  const resolved = path.resolve(staticRoot, rel);
  if (resolved !== staticRoot && !resolved.startsWith(staticRoot + path.sep)) {
    return null;
  }
  return resolved;
}

const server = http.createServer((req, res) => {
  if (req.method !== "GET" && req.method !== "HEAD") {
    res.writeHead(405, { "Content-Type": "text/plain; charset=utf-8" });
    res.end("Method Not Allowed");
    return;
  }
  const target = safeResolve(req.url || "/");
  if (!target || !fs.existsSync(target) || !fs.statSync(target).isFile()) {
    res.writeHead(404, { "Content-Type": "text/plain; charset=utf-8" });
    res.end("Not Found");
    return;
  }
  const ext = path.extname(target).toLowerCase();
  const contentType = MIME_TYPES[ext] || "application/octet-stream";
  res.writeHead(200, {
    "Content-Type": contentType,
    "Cache-Control": "no-store",
  });
  if (req.method === "HEAD") {
    res.end();
    return;
  }
  fs.createReadStream(target).pipe(res);
});

server.listen(port, host, () => {
  const addr = server.address();
  const boundPort = typeof addr === "object" && addr ? addr.port : port;
  process.stdout.write(`canvas2d-loop-kit serving ${staticRoot} at http://${host}:${boundPort}/\n`);
});
