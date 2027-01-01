/** Python for the demo, away from the page's own thread so that loading never freezes it. */
type Pyodide = {
  FS: { mkdir(path: string): void; writeFile(path: string, text: string): void };
  loadPackage(names: string[], options: { messageCallback: () => void }): Promise<unknown>;
  runPython(code: string): { handle(method: string, path: string, query: string, body: string): string };
};
export type Ask = { id: number; method: string; path: string; query: string; body: string };
export type Told = { id: number; answer?: string; failed?: string };

const folder = new URL("/py/", self.location.origin).href;

async function start() {
  const { loadPyodide } = (await import(/* @vite-ignore */ `${folder}pyodide.mjs`)) as {
    loadPyodide(options: { indexURL: string }): Promise<Pyodide>;
  };
  const [python, files] = await Promise.all([
    loadPyodide({ indexURL: folder }),
    fetch(`${folder}watchpost.json`).then((r) => r.json() as Promise<Record<string, string>>),
  ]);
  await python.loadPackage(["pydantic"], { messageCallback: () => {} });
  python.FS.mkdir("/home/pyodide/watchpost");
  for (const [name, text] of Object.entries(files)) python.FS.writeFile(`/home/pyodide/watchpost/${name}`, text);
  return python.runPython("from watchpost.demo import Demo\nDemo()");
}

const demo = start();
self.onmessage = async ({ data }: MessageEvent<Ask>) => {
  let told: Told;
  try {
    told = { id: data.id, answer: (await demo).handle(data.method, data.path, data.query, data.body) };
  } catch (error) {
    told = { id: data.id, failed: String(error) };
  }
  self.postMessage(told);
};
