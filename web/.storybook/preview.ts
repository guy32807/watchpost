import type { Preview } from "@storybook/react-vite";
import "../src/ui/ui.css";

export default { parameters: { layout: "padded", a11y: { test: "error" } } } satisfies Preview;
