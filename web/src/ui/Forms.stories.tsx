import type { Meta, StoryObj } from "@storybook/react-vite";
import { Field } from "./Field";
import { Notice } from "./Notice";

const meta = { title: "Forms and notices" } satisfies Meta;
export default meta;
type Story = StoryObj<typeof meta>;

export const TextField: Story = {
  render: () => (
    <Field label="What did you find?">
      <textarea defaultValue="Called Dana. The trip is real." />
    </Field>
  ),
};
export const News: Story = { render: () => <Notice>Nothing is waiting. Good work.</Notice> };
export const Problem: Story = {
  render: () => (
    <Notice error onRetry={() => {}}>
      Can&apos;t reach the server.
    </Notice>
  ),
};
