// Puts Python next to the built demo: Pyodide, pydantic, and the parts of services/watchpost that need no server.
import { createHash } from "node:crypto";
import { copyFile, mkdir, readFile, writeFile } from "node:fs/promises";

const pyodide = new URL("../node_modules/pyodide/", import.meta.url);
const services = new URL("../../services/watchpost/", import.meta.url);
const out = new URL("../dist/py/", import.meta.url);
await mkdir(out, { recursive: true });

const names = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip"];
await Promise.all(names.map((name) => copyFile(new URL(name, pyodide), new URL(name, out))));

const lock = JSON.parse(await readFile(new URL("pyodide-lock.json", pyodide), "utf8"));
const { version } = JSON.parse(await readFile(new URL("package.json", pyodide), "utf8"));
const key = (name) => name.toLowerCase().replaceAll("_", "-");
const all = new Map(Object.entries(lock.packages).map(([name, p]) => [key(name), [name, p]]));
const needed = {};
(function add(name) {
  const [id, found] = all.get(key(name));
  if (needed[id]) return;
  needed[id] = found;
  found.depends.forEach(add);
})("pydantic");

// The lock file came with Pyodide from npm, so its hashes tell us that the download is the right one.
await Promise.all(
  Object.values(needed).map(async ({ file_name, sha256 }) => {
    const answer = await fetch(`https://cdn.jsdelivr.net/pyodide/v${version}/full/${file_name}`);
    if (!answer.ok) throw new Error(`${file_name}: ${answer.status}`);
    const wheel = Buffer.from(await answer.arrayBuffer());
    if (createHash("sha256").update(wheel).digest("hex") !== sha256) throw new Error(`${file_name} is not the expected file`);
    await writeFile(new URL(file_name, out), wheel);
  }),
);
await writeFile(new URL("pyodide-lock.json", out), JSON.stringify({ ...lock, packages: needed }));

const ours = ["__init__", "demo", "drafts", "events", "log", "models", "practice", "rules"].map((name) => `${name}.py`);
const texts = await Promise.all(ours.map((name) => readFile(new URL(name, services), "utf8")));
await writeFile(new URL("watchpost.json", out), JSON.stringify(Object.fromEntries(ours.map((name, i) => [name, texts[i]]))));
await copyFile(new URL("../vercel.json", import.meta.url), new URL("../vercel.json", out));
console.log(`dist/py has ${Object.keys(needed).length} Python packages and ${ours.length} files of ours`);
