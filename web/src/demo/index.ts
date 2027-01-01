/** `npm run build:demo` builds a page that needs no server. In every other build this is false, and the demo is left out. */
export const DEMO = import.meta.env.MODE === "demo";
export const SOURCE = "https://github.com/guy32807/watchpost";
