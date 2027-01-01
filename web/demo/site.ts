import { readdirSync, readFileSync } from "node:fs";
import type { Plugin } from "vite";

const folder = new URL("./site/", import.meta.url);
const read = (name: string) => readFileSync(new URL(name, folder));

/** What search engines and link previews need, for the public page only: its address, a picture, and text that is there
 * before any code runs. React replaces the text when it starts. */
export const publicSite = (): Plugin => ({
  name: "public-site",
  transformIndexHtml: (html) => html.replace("  </head>", () => `${read("head.html")}  </head>`).replace(/<div id="(root|app)"><\/div>/, (_, id) => `<div id="${id}">\n${read("body.html")}    </div>`),
  generateBundle() {
    for (const name of readdirSync(folder)) if (!name.endsWith(".html")) this.emitFile({ type: "asset", fileName: name, source: read(name) });
  },
});
